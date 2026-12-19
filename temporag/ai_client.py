"""Optional Gemini grounded synthesis with strict Pydantic schema and deterministic fallback."""

from __future__ import annotations

import json
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from temporag.config import Settings


class GroundedAnswerSchema(BaseModel):
    answer: str = Field(min_length=1, max_length=2400)
    citations: list[str] = Field(default_factory=list, max_length=12)
    confidence: str = Field(default="high")


def build_deterministic_answer(
    question: str,
    as_of_date: str,
    active_chunks: list[dict[str, Any]],
    suppressed_count: int,
) -> dict[str, Any]:
    """Synthesize a strictly grounded verbatim answer using only active valid_period chunks."""
    if not active_chunks:
        return {
            "answer": (
                f"No policy version was active on {as_of_date} for the question: \"{question}\". "
                "The target date falls outside all recorded [valid_from, valid_to) intervals. "
                "Move the As-Of Date Scrubber forward or inspect /timeline for available effective dates."
            ),
            "citations": [],
            "confidence": "none",
            "mode": "deterministic_verbatim",
            "suppressed_note": f"{suppressed_count} out-of-range chunk(s) blocked.",
        }

    top = active_chunks[:3]
    lines: list[str] = [
        f"Active terms as of {as_of_date} (grounded strictly in {len(active_chunks)} valid-range chunk(s)):"
    ]
    citations: list[str] = []

    for idx, chunk in enumerate(top, start=1):
        valid_to = chunk.get("valid_to") or "open"
        tag = f"[{chunk['doc_slug']} {chunk['version_label']} | {chunk['valid_from']}..{valid_to}]"
        citations.append(tag)
        excerpt = " ".join(str(chunk["content"]).split())
        if len(excerpt) > 260:
            excerpt = excerpt[:257].rstrip() + "..."
        lines.append(f"{idx}. {chunk['section_heading']} {tag}: {excerpt}")

    if suppressed_count > 0:
        lines.append(
            f"Temporal guard blocked {suppressed_count} superseded or future chunk(s) outside {as_of_date}."
        )

    return {
        "answer": "\n".join(lines),
        "citations": citations,
        "confidence": "high" if float(top[0].get("cosine_sim", 0.0)) >= 0.25 else "medium",
        "mode": "deterministic_verbatim",
        "suppressed_note": f"{suppressed_count} out-of-range chunk(s) blocked.",
    }


def synthesize_grounded_answer(
    settings: Settings,
    question: str,
    as_of_date: str,
    active_chunks: list[dict[str, Any]],
    suppressed_count: int,
    rate_limit_allowed: bool = True,
) -> dict[str, Any]:
    """Use Gemini when configured and allowed; otherwise return deterministic verbatim synthesis."""
    fallback = build_deterministic_answer(question, as_of_date, active_chunks, suppressed_count)

    if not settings.gemini_api_key or not rate_limit_allowed or not active_chunks:
        if not rate_limit_allowed and settings.gemini_api_key:
            fallback["mode"] = "deterministic_rate_limited"
        return fallback

    evidence_blocks = []
    for chunk in active_chunks[:5]:
        valid_to = chunk.get("valid_to") or "open"
        evidence_blocks.append(
            f"SOURCE [{chunk['doc_slug']} {chunk['version_label']} | {chunk['valid_from']}..{valid_to}] "
            f"SECTION: {chunk['section_heading']}\n{chunk['content']}"
        )

    prompt = (
        "You are temporag, a bi-temporal policy retrieval assistant. "
        f"Answer the user question strictly using ONLY the active evidence valid on {as_of_date}. "
        "Do not invent dates or numbers. Do not use em dashes or en dashes. "
        "Return strict JSON matching {\"answer\": string, \"citations\": string[], \"confidence\": \"high\"|\"medium\"|\"low\"}.\n\n"
        f"QUESTION: {question}\n\n"
        "ACTIVE EVIDENCE:\n" + "\n\n---\n\n".join(evidence_blocks)
    )

    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                endpoint,
                params={"key": settings.gemini_api_key},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()

        raw_text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        parsed = GroundedAnswerSchema.model_validate(json.loads(raw_text))
        return {
            "answer": parsed.answer,
            "citations": parsed.citations,
            "confidence": parsed.confidence,
            "mode": "gemini_grounded",
            "suppressed_note": f"{suppressed_count} out-of-range chunk(s) blocked.",
        }
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, ValidationError):
        fallback["mode"] = "deterministic_fallback"
        return fallback
