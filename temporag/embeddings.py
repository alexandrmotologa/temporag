"""Deterministic 384-dimensional semantic embeddings for offline and pgvector parity."""

from __future__ import annotations

import hashlib
import math
import re

from temporag.config import EMBEDDING_DIM

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
        "our", "your", "their", "what", "when", "which", "how", "who", "does",
        "did", "can", "will", "would", "should", "could", "have", "has", "had",
        "into", "about", "over", "under", "been", "being", "than", "then", "also",
        "such", "per", "not", "all", "any", "its", "but", "you", "they", "them",
        "there", "here", "where", "while", "during", "between", "within", "after",
        "before", "each", "both", "more", "most", "other", "some", "only", "very",
    }
)

# Domain synonym clusters help semantic queries match policy sections reliably
_CONCEPT_CLUSTERS: dict[str, tuple[str, ...]] = {
    "concept_sla": (
        "sla", "uptime", "availability", "outage", "downtime", "credit", "credits",
        "response", "severity", "sev1", "incident", "latency", "support",
    ),
    "concept_warranty": (
        "warranty", "hardware", "device", "replacement", "rma", "defect", "repair",
        "appliance", "sensor", "coverage", "guarantee",
    ),
    "concept_rate_limit": (
        "rate", "limit", "limits", "cap", "quota", "rpm", "rps", "throttle",
        "burst", "requests", "api", "endpoint", "concurrency",
    ),
    "concept_pricing": (
        "price", "pricing", "tier", "tiers", "plan", "cost", "fee", "subscription",
        "seat", "seats", "billing", "annual", "monthly", "invoice", "discount",
    ),
    "concept_refund": (
        "refund", "refunds", "cancel", "cancellation", "moneyback", "return",
        "prorated", "termination", "window", "days", "credit",
    ),
    "concept_expense": (
        "expense", "expenses", "remote", "stipend", "travel", "hotel", "lodging",
        "meal", "meals", "flight", "reimbursement", "equipment", "desk", "chair",
    ),
    "concept_retention": (
        "retention", "retain", "archive", "purge", "delete", "deletion", "erasure",
        "gdpr", "backup", "backups", "logs", "audit", "telemetry", "encryption",
    ),
}

_TOKEN_TO_CONCEPTS: dict[str, list[str]] = {}
for _cluster, _terms in _CONCEPT_CLUSTERS.items():
    for _term in _terms:
        _TOKEN_TO_CONCEPTS.setdefault(_term, []).append(_cluster)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _hash_feature(feature: str, dim: int = EMBEDDING_DIM) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    bucket = int.from_bytes(digest[:4], "little") % dim
    sign = 1.0 if (digest[4] & 1) == 0 else -1.0
    return bucket, sign


def tokenize(text: str) -> list[str]:
    raw = _TOKEN_RE.findall(text.lower())
    return [tok for tok in raw if len(tok) >= 2 and tok not in _STOPWORDS]


def embed_text(text: str) -> list[float]:
    """Return an L2-normalized 384-dim embedding vector."""
    vec = [0.0] * EMBEDDING_DIM
    tokens = tokenize(text)
    if not tokens:
        vec[0] = 1.0
        return vec

    seen_concepts: set[str] = set()
    for tok in tokens:
        idx, sign = _hash_feature(f"tok:{tok}")
        vec[idx] += sign * 1.4

        # Simple suffix stemming helps match plurals and inflections
        if len(tok) > 4 and tok.endswith("s"):
            s_idx, s_sign = _hash_feature(f"tok:{tok[:-1]}")
            vec[s_idx] += s_sign * 0.9

        if len(tok) >= 4:
            for pos in range(len(tok) - 2):
                tri = tok[pos : pos + 3]
                t_idx, t_sign = _hash_feature(f"tri:{tri}")
                vec[t_idx] += t_sign * 0.28

        for concept in _TOKEN_TO_CONCEPTS.get(tok, ()):
            if concept not in seen_concepts:
                seen_concepts.add(concept)
                c_idx, c_sign = _hash_feature(f"concept:{concept}")
                vec[c_idx] += c_sign * 2.6

    for i in range(len(tokens) - 1):
        bg = f"bg:{tokens[i]}_{tokens[i + 1]}"
        b_idx, b_sign = _hash_feature(bg)
        vec[b_idx] += b_sign * 1.1

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        vec[0] = 1.0
        return vec
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return max(0.0, min(1.0, dot))


def vector_to_pg_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"
