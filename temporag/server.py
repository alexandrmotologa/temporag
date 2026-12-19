"""FastAPI server exposing bi-temporal retrieval, clause diffs, and atomic version publishing."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from temporag import __version__
from temporag.ai_client import synthesize_grounded_answer
from temporag.config import (
    DEFAULT_ALPHA,
    DEFAULT_DEMO_WORKSPACE,
    DEFAULT_HALF_LIFE_DAYS,
    EMBEDDING_DIM,
    EMBEDDING_MODEL_ID,
    MAX_POLICY_BYTES,
    MAX_POLICY_CHARS,
    MAX_QUERY_CHARS,
    RATE_LIMIT_BURST_MAX,
    RATE_LIMIT_BURST_WINDOW_SEC,
    RATE_LIMIT_DAILY_GLOBAL_MAX,
    RATE_LIMIT_DAILY_IP_MAX,
    Settings,
    default_today,
    load_settings,
)
from temporag.differ import compute_clause_diff
from temporag.embeddings import embed_text
from temporag.storage import (
    ConflictError,
    SQLiteTemporalStore,
    SupabaseTemporalStore,
    build_store,
    resolve_workspace_id,
)
from temporag.temporal import (
    date_in_half_open_range,
    extract_temporal_anchor,
    ranges_overlap,
    strip_temporal_tokens,
)
from temporag.webhook import WebhookValidationError, send_cutover_webhook

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")


class QueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=MAX_QUERY_CHARS)
    as_of_date: date | None = None
    ignore_text_anchor: bool = False
    compare_naive: bool = True
    compare_date_a: date | None = None
    compare_date_b: date | None = None
    alpha: float = Field(default=DEFAULT_ALPHA, ge=0.50, le=0.99)
    half_life_days: int = Field(default=DEFAULT_HALF_LIFE_DAYS, ge=30, le=1825)
    limit: int = Field(default=6, ge=1, le=12)
    known_at: datetime | None = None

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Question must contain at least 2 non-space characters.")
        return cleaned


class DiffRequest(BaseModel):
    doc_slug: str = Field(min_length=2, max_length=64)
    from_version: str = Field(min_length=2, max_length=16)
    to_version: str = Field(min_length=2, max_length=16)


class PublishBaseRequest(BaseModel):
    doc_slug: str = Field(min_length=3, max_length=64)
    title: str = Field(min_length=3, max_length=140)
    category: str = Field(default="Commercial & Pricing", min_length=2, max_length=60)
    owner_team: str = Field(default="Policy Ops", min_length=2, max_length=80)
    effective_date: date
    summary: str = Field(default="", max_length=280)
    change_note: str = Field(default="", max_length=500)
    body_markdown: str = Field(min_length=24, max_length=MAX_POLICY_CHARS)

    @field_validator("doc_slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _SLUG_RE.match(cleaned):
            raise ValueError("doc_slug must be 3 to 64 lowercase letters, numbers, or hyphens.")
        return cleaned

    @field_validator("body_markdown")
    @classmethod
    def validate_body_size(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_POLICY_BYTES:
            raise ValueError("Policy body exceeds maximum size of 4 MB.")
        return value.strip()


class PublishCommitRequest(PublishBaseRequest):
    author_name: str = Field(min_length=2, max_length=100)
    confirm_cutover: bool = False


def _hash_ip(request: Request, salt: str) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    client_ip = forwarded.split(",")[0].strip() if forwarded else (
        request.client.host if request.client else "unknown"
    )
    return hashlib.sha256(f"{salt}:{client_ip}".encode()).hexdigest()[:16]


def _check_ai_rate_limit(
    store: SQLiteTemporalStore | SupabaseTemporalStore,
    settings: Settings,
    request: Request,
) -> tuple[bool, str]:
    ip_hash = _hash_ip(request, settings.ip_salt)
    day_key = datetime.now(UTC).strftime("%Y-%m-%d")

    burst = store.consume_rate_limit(
        f"burst:{ip_hash}", RATE_LIMIT_BURST_MAX, RATE_LIMIT_BURST_WINDOW_SEC
    )
    if not burst.get("allowed", True):
        return False, "burst_limit"

    daily_ip = store.consume_rate_limit(
        f"daily:{day_key}:{ip_hash}", RATE_LIMIT_DAILY_IP_MAX, 86_400
    )
    if not daily_ip.get("allowed", True):
        return False, "daily_ip_limit"

    daily_global = store.consume_rate_limit(
        f"global:{day_key}", RATE_LIMIT_DAILY_GLOBAL_MAX, 86_400
    )
    if not daily_global.get("allowed", True):
        return False, "daily_global_limit"

    return True, "ok"


def _find_doc_entry(timeline: list[dict[str, Any]], doc_slug: str) -> dict[str, Any] | None:
    for item in timeline:
        if item["doc_slug"] == doc_slug:
            return item
    return None


def _build_cutover_preview(
    timeline: list[dict[str, Any]],
    payload: PublishBaseRequest,
) -> dict[str, Any]:
    doc = _find_doc_entry(timeline, payload.doc_slug)
    if not doc or not doc["versions"]:
        return {
            "is_new_document": True,
            "doc_slug": payload.doc_slug,
            "next_version_label": "v1",
            "effective_date": payload.effective_date.isoformat(),
            "collision": False,
            "collision_reason": None,
            "closes_version": None,
            "diff": None,
        }

    versions = doc["versions"]
    latest = versions[-1]
    latest_from = date.fromisoformat(latest["valid_from"])
    latest_to = date.fromisoformat(latest["valid_to"]) if latest["valid_to"] else None

    collision = False
    collision_reason: str | None = None
    if payload.effective_date <= latest_from:
        collision = True
        collision_reason = (
            f"Effective date {payload.effective_date.isoformat()} must be strictly after "
            f"latest version {latest['version_label']} start date {latest_from.isoformat()}."
        )
    elif latest_to is not None and ranges_overlap(latest_from, latest_to, payload.effective_date, None):
        collision = True
        collision_reason = (
            f"Effective date {payload.effective_date.isoformat()} overlaps existing interval "
            f"[{latest_from.isoformat()}, {latest_to.isoformat()})."
        )

    next_label = f"v{int(latest['version_number']) + 1}"
    closes = None
    if not collision and latest_to is None:
        closes = {
            "version_label": latest["version_label"],
            "previous_range": f"[{latest['valid_from']}, open)",
            "closed_range": f"[{latest['valid_from']}, {payload.effective_date.isoformat()})",
        }

    diff = compute_clause_diff(
        latest["body_markdown"],
        payload.body_markdown,
        from_label=latest["version_label"],
        to_label=next_label,
    )

    return {
        "is_new_document": False,
        "doc_slug": payload.doc_slug,
        "next_version_label": next_label,
        "effective_date": payload.effective_date.isoformat(),
        "collision": collision,
        "collision_reason": collision_reason,
        "closes_version": closes,
        "diff": diff,
    }


def _build_compare_snapshot(
    store: SQLiteTemporalStore | SupabaseTemporalStore,
    workspace_id: str,
    query_vec: list[float],
    date_a: date,
    date_b: date,
    alpha: float,
    half_life_days: int,
    known_at_iso: str | None,
) -> dict[str, Any]:
    chunks_a = store.search_chunks(
        workspace_id, query_vec, date_a, alpha, half_life_days, limit=3, mode="temporal", known_at=known_at_iso
    )
    chunks_b = store.search_chunks(
        workspace_id, query_vec, date_b, alpha, half_life_days, limit=3, mode="temporal", known_at=known_at_iso
    )

    timeline = store.get_timeline(workspace_id)
    primary_slug = None
    if chunks_b:
        primary_slug = chunks_b[0]["doc_slug"]
    elif chunks_a:
        primary_slug = chunks_a[0]["doc_slug"]

    doc_diff = None
    doc_title = None
    ver_a_label = None
    ver_b_label = None
    if primary_slug:
        doc = _find_doc_entry(timeline, primary_slug)
        if doc:
            doc_title = doc["title"]
            ver_a = next(
                (
                    v
                    for v in doc["versions"]
                    if date_in_half_open_range(
                        date_a,
                        date.fromisoformat(v["valid_from"]),
                        date.fromisoformat(v["valid_to"]) if v["valid_to"] else None,
                    )
                ),
                None,
            )
            ver_b = next(
                (
                    v
                    for v in doc["versions"]
                    if date_in_half_open_range(
                        date_b,
                        date.fromisoformat(v["valid_from"]),
                        date.fromisoformat(v["valid_to"]) if v["valid_to"] else None,
                    )
                ),
                None,
            )
            ver_a_label = ver_a["version_label"] if ver_a else "none"
            ver_b_label = ver_b["version_label"] if ver_b else "none"
            body_a = ver_a["body_markdown"] if ver_a else ""
            body_b = ver_b["body_markdown"] if ver_b else ""
            doc_diff = compute_clause_diff(
                body_a,
                body_b,
                from_label=f"{ver_a_label} ({date_a.isoformat()})",
                to_label=f"{ver_b_label} ({date_b.isoformat()})",
            )

    return {
        "date_a": date_a.isoformat(),
        "date_b": date_b.isoformat(),
        "doc_slug": primary_slug,
        "doc_title": doc_title,
        "version_a_label": ver_a_label,
        "version_b_label": ver_b_label,
        "chunks_a": chunks_a,
        "chunks_b": chunks_b,
        "diff": doc_diff,
    }


def create_app(
    settings_override: Settings | None = None,
    store_override: SQLiteTemporalStore | SupabaseTemporalStore | None = None,
) -> FastAPI:
    settings = settings_override or load_settings()
    store = store_override or build_store(settings)

    application = FastAPI(
        title="temporag API",
        version=__version__,
        description="Bi-temporal versioned RAG engine using PostgreSQL daterange (GiST) and pgvector.",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Workspace-Id"],
    )

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @application.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "temporag",
            "version": __version__,
            "storage_backend": "supabase" if isinstance(store, SupabaseTemporalStore) else "sqlite",
            "embedding_model": EMBEDDING_MODEL_ID,
            "embedding_dim": EMBEDDING_DIM,
            "ai_synthesis_configured": bool(settings.gemini_api_key),
            "default_workspace": DEFAULT_DEMO_WORKSPACE,
            "today": default_today().isoformat(),
        }

    @application.get("/api/timeline")
    def get_timeline(
        x_workspace_id: str | None = Header(default=None),
        workspace_id: str | None = Query(default=None),
    ) -> dict[str, Any]:
        ws = resolve_workspace_id(x_workspace_id or workspace_id)
        documents = store.get_timeline(ws)
        all_dates: list[str] = []
        version_count = 0
        for doc in documents:
            for v in doc["versions"]:
                version_count += 1
                all_dates.append(v["valid_from"])
        return {
            "workspace_id": ws,
            "storage_backend": "supabase" if isinstance(store, SupabaseTemporalStore) else "sqlite",
            "document_count": len(documents),
            "version_count": version_count,
            "earliest_date": min(all_dates) if all_dates else "2024-01-01",
            "documents": documents,
        }

    @application.post("/api/query")
    def run_temporal_query(
        payload: QueryRequest,
        request: Request,
        x_workspace_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        ws = resolve_workspace_id(x_workspace_id)
        anchor = extract_temporal_anchor(
            payload.question,
            scrubber_date=payload.as_of_date,
            today=default_today(),
            ignore_text_anchor=payload.ignore_text_anchor,
        )
        effective_date = anchor.as_of_date
        known_at_iso = payload.known_at.isoformat() if payload.known_at else None

        semantic_query = strip_temporal_tokens(payload.question)
        query_vec = embed_text(semantic_query)

        active_chunks = store.search_chunks(
            workspace_id=ws,
            query_embedding=query_vec,
            as_of_date=effective_date,
            alpha=payload.alpha,
            half_life_days=payload.half_life_days,
            limit=payload.limit,
            mode="temporal",
            known_at=known_at_iso,
        )

        suppressed_chunks = store.search_chunks(
            workspace_id=ws,
            query_embedding=query_vec,
            as_of_date=effective_date,
            alpha=payload.alpha,
            half_life_days=payload.half_life_days,
            limit=6,
            mode="superseded",
            known_at=known_at_iso,
        )

        naive_chunks: list[dict[str, Any]] = []
        naive_stale_leaks = 0
        if payload.compare_naive:
            naive_chunks = store.search_chunks(
                workspace_id=ws,
                query_embedding=query_vec,
                as_of_date=effective_date,
                alpha=payload.alpha,
                half_life_days=payload.half_life_days,
                limit=payload.limit,
                mode="naive",
                known_at=known_at_iso,
            )
            naive_stale_leaks = sum(1 for c in naive_chunks if not c.get("is_active_on_date"))

        # Check rate limit before invoking optional Gemini synthesis
        rate_allowed = True
        rate_reason = "ok"
        if settings.gemini_api_key:
            rate_allowed, rate_reason = _check_ai_rate_limit(store, settings, request)

        synthesis = synthesize_grounded_answer(
            settings=settings,
            question=payload.question,
            as_of_date=effective_date.isoformat(),
            active_chunks=active_chunks,
            suppressed_count=len(suppressed_chunks),
            rate_limit_allowed=rate_allowed,
        )
        synthesis["rate_limit_status"] = rate_reason

        compare_snapshot = None
        if payload.compare_date_a and payload.compare_date_b:
            da, db = payload.compare_date_a, payload.compare_date_b
            if da > db:
                da, db = db, da
            compare_snapshot = _build_compare_snapshot(
                store, ws, query_vec, da, db, payload.alpha, payload.half_life_days, known_at_iso
            )
        elif anchor.compare_mode and anchor.compare_date_a and anchor.compare_date_b:
            compare_snapshot = _build_compare_snapshot(
                store,
                ws,
                query_vec,
                anchor.compare_date_a,
                anchor.compare_date_b,
                payload.alpha,
                payload.half_life_days,
                known_at_iso,
            )

        sql_preview = (
            f"-- Bound parameters: $workspace_id, $as_of_date = '{effective_date.isoformat()}', "
            f"$alpha = {payload.alpha:.2f}, $half_life = {payload.half_life_days}, $limit = {payload.limit}\n"
            f"WITH hnsw_candidates AS (\n"
            f"  SELECT id, doc_slug, version_label, section_heading, content, valid_from, valid_to,\n"
            f"         (1 - (embedding <=> $query_vec)) AS cosine_sim\n"
            f"  FROM public.temporag_chunks\n"
            f"  WHERE workspace_id = $workspace_id\n"
            f"    AND valid_period @> $as_of_date::date"
        )
        if known_at_iso:
            sql_preview += f"\n    AND recorded_at <= $known_at::timestamptz  -- '{known_at_iso}'"
        sql_preview += (
            f"\n  ORDER BY embedding <=> $query_vec ASC\n"
            f"  LIMIT {max(payload.limit * 8, 60)}\n"
            f")\n"
            f"SELECT *,\n"
            f"       $alpha * cosine_sim + (1 - $alpha) * exp(-(ln(2)/$half_life) * GREATEST(0, $as_of_date - valid_from)) AS score\n"
            f"FROM hnsw_candidates\n"
            f"ORDER BY score DESC\n"
            f"LIMIT $limit;"
        )

        store.log_event(
            workspace_id=ws,
            event_type="temporal_query",
            doc_slug=active_chunks[0]["doc_slug"] if active_chunks else None,
            as_of_date=effective_date,
            summary=f"Query as of {effective_date.isoformat()}: {len(active_chunks)} active, {len(suppressed_chunks)} blocked",
            details={
                "question_preview": payload.question[:120],
                "anchor_source": anchor.source,
                "alpha": payload.alpha,
                "half_life_days": payload.half_life_days,
                "naive_stale_leaks": naive_stale_leaks,
                "synthesis_mode": synthesis["mode"],
            },
        )

        return {
            "workspace_id": ws,
            "question": payload.question,
            "as_of_date": effective_date.isoformat(),
            "known_at": known_at_iso,
            "anchor": {
                "label": anchor.extracted_label,
                "source": anchor.source,
                "compare_mode": bool(compare_snapshot),
                "scrubber_overridden": anchor.scrubber_overridden,
                "semantic_query": semantic_query,
            },
            "scoring": {
                "alpha": payload.alpha,
                "half_life_days": payload.half_life_days,
            },
            "sql_preview": sql_preview,
            "synthesis": synthesis,
            "active_chunks": active_chunks,
            "suppressed_chunks": suppressed_chunks,
            "naive_chunks": naive_chunks,
            "naive_stale_leaks": naive_stale_leaks,
            "compare": compare_snapshot,
        }

    @application.post("/api/diff")
    def diff_versions(
        payload: DiffRequest,
        x_workspace_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        ws = resolve_workspace_id(x_workspace_id)
        timeline = store.get_timeline(ws)
        doc = _find_doc_entry(timeline, payload.doc_slug)
        if not doc:
            raise HTTPException(status_code=404, detail=f"Policy family '{payload.doc_slug}' not found.")

        if payload.from_version == payload.to_version:
            raise HTTPException(
                status_code=400,
                detail="Select two distinct version labels to compute a clause diff.",
            )

        ver_from = next((v for v in doc["versions"] if v["version_label"] == payload.from_version), None)
        ver_to = next((v for v in doc["versions"] if v["version_label"] == payload.to_version), None)
        if not ver_from or not ver_to:
            raise HTTPException(status_code=404, detail="Requested version label not found for this policy.")

        diff = compute_clause_diff(
            ver_from["body_markdown"],
            ver_to["body_markdown"],
            from_label=ver_from["version_label"],
            to_label=ver_to["version_label"],
        )
        return {
            "doc_slug": doc["doc_slug"],
            "title": doc["title"],
            "category": doc["category"],
            "from_version": {
                "version_label": ver_from["version_label"],
                "valid_from": ver_from["valid_from"],
                "valid_to": ver_from["valid_to"],
                "author_name": ver_from["author_name"],
            },
            "to_version": {
                "version_label": ver_to["version_label"],
                "valid_from": ver_to["valid_from"],
                "valid_to": ver_to["valid_to"],
                "author_name": ver_to["author_name"],
            },
            "diff": diff,
        }

    @application.post("/api/publish/preview")
    def preview_publish(
        payload: PublishBaseRequest,
        x_workspace_id: str | None = Header(default=None),
    ) -> dict[str, Any]:
        ws = resolve_workspace_id(x_workspace_id)
        timeline = store.get_timeline(ws)
        return {
            "workspace_id": ws,
            **_build_cutover_preview(timeline, payload),
        }

    @application.post("/api/publish")
    def commit_publish(
        payload: PublishCommitRequest,
        x_workspace_id: str | None = Header(default=None),
    ) -> JSONResponse:
        if not payload.confirm_cutover:
            raise HTTPException(
                status_code=400,
                detail="Human Publish Sign-Off required: check confirm_cutover before committing version cutover.",
            )

        ws = resolve_workspace_id(x_workspace_id)
        if ws == DEFAULT_DEMO_WORKSPACE and settings.use_supabase:
            # Keep public reference demo workspace clean; instruct clients to send their own workspace ID
            raise HTTPException(
                status_code=403,
                detail="The shared demo-archive workspace is read-only. Provide a personal X-Workspace-Id to publish versions.",
            )

        try:
            result = store.publish_version(
                workspace_id=ws,
                doc_slug=payload.doc_slug,
                title=payload.title,
                category=payload.category,
                owner_team=payload.owner_team,
                effective_date=payload.effective_date,
                author_name=payload.author_name.strip(),
                summary=payload.summary.strip(),
                change_note=payload.change_note.strip(),
                body_markdown=payload.body_markdown,
            )
        except ConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        webhook_status: dict[str, Any] = {"sent": False, "reason": "not_configured"}
        if settings.webhook_url:
            try:
                webhook_status = send_cutover_webhook(
                    url=settings.webhook_url,
                    secret=settings.webhook_hmac_secret,
                    payload={
                        "event": "temporag.version_published",
                        "workspace_id": ws,
                        "doc_slug": payload.doc_slug,
                        "version_label": result.get("version_label"),
                        "closed_version_label": result.get("closed_version_label"),
                        "effective_date": payload.effective_date.isoformat(),
                        "author_name": payload.author_name.strip(),
                    },
                )
            except WebhookValidationError as exc:
                webhook_status = {"sent": False, "reason": f"blocked: {exc}"}

        return JSONResponse(
            status_code=201,
            content={
                "workspace_id": ws,
                "published": result,
                "webhook": webhook_status,
            },
        )

    @application.get("/api/audit")
    def get_audit(
        x_workspace_id: str | None = Header(default=None),
        limit: int = Query(default=40, ge=1, le=200),
    ) -> dict[str, Any]:
        ws = resolve_workspace_id(x_workspace_id)
        events = store.get_audit_log(ws, limit=limit)
        return {"workspace_id": ws, "events": events}

    return application


app = create_app()
