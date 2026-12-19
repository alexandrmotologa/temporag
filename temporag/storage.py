"""Dual bi-temporal storage backend: Supabase Postgres (daterange + pgvector) and SQLite WAL."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx

from temporag.config import DEFAULT_DEMO_WORKSPACE, Settings
from temporag.differ import chunk_markdown_policy
from temporag.embeddings import cosine_similarity, embed_text, vector_to_pg_literal
from temporag.seed import SEED_DOCUMENTS
from temporag.temporal import (
    compute_combined_score,
    compute_recency_decay,
    date_in_half_open_range,
    ranges_overlap,
)


class ConflictError(ValueError):
    """Raised when a publish request would create overlapping or empty valid_period ranges."""


class NotFoundError(LookupError):
    """Raised when a document or version does not exist."""


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _prepare_chunks(markdown: str) -> list[dict[str, Any]]:
    raw_chunks = chunk_markdown_policy(markdown)
    prepared: list[dict[str, Any]] = []
    for item in raw_chunks:
        text_for_embed = f"{item['section_heading']}\n{item['content']}"
        vec = embed_text(text_for_embed)
        prepared.append(
            {
                "section_heading": item["section_heading"],
                "content": item["content"],
                "embedding": vec,
            }
        )
    return prepared


class SQLiteTemporalStore:
    """Local SQLite WAL implementation mirroring Supabase bi-temporal RPC semantics."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS temporag_workspaces (
                  id TEXT PRIMARY KEY,
                  created_at TEXT NOT NULL,
                  last_seen_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS temporag_documents (
                  id TEXT PRIMARY KEY,
                  workspace_id TEXT NOT NULL,
                  doc_slug TEXT NOT NULL,
                  title TEXT NOT NULL,
                  category TEXT NOT NULL,
                  owner_team TEXT NOT NULL,
                  is_seeded INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL,
                  UNIQUE(workspace_id, doc_slug)
                );
                CREATE TABLE IF NOT EXISTS temporag_versions (
                  id TEXT PRIMARY KEY,
                  document_id TEXT NOT NULL REFERENCES temporag_documents(id) ON DELETE CASCADE,
                  workspace_id TEXT NOT NULL,
                  doc_slug TEXT NOT NULL,
                  version_number INTEGER NOT NULL,
                  version_label TEXT NOT NULL,
                  title TEXT NOT NULL,
                  summary TEXT NOT NULL DEFAULT '',
                  change_note TEXT NOT NULL DEFAULT '',
                  author_name TEXT NOT NULL DEFAULT 'System Seed',
                  body_markdown TEXT NOT NULL,
                  content_sha256 TEXT NOT NULL,
                  valid_from TEXT NOT NULL,
                  valid_to TEXT,
                  recorded_at TEXT NOT NULL,
                  is_seeded INTEGER NOT NULL DEFAULT 0,
                  CHECK (valid_to IS NULL OR valid_to > valid_from),
                  UNIQUE(workspace_id, doc_slug, version_number)
                );
                CREATE TABLE IF NOT EXISTS temporag_chunks (
                  id TEXT PRIMARY KEY,
                  version_id TEXT NOT NULL REFERENCES temporag_versions(id) ON DELETE CASCADE,
                  workspace_id TEXT NOT NULL,
                  doc_slug TEXT NOT NULL,
                  doc_title TEXT NOT NULL,
                  category TEXT NOT NULL,
                  version_number INTEGER NOT NULL,
                  version_label TEXT NOT NULL,
                  section_heading TEXT NOT NULL,
                  chunk_index INTEGER NOT NULL,
                  content TEXT NOT NULL,
                  embedding_json TEXT NOT NULL,
                  valid_from TEXT NOT NULL,
                  valid_to TEXT,
                  recorded_at TEXT NOT NULL,
                  is_seeded INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS temporag_audit_log (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  workspace_id TEXT NOT NULL,
                  event_type TEXT NOT NULL,
                  doc_slug TEXT,
                  as_of_date TEXT,
                  summary TEXT NOT NULL DEFAULT '',
                  details_json TEXT NOT NULL DEFAULT '{}',
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS temporag_rate_limits (
                  bucket_key TEXT PRIMARY KEY,
                  request_count INTEGER NOT NULL DEFAULT 0,
                  window_reset_epoch INTEGER NOT NULL
                );
                """
            )

    def ensure_seeded(self, workspace_id: str) -> None:
        now_iso = datetime.now(UTC).isoformat()
        with self._lock:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM temporag_documents WHERE workspace_id = ?",
                    (workspace_id,),
                ).fetchone()
                if row and int(row["cnt"]) > 0:
                    conn.execute(
                        "UPDATE temporag_workspaces SET last_seen_at = ? WHERE id = ?",
                        (now_iso, workspace_id),
                    )
                    return

                conn.execute(
                    "INSERT OR REPLACE INTO temporag_workspaces (id, created_at, last_seen_at) VALUES (?, ?, ?)",
                    (workspace_id, now_iso, now_iso),
                )

                for doc in SEED_DOCUMENTS:
                    for version in doc["versions"]:
                        self._publish_in_conn(
                            conn=conn,
                            workspace_id=workspace_id,
                            doc_slug=doc["doc_slug"],
                            title=doc["title"],
                            category=doc["category"],
                            owner_team=doc["owner_team"],
                            effective_date=date.fromisoformat(version["valid_from"]),
                            author_name=version["author_name"],
                            summary=version["summary"],
                            change_note=version["change_note"],
                            body_markdown=version["body_markdown"],
                            is_seeded=True,
                            recorded_at=f"{version['valid_from']}T09:00:00+00:00",
                        )

    def _publish_in_conn(
        self,
        conn: sqlite3.Connection,
        workspace_id: str,
        doc_slug: str,
        title: str,
        category: str,
        owner_team: str,
        effective_date: date,
        author_name: str,
        summary: str,
        change_note: str,
        body_markdown: str,
        is_seeded: bool = False,
        recorded_at: str | None = None,
    ) -> dict[str, Any]:
        now_iso = recorded_at or datetime.now(UTC).isoformat()
        eff_iso = effective_date.isoformat()

        conn.execute(
            "INSERT OR IGNORE INTO temporag_workspaces (id, created_at, last_seen_at) VALUES (?, ?, ?)",
            (workspace_id, now_iso, now_iso),
        )

        doc_row = conn.execute(
            "SELECT id FROM temporag_documents WHERE workspace_id = ? AND doc_slug = ?",
            (workspace_id, doc_slug),
        ).fetchone()
        if doc_row:
            doc_id = str(doc_row["id"])
        else:
            doc_id = f"{workspace_id}:{doc_slug}"
            conn.execute(
                """
                INSERT INTO temporag_documents (
                  id, workspace_id, doc_slug, title, category, owner_team, is_seeded, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (doc_id, workspace_id, doc_slug, title, category, owner_team, 1 if is_seeded else 0, now_iso),
            )

        existing = conn.execute(
            """
            SELECT * FROM temporag_versions
            WHERE workspace_id = ? AND doc_slug = ?
            ORDER BY version_number DESC
            """,
            (workspace_id, doc_slug),
        ).fetchall()

        next_num = 1
        closed_version_label: str | None = None
        closed_version_id: str | None = None

        if existing:
            latest = existing[0]
            latest_from = date.fromisoformat(str(latest["valid_from"]))
            latest_to = date.fromisoformat(str(latest["valid_to"])) if latest["valid_to"] else None
            if effective_date <= latest_from:
                raise ConflictError(
                    f"effective_date ({eff_iso}) must be strictly after latest version "
                    f"{latest['version_label']} valid_from ({latest_from.isoformat()})."
                )
            if latest_to is None:
                # Close prior open range atomically after verifying no older interval conflicts
                for prev in existing[1:]:
                    p_from = date.fromisoformat(str(prev["valid_from"]))
                    p_to = date.fromisoformat(str(prev["valid_to"])) if prev["valid_to"] else None
                    if ranges_overlap(p_from, p_to, effective_date, None):
                        raise ConflictError(
                            f"effective_date ({eff_iso}) overlaps historical interval "
                            f"{prev['version_label']} [{p_from.isoformat()}, {p_to.isoformat() if p_to else 'open'})."
                        )
                conn.execute(
                    "UPDATE temporag_versions SET valid_to = ? WHERE id = ?",
                    (eff_iso, latest["id"]),
                )
                conn.execute(
                    "UPDATE temporag_chunks SET valid_to = ? WHERE version_id = ?",
                    (eff_iso, latest["id"]),
                )
                closed_version_id = str(latest["id"])
                closed_version_label = str(latest["version_label"])
            else:
                for prev in existing:
                    p_from = date.fromisoformat(str(prev["valid_from"]))
                    p_to = date.fromisoformat(str(prev["valid_to"])) if prev["valid_to"] else None
                    if ranges_overlap(p_from, p_to, effective_date, None):
                        raise ConflictError(
                            f"effective_date ({eff_iso}) overlaps existing interval "
                            f"{prev['version_label']} [{p_from.isoformat()}, {p_to.isoformat() if p_to else 'open'})."
                        )

            next_num = int(latest["version_number"]) + 1

        version_label = f"v{next_num}"
        version_id = f"{workspace_id}:{doc_slug}:{version_label}"
        sha = _sha256_text(body_markdown)
        chunks = _prepare_chunks(body_markdown)

        conn.execute(
            """
            INSERT INTO temporag_versions (
              id, document_id, workspace_id, doc_slug, version_number, version_label,
              title, summary, change_note, author_name, body_markdown, content_sha256,
              valid_from, valid_to, recorded_at, is_seeded
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                version_id, doc_id, workspace_id, doc_slug, next_num, version_label,
                title, summary, change_note, author_name, body_markdown, sha,
                eff_iso, now_iso, 1 if is_seeded else 0,
            ),
        )

        for idx, chunk in enumerate(chunks):
            conn.execute(
                """
                INSERT INTO temporag_chunks (
                  id, version_id, workspace_id, doc_slug, doc_title, category,
                  version_number, version_label, section_heading, chunk_index,
                  content, embedding_json, valid_from, valid_to, recorded_at, is_seeded
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                """,
                (
                    f"{version_id}:c{idx}",
                    version_id,
                    workspace_id,
                    doc_slug,
                    title,
                    category,
                    next_num,
                    version_label,
                    chunk["section_heading"],
                    idx,
                    chunk["content"],
                    json.dumps(chunk["embedding"]),
                    eff_iso,
                    now_iso,
                    1 if is_seeded else 0,
                ),
            )

        conn.execute(
            """
            INSERT INTO temporag_audit_log (
              workspace_id, event_type, doc_slug, as_of_date, summary, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workspace_id,
                "version_published",
                doc_slug,
                eff_iso,
                f"Published {doc_slug} {version_label} effective {eff_iso}",
                json.dumps(
                    {
                        "version_label": version_label,
                        "closed_version_label": closed_version_label,
                        "chunk_count": len(chunks),
                        "author_name": author_name,
                    }
                ),
                now_iso,
            ),
        )

        return {
            "version_id": version_id,
            "version_number": next_num,
            "version_label": version_label,
            "closed_version_id": closed_version_id,
            "closed_version_label": closed_version_label,
            "chunk_count": len(chunks),
            "valid_from": eff_iso,
        }

    def publish_version(
        self,
        workspace_id: str,
        doc_slug: str,
        title: str,
        category: str,
        owner_team: str,
        effective_date: date,
        author_name: str,
        summary: str,
        change_note: str,
        body_markdown: str,
    ) -> dict[str, Any]:
        self.ensure_seeded(workspace_id)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                result = self._publish_in_conn(
                    conn=conn,
                    workspace_id=workspace_id,
                    doc_slug=doc_slug,
                    title=title,
                    category=category,
                    owner_team=owner_team,
                    effective_date=effective_date,
                    author_name=author_name,
                    summary=summary,
                    change_note=change_note,
                    body_markdown=body_markdown,
                    is_seeded=False,
                )
                conn.commit()
                return result
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def search_chunks(
        self,
        workspace_id: str,
        query_embedding: list[float],
        as_of_date: date,
        alpha: float = 0.80,
        half_life_days: int = 365,
        limit: int = 6,
        mode: str = "temporal",
        known_at: str | None = None,
    ) -> list[dict[str, Any]]:
        self.ensure_seeded(workspace_id)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM temporag_chunks WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            if known_at and str(row["recorded_at"]) > known_at:
                continue
            v_from = date.fromisoformat(str(row["valid_from"]))
            v_to = date.fromisoformat(str(row["valid_to"])) if row["valid_to"] else None
            active = date_in_half_open_range(as_of_date, v_from, v_to)
            if mode == "temporal" and not active:
                continue
            if mode == "superseded" and active:
                continue

            vec = json.loads(str(row["embedding_json"]))
            cos = cosine_similarity(query_embedding, vec)
            if v_from > as_of_date:
                decay = 0.0
                age_days = 0
            else:
                decay, age_days = compute_recency_decay(as_of_date, v_from, half_life_days)
            combined = cos if mode in ("naive", "superseded") else compute_combined_score(cos, decay, alpha)

            results.append(
                {
                    "chunk_id": str(row["id"]),
                    "version_id": str(row["version_id"]),
                    "doc_slug": str(row["doc_slug"]),
                    "doc_title": str(row["doc_title"]),
                    "category": str(row["category"]),
                    "version_number": int(row["version_number"]),
                    "version_label": str(row["version_label"]),
                    "section_heading": str(row["section_heading"]),
                    "content": str(row["content"]),
                    "valid_from": str(row["valid_from"]),
                    "valid_to": str(row["valid_to"]) if row["valid_to"] else None,
                    "recorded_at": str(row["recorded_at"]),
                    "is_active_on_date": active,
                    "cosine_sim": round(cos, 6),
                    "recency_decay": decay,
                    "age_days": age_days,
                    "combined_score": round(combined, 6),
                }
            )

        results.sort(key=lambda r: (r["combined_score"], r["valid_from"]), reverse=True)
        return results[:limit]

    def get_timeline(self, workspace_id: str) -> list[dict[str, Any]]:
        self.ensure_seeded(workspace_id)
        with self._connect() as conn:
            docs = conn.execute(
                "SELECT * FROM temporag_documents WHERE workspace_id = ? ORDER BY title ASC",
                (workspace_id,),
            ).fetchall()
            timeline: list[dict[str, Any]] = []
            for d in docs:
                versions = conn.execute(
                    """
                    SELECT * FROM temporag_versions
                    WHERE workspace_id = ? AND doc_slug = ?
                    ORDER BY version_number ASC
                    """,
                    (workspace_id, d["doc_slug"]),
                ).fetchall()
                timeline.append(
                    {
                        "doc_slug": str(d["doc_slug"]),
                        "title": str(d["title"]),
                        "category": str(d["category"]),
                        "owner_team": str(d["owner_team"]),
                        "is_seeded": bool(d["is_seeded"]),
                        "versions": [
                            {
                                "id": str(v["id"]),
                                "version_number": int(v["version_number"]),
                                "version_label": str(v["version_label"]),
                                "title": str(v["title"]),
                                "summary": str(v["summary"]),
                                "change_note": str(v["change_note"]),
                                "author_name": str(v["author_name"]),
                                "body_markdown": str(v["body_markdown"]),
                                "content_sha256": str(v["content_sha256"]),
                                "valid_from": str(v["valid_from"]),
                                "valid_to": str(v["valid_to"]) if v["valid_to"] else None,
                                "recorded_at": str(v["recorded_at"]),
                                "is_seeded": bool(v["is_seeded"]),
                            }
                            for v in versions
                        ],
                    }
                )
        return timeline

    def log_event(
        self,
        workspace_id: str,
        event_type: str,
        doc_slug: str | None = None,
        as_of_date: date | None = None,
        summary: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        now_iso = datetime.now(UTC).isoformat()
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO temporag_audit_log (
                      workspace_id, event_type, doc_slug, as_of_date, summary, details_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        workspace_id,
                        event_type,
                        doc_slug,
                        as_of_date.isoformat() if as_of_date else None,
                        summary,
                        json.dumps(details or {}),
                        now_iso,
                    ),
                )

    def get_audit_log(self, workspace_id: str, limit: int = 40) -> list[dict[str, Any]]:
        self.ensure_seeded(workspace_id)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM temporag_audit_log
                WHERE workspace_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (workspace_id, max(1, min(limit, 200))),
            ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "event_type": str(r["event_type"]),
                "doc_slug": str(r["doc_slug"]) if r["doc_slug"] else None,
                "as_of_date": str(r["as_of_date"]) if r["as_of_date"] else None,
                "summary": str(r["summary"]),
                "details": json.loads(str(r["details_json"] or "{}")),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]

    def consume_rate_limit(
        self,
        bucket_key: str,
        limit: int,
        window_seconds: int,
    ) -> dict[str, Any]:
        now_epoch = int(time.time())
        with self._lock:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT request_count, window_reset_epoch FROM temporag_rate_limits WHERE bucket_key = ?",
                    (bucket_key,),
                ).fetchone()
                if not row or int(row["window_reset_epoch"]) <= now_epoch:
                    count = 1
                    reset_epoch = now_epoch + max(1, window_seconds)
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO temporag_rate_limits (bucket_key, request_count, window_reset_epoch)
                        VALUES (?, ?, ?)
                        """,
                        (bucket_key, count, reset_epoch),
                    )
                else:
                    count = int(row["request_count"]) + 1
                    reset_epoch = int(row["window_reset_epoch"])
                    conn.execute(
                        "UPDATE temporag_rate_limits SET request_count = ? WHERE bucket_key = ?",
                        (count, bucket_key),
                    )
        return {
            "allowed": count <= limit,
            "count": count,
            "limit": limit,
            "reset_at": datetime.fromtimestamp(reset_epoch, tz=UTC).isoformat(),
        }


class SupabaseTemporalStore:
    """Supabase PostgREST RPC backend using PostgreSQL daterange (GiST) and pgvector HNSW."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.supabase_url
        self.headers = {
            "apikey": settings.supabase_anon_key,
            "Authorization": f"Bearer {settings.supabase_anon_key}",
            "Content-Type": "application/json",
        }
        self._seeded_cache: set[str] = set()
        self._lock = threading.Lock()

    def _rpc(self, name: str, payload: dict[str, Any], timeout: float = 12.0) -> Any:
        url = f"{self.base_url}/rest/v1/rpc/{name}"
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=self.headers, json=payload)
        if resp.status_code >= 400:
            body = resp.text
            if "TEMPORAG_CONFLICT" in body or "23P01" in body or "exclusion" in body.lower():
                raise ConflictError(body)
            raise RuntimeError(f"Supabase RPC {name} failed ({resp.status_code}): {body[:300]}")
        if not resp.text.strip():
            return None
        return resp.json()

    def ensure_seeded(self, workspace_id: str) -> None:
        with self._lock:
            if workspace_id in self._seeded_cache:
                return
        stats = self._rpc("temporag_workspace_stats", {"p_workspace_id": workspace_id}) or {}
        if int(stats.get("documents", 0)) > 0:
            with self._lock:
                self._seeded_cache.add(workspace_id)
            return

        for doc in SEED_DOCUMENTS:
            for version in doc["versions"]:
                chunks = _prepare_chunks(version["body_markdown"])
                pg_chunks = [
                    {
                        "section_heading": c["section_heading"],
                        "content": c["content"],
                        "embedding": vector_to_pg_literal(c["embedding"]),
                    }
                    for c in chunks
                ]
                try:
                    self._rpc(
                        "temporag_publish_version",
                        {
                            "p_workspace_id": workspace_id,
                            "p_doc_slug": doc["doc_slug"],
                            "p_title": doc["title"],
                            "p_category": doc["category"],
                            "p_owner_team": doc["owner_team"],
                            "p_effective_date": version["valid_from"],
                            "p_author_name": version["author_name"],
                            "p_summary": version["summary"],
                            "p_change_note": version["change_note"],
                            "p_body_markdown": version["body_markdown"],
                            "p_content_sha256": _sha256_text(version["body_markdown"]),
                            "p_chunks": pg_chunks,
                            "p_is_seeded": True,
                            "p_recorded_at": f"{version['valid_from']}T09:00:00+00:00",
                        },
                        timeout=20.0,
                    )
                except ConflictError:
                    # Safe against concurrent cold-start seeding
                    pass

        with self._lock:
            self._seeded_cache.add(workspace_id)

    def publish_version(
        self,
        workspace_id: str,
        doc_slug: str,
        title: str,
        category: str,
        owner_team: str,
        effective_date: date,
        author_name: str,
        summary: str,
        change_note: str,
        body_markdown: str,
    ) -> dict[str, Any]:
        self.ensure_seeded(workspace_id)
        chunks = _prepare_chunks(body_markdown)
        pg_chunks = [
            {
                "section_heading": c["section_heading"],
                "content": c["content"],
                "embedding": vector_to_pg_literal(c["embedding"]),
            }
            for c in chunks
        ]
        result = self._rpc(
            "temporag_publish_version",
            {
                "p_workspace_id": workspace_id,
                "p_doc_slug": doc_slug,
                "p_title": title,
                "p_category": category,
                "p_owner_team": owner_team,
                "p_effective_date": effective_date.isoformat(),
                "p_author_name": author_name,
                "p_summary": summary,
                "p_change_note": change_note,
                "p_body_markdown": body_markdown,
                "p_content_sha256": _sha256_text(body_markdown),
                "p_chunks": pg_chunks,
                "p_is_seeded": False,
            },
            timeout=20.0,
        )
        return dict(result or {})

    def search_chunks(
        self,
        workspace_id: str,
        query_embedding: list[float],
        as_of_date: date,
        alpha: float = 0.80,
        half_life_days: int = 365,
        limit: int = 6,
        mode: str = "temporal",
        known_at: str | None = None,
    ) -> list[dict[str, Any]]:
        self.ensure_seeded(workspace_id)
        rows = self._rpc(
            "temporag_search_chunks",
            {
                "p_workspace_id": workspace_id,
                "p_query_embedding": vector_to_pg_literal(query_embedding),
                "p_as_of_date": as_of_date.isoformat(),
                "p_alpha": alpha,
                "p_half_life_days": half_life_days,
                "p_limit": limit,
                "p_mode": mode,
                "p_known_at": known_at,
            },
        )
        return list(rows or [])

    def get_timeline(self, workspace_id: str) -> list[dict[str, Any]]:
        self.ensure_seeded(workspace_id)
        rows = self._rpc("temporag_get_timeline", {"p_workspace_id": workspace_id})
        return list(rows or [])

    def log_event(
        self,
        workspace_id: str,
        event_type: str,
        doc_slug: str | None = None,
        as_of_date: date | None = None,
        summary: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        try:
            self._rpc(
                "temporag_log_event",
                {
                    "p_workspace_id": workspace_id,
                    "p_event_type": event_type,
                    "p_doc_slug": doc_slug,
                    "p_as_of_date": as_of_date.isoformat() if as_of_date else None,
                    "p_summary": summary,
                    "p_details": details or {},
                },
                timeout=6.0,
            )
        except Exception:
            # Non-critical audit logging should never break retrieval
            pass

    def get_audit_log(self, workspace_id: str, limit: int = 40) -> list[dict[str, Any]]:
        self.ensure_seeded(workspace_id)
        rows = self._rpc(
            "temporag_get_audit_log",
            {"p_workspace_id": workspace_id, "p_limit": limit},
        )
        return list(rows or [])

    def consume_rate_limit(
        self,
        bucket_key: str,
        limit: int,
        window_seconds: int,
    ) -> dict[str, Any]:
        result = self._rpc(
            "temporag_consume_rate_limit",
            {
                "p_bucket_key": bucket_key,
                "p_limit": limit,
                "p_window_seconds": window_seconds,
            },
        )
        return dict(result or {"allowed": True, "count": 1, "limit": limit})


def build_store(settings: Settings) -> SQLiteTemporalStore | SupabaseTemporalStore:
    if settings.use_supabase:
        return SupabaseTemporalStore(settings)
    return SQLiteTemporalStore(settings.sqlite_path)


def resolve_workspace_id(raw_value: str | None) -> str:
    if not raw_value:
        return DEFAULT_DEMO_WORKSPACE
    cleaned = "".join(ch for ch in raw_value.strip().lower() if ch.isalnum() or ch in "-_")
    if len(cleaned) < 4 or len(cleaned) > 64:
        return DEFAULT_DEMO_WORKSPACE
    return cleaned
