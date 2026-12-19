"""Temporal anchor extraction, daterange containment, and recency decay math."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date

_MONTHS: dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_QUARTER_MONTH: dict[int, int] = {1: 2, 2: 5, 3: 8, 4: 11}

_ISO_DATE_RE = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
_QUARTER_RE = re.compile(r"\b[qQ]([1-4])\s+(20\d{2})\b|\b(20\d{2})\s+[qQ]([1-4])\b")
_MONTH_YEAR_RE = re.compile(
    r"\b(" + "|".join(_MONTHS.keys()) + r")\.?\s+(?:(\d{1,2}),?\s+)?(20\d{2})\b",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_COMPARE_KEYWORD_RE = re.compile(
    r"\b(?:compare|diff|changes?\s+between|versus|vs\.?)\b",
    re.IGNORECASE,
)
_CURRENT_KEYWORD_RE = re.compile(
    r"\b(?:today|now|current|currently|latest|present)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TemporalAnchor:
    as_of_date: date
    compare_mode: bool
    compare_date_a: date | None
    compare_date_b: date | None
    extracted_label: str
    source: str  # "explicit_iso", "quarter", "month_year", "year", "compare", "relative_today", "scrubber"
    scrubber_overridden: bool = False


def strip_temporal_tokens(question: str) -> str:
    """Remove dates, quarters, years, and compare keywords before semantic embedding."""
    cleaned = _ISO_DATE_RE.sub(" ", question)
    cleaned = _MONTH_YEAR_RE.sub(" ", cleaned)
    cleaned = _QUARTER_RE.sub(" ", cleaned)
    cleaned = _YEAR_RE.sub(" ", cleaned)
    cleaned = _COMPARE_KEYWORD_RE.sub(" ", cleaned)
    cleaned = _CURRENT_KEYWORD_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\b(?:on|in|as\s+of|from|between|during|at|the)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:?!")
    if len(cleaned) < 4:
        return question.strip()
    return cleaned


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _extract_ordered_dates(text: str, today: date) -> list[tuple[int, date, str]]:
    found: list[tuple[int, date, str]] = []
    occupied: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(not (end <= s or start >= e) for s, e in occupied)

    for m in _ISO_DATE_RE.finditer(text):
        occupied.append((m.start(), m.end()))
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            found.append((m.start(), d, "explicit_iso"))

    for m in _MONTH_YEAR_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        month = _MONTHS[m.group(1).lower()]
        day = int(m.group(2)) if m.group(2) else 15
        year = int(m.group(3))
        d = _safe_date(year, month, day)
        if d:
            found.append((m.start(), d, "month_year"))
            occupied.append((m.start(), m.end()))

    for m in _QUARTER_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        if m.group(1):
            q, year = int(m.group(1)), int(m.group(2))
        else:
            year, q = int(m.group(3)), int(m.group(4))
        d = date(year, _QUARTER_MONTH[q], 15)
        found.append((m.start(), d, "quarter"))
        occupied.append((m.start(), m.end()))

    for m in _YEAR_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        year = int(m.group(1))
        d = date(year, 6, 15)
        found.append((m.start(), d, "year"))
        occupied.append((m.start(), m.end()))

    if _CURRENT_KEYWORD_RE.search(text):
        m = _CURRENT_KEYWORD_RE.search(text)
        assert m is not None
        found.append((m.start(), today, "relative_today"))

    found.sort(key=lambda item: item[0])
    return found


def extract_temporal_anchor(
    question: str,
    scrubber_date: date | None = None,
    today: date | None = None,
    ignore_text_anchor: bool = False,
) -> TemporalAnchor:
    """Resolve target date (and optional A vs B compare pair) deterministically."""
    ref_today = today or date.today()
    fallback = scrubber_date or ref_today
    if ignore_text_anchor:
        return TemporalAnchor(
            as_of_date=fallback,
            compare_mode=False,
            compare_date_a=None,
            compare_date_b=None,
            extracted_label=f"As of {fallback.isoformat()} (scrubber pinned)",
            source="scrubber",
            scrubber_overridden=False,
        )

    candidates = _extract_ordered_dates(question, ref_today)
    has_compare = bool(_COMPARE_KEYWORD_RE.search(question))

    # Deduplicate consecutive identical dates while preserving order
    unique: list[tuple[date, str]] = []
    for _, dt, src in candidates:
        if not any(existing_dt == dt for existing_dt, _ in unique):
            unique.append((dt, src))

    if has_compare and len(unique) >= 2:
        dt_a, _ = unique[0]
        dt_b, _ = unique[1]
        if dt_a > dt_b:
            dt_a, dt_b = dt_b, dt_a
        return TemporalAnchor(
            as_of_date=dt_b,
            compare_mode=True,
            compare_date_a=dt_a,
            compare_date_b=dt_b,
            extracted_label=f"Compare {dt_a.isoformat()} vs {dt_b.isoformat()}",
            source="compare",
            scrubber_overridden=(scrubber_date is not None and scrubber_date != dt_b),
        )

    non_relative = [item for item in unique if item[1] != "relative_today"]
    if non_relative:
        dt, src = non_relative[0]
        return TemporalAnchor(
            as_of_date=dt,
            compare_mode=False,
            compare_date_a=None,
            compare_date_b=None,
            extracted_label=f"As of {dt.isoformat()} ({src.replace('_', ' ')})",
            source=src,
            scrubber_overridden=(scrubber_date is not None and scrubber_date != dt),
        )

    if unique and scrubber_date is None:
        dt, src = unique[0]
        return TemporalAnchor(
            as_of_date=dt,
            compare_mode=False,
            compare_date_a=None,
            compare_date_b=None,
            extracted_label=f"As of {dt.isoformat()} (current)",
            source=src,
            scrubber_overridden=False,
        )

    return TemporalAnchor(
        as_of_date=fallback,
        compare_mode=False,
        compare_date_a=None,
        compare_date_b=None,
        extracted_label=f"As of {fallback.isoformat()} (scrubber)",
        source="scrubber",
        scrubber_overridden=False,
    )


def date_in_half_open_range(
    target: date,
    valid_from: date,
    valid_to: date | None,
) -> bool:
    """Equivalent to PostgreSQL daterange(valid_from, valid_to, '[)') @> target."""
    if target < valid_from:
        return False
    if valid_to is not None and target >= valid_to:
        return False
    return True


def ranges_overlap(
    start_a: date,
    end_a: date | None,
    start_b: date,
    end_b: date | None,
) -> bool:
    """Equivalent to PostgreSQL daterange overlap operator (&&) on [start, end)."""
    left_before_right = end_a is not None and end_a <= start_b
    right_before_left = end_b is not None and end_b <= start_a
    return not (left_before_right or right_before_left)


def compute_recency_decay(
    as_of_date: date,
    valid_from: date,
    half_life_days: int = 365,
) -> tuple[float, int]:
    """Compute exponential recency decay exp(-ln(2)/half_life * delta_t)."""
    age_days = max(0, (as_of_date - valid_from).days)
    safe_half_life = max(1, half_life_days)
    decay_lambda = math.log(2.0) / float(safe_half_life)
    decay = math.exp(-decay_lambda * float(age_days))
    return round(decay, 6), age_days


def compute_combined_score(
    cosine_sim: float,
    recency_decay: float,
    alpha: float = 0.80,
) -> float:
    clamped_alpha = max(0.50, min(0.99, alpha))
    clamped_cos = max(0.0, min(1.0, cosine_sim))
    clamped_dec = max(0.0, min(1.0, recency_decay))
    score = clamped_alpha * clamped_cos + (1.0 - clamped_alpha) * clamped_dec
    return round(score, 6)
