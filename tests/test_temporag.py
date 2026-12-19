"""Unit and API tests for temporag bi-temporal retrieval, decay, diff, webhook, and cutover."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from temporag.config import Settings
from temporag.differ import chunk_markdown_policy, compute_clause_diff
from temporag.embeddings import cosine_similarity, embed_text
from temporag.server import create_app
from temporag.storage import ConflictError, SQLiteTemporalStore
from temporag.temporal import (
    compute_combined_score,
    compute_recency_decay,
    date_in_half_open_range,
    extract_temporal_anchor,
    ranges_overlap,
    strip_temporal_tokens,
)
from temporag.webhook import WebhookValidationError, compute_signature, validate_webhook_url


def _make_test_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test_temporag.db"
    settings = Settings(
        env="test",
        storage_mode="sqlite",
        sqlite_path=db_path,
        supabase_url="",
        supabase_anon_key="",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        webhook_url="",
        webhook_hmac_secret="",
        ip_salt="test-salt",
        allowed_origins=("http://localhost:3000",),
    )
    store = SQLiteTemporalStore(db_path)
    app = create_app(settings_override=settings, store_override=store)
    return TestClient(app)


def test_half_open_daterange_containment() -> None:
    start = date(2024, 1, 1)
    end = date(2025, 1, 1)
    assert date_in_half_open_range(date(2023, 12, 31), start, end) is False
    assert date_in_half_open_range(date(2024, 1, 1), start, end) is True
    assert date_in_half_open_range(date(2024, 12, 31), start, end) is True
    assert date_in_half_open_range(date(2025, 1, 1), start, end) is False
    # Open-ended interval
    assert date_in_half_open_range(date(2029, 6, 15), date(2026, 1, 1), None) is True


def test_daterange_overlap_detection() -> None:
    # Adjacent half-open ranges [2024-01-01, 2025-01-01) and [2025-01-01, 2026-01-01) do NOT overlap
    assert ranges_overlap(date(2024, 1, 1), date(2025, 1, 1), date(2025, 1, 1), date(2026, 1, 1)) is False
    # Overlapping interior
    assert ranges_overlap(date(2024, 1, 1), date(2025, 1, 1), date(2024, 12, 31), None) is True
    # Two open-ended intervals always overlap
    assert ranges_overlap(date(2024, 1, 1), None, date(2026, 1, 1), None) is True


def test_temporal_anchor_extraction() -> None:
    today = date(2026, 12, 19)

    iso = extract_temporal_anchor("What SLA applied on 2025-03-15?", today=today)
    assert iso.as_of_date == date(2025, 3, 15)
    assert iso.source == "explicit_iso"
    assert iso.compare_mode is False

    month = extract_temporal_anchor("Pricing tiers in March 2025", today=today)
    assert month.as_of_date == date(2025, 3, 15)
    assert month.source == "month_year"

    quarter = extract_temporal_anchor("What were API caps in Q1 2025?", today=today)
    assert quarter.as_of_date == date(2025, 2, 15)
    assert quarter.source == "quarter"

    comp = extract_temporal_anchor("Compare 2024 vs 2026 hardware warranty", today=today)
    assert comp.compare_mode is True
    assert comp.compare_date_a == date(2024, 6, 15)
    assert comp.compare_date_b == date(2026, 6, 15)

    # Scrubber fallback when no explicit date is in the question
    scrub = extract_temporal_anchor("What is our standard refund window?", scrubber_date=date(2025, 4, 1), today=today)
    assert scrub.as_of_date == date(2025, 4, 1)
    assert scrub.source == "scrubber"

    # Invalid calendar date like 2025-02-29 must not crash and falls back cleanly
    invalid = extract_temporal_anchor("Check policy on 2025-02-29", scrubber_date=date(2026, 6, 1), today=today)
    assert invalid.as_of_date == date(2026, 6, 1)


def test_recency_decay_and_combined_score() -> None:
    decay_0, age_0 = compute_recency_decay(date(2026, 1, 1), date(2026, 1, 1), half_life_days=365)
    assert age_0 == 0
    assert decay_0 == pytest.approx(1.0, abs=1e-6)

    decay_hl, age_hl = compute_recency_decay(date(2026, 1, 1), date(2025, 1, 1), half_life_days=365)
    assert age_hl == 365
    assert decay_hl == pytest.approx(0.5, abs=1e-4)

    score = compute_combined_score(0.8, 0.5, alpha=0.8)
    assert score == pytest.approx(0.8 * 0.8 + 0.2 * 0.5, abs=1e-6)


def test_embeddings_semantic_ordering() -> None:
    q = embed_text("enterprise uptime SLA response time")
    sla = embed_text("Enterprise Production monthly uptime commitment and Severity 1 incident response time")
    expense = embed_text("Home office setup stipend and hotel lodging reimbursement per night")
    assert len(q) == 384
    assert cosine_similarity(q, sla) > cosine_similarity(q, expense)


def test_clause_diff_and_chunking() -> None:
    v1 = "# Policy\n\n## Warranty\nHardware warranty is 12 months.\nNo advance RMA."
    v2 = "# Policy\n\n## Warranty\nHardware warranty is 36 months.\nAdvance RMA ships overnight.\nTrade-in credit available."
    diff = compute_clause_diff(v1, v2, from_label="v1", to_label="v3")
    assert diff["stats"]["modified"] >= 1
    assert diff["stats"]["added"] >= 1
    assert "Warranty" in diff["changed_sections"]

    chunks = chunk_markdown_policy(v2)
    assert len(chunks) >= 1
    assert chunks[0]["section_heading"] == "Warranty"


def test_webhook_anti_ssrf_and_hmac() -> None:
    for bad_url in [
        "http://example.com/hook",
        "https://localhost/hook",
        "https://127.0.0.1/hook",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.5/internal",
        "https://user:pass@example.com/hook",
        "https://service.internal/hook",
    ]:
        with pytest.raises(WebhookValidationError):
            validate_webhook_url(bad_url)

    sig = compute_signature("secret-key", "1700000000", b'{"ok":true}')
    assert sig.startswith("sha256=")
    assert len(sig) == 71


def test_sqlite_atomic_cutover_and_conflict_block(tmp_path: Path) -> None:
    store = SQLiteTemporalStore(tmp_path / "cutover.db")
    ws = "unit-ws"
    store.ensure_seeded(ws)

    # Publishing retroactive version before v3 valid_from (2026-01-01) must fail
    with pytest.raises(ConflictError):
        store.publish_version(
            workspace_id=ws,
            doc_slug="enterprise-sla",
            title="Enterprise SLA and Uptime Credits",
            category="Legal & SLA",
            owner_team="Platform Reliability",
            effective_date=date(2025, 12, 31),
            author_name="Test Reviewer",
            summary="Conflict test",
            change_note="Should fail",
            body_markdown="# Enterprise SLA\n\n## Monthly Availability Commitment\nInvalid retroactive edit.",
        )

    # Future-dated v4 closes v3 at 2027-02-01 atomically
    res = store.publish_version(
        workspace_id=ws,
        doc_slug="enterprise-sla",
        title="Enterprise SLA and Uptime Credits",
        category="Legal & SLA",
        owner_team="Platform Reliability",
        effective_date=date(2027, 2, 1),
        author_name="Alexandr Motologa",
        summary="Scheduled 99.99% uptime commitment",
        change_note="Planned FY2027 upgrade",
        body_markdown="# Enterprise SLA (2027)\n\n## Monthly Availability Commitment\nGuaranteed 99.99% monthly uptime across global regions.",
    )
    assert res["version_label"] == "v4"
    assert res["closed_version_label"] == "v3"

    q_vec = embed_text("enterprise uptime SLA commitment")
    on_jan_31 = store.search_chunks(ws, q_vec, date(2027, 1, 31), limit=4, mode="temporal")
    assert any(c["doc_slug"] == "enterprise-sla" and c["version_label"] == "v3" for c in on_jan_31)
    assert not any(c["doc_slug"] == "enterprise-sla" and c["version_label"] == "v4" for c in on_jan_31)

    on_feb_01 = store.search_chunks(ws, q_vec, date(2027, 2, 1), limit=4, mode="temporal")
    assert any(c["doc_slug"] == "enterprise-sla" and c["version_label"] == "v4" for c in on_feb_01)
    assert not any(c["doc_slug"] == "enterprise-sla" and c["version_label"] == "v3" for c in on_feb_01)


def test_api_end_to_end_flows(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)
    headers = {"X-Workspace-Id": "pytest-ws-01"}

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["embedding_dim"] == 384

    timeline = client.get("/api/timeline", headers=headers)
    assert timeline.status_code == 200
    data = timeline.json()
    assert data["document_count"] == 5
    assert data["version_count"] == 15

    # Query as of 2025-03-15 returns only v2 terms for enterprise-sla
    q_2025 = client.post(
        "/api/query",
        headers=headers,
        json={
            "question": "What is our enterprise SLA uptime and Sev-1 response time?",
            "as_of_date": "2025-03-15",
            "compare_naive": True,
        },
    )
    assert q_2025.status_code == 200
    body_2025 = q_2025.json()
    sla_active = [c for c in body_2025["active_chunks"] if c["doc_slug"] == "enterprise-sla"]
    assert sla_active
    assert all(c["version_label"] == "v2" for c in sla_active)
    assert len(body_2025["suppressed_chunks"]) > 0
    assert "99.9%" in body_2025["synthesis"]["answer"]

    # Query before v1 returns zero active chunks cleanly
    q_2023 = client.post(
        "/api/query",
        headers=headers,
        json={
            "question": "What is our hardware warranty?",
            "as_of_date": "2023-05-01",
            "compare_naive": True,
        },
    )
    assert q_2023.status_code == 200
    assert q_2023.json()["active_chunks"] == []
    assert q_2023.json()["synthesis"]["confidence"] == "none"

    # Compare natural-language anchor triggers diff
    q_cmp = client.post(
        "/api/query",
        headers=headers,
        json={
            "question": "Compare 2024 vs 2026 hardware warranty and API rate cap",
            "compare_naive": False,
        },
    )
    assert q_cmp.status_code == 200
    assert q_cmp.json()["compare"] is not None
    assert q_cmp.json()["compare"]["diff"]["stats"]["total_changes"] > 0

    # Diff endpoint v1 -> v3
    diff_resp = client.post(
        "/api/diff",
        headers=headers,
        json={"doc_slug": "api-limits-warranty", "from_version": "v1", "to_version": "v3"},
    )
    assert diff_resp.status_code == 200
    assert diff_resp.json()["diff"]["stats"]["total_changes"] > 0

    # Publish without sign-off fails 400
    no_signoff = client.post(
        "/api/publish",
        headers=headers,
        json={
            "doc_slug": "remote-expense-cap",
            "title": "Remote Work and Travel Expense Cap",
            "category": "HR & Finance",
            "owner_team": "People Operations",
            "effective_date": "2027-01-01",
            "author_name": "Alexandr Motologa",
            "summary": "Updated FY2027 allowance",
            "change_note": "Increased stipend",
            "body_markdown": "# Remote Work (2027)\n\n## Home Office Setup Stipend\nRemote employees receive $1,500 setup stipend.",
            "confirm_cutover": False,
        },
    )
    assert no_signoff.status_code == 400

    # Preview works and reports closing v3
    preview = client.post(
        "/api/publish/preview",
        headers=headers,
        json={
            "doc_slug": "remote-expense-cap",
            "title": "Remote Work and Travel Expense Cap",
            "category": "HR & Finance",
            "owner_team": "People Operations",
            "effective_date": "2027-01-01",
            "body_markdown": "# Remote Work (2027)\n\n## Home Office Setup Stipend\nRemote employees receive $1,500 setup stipend.",
        },
    )
    assert preview.status_code == 200
    assert preview.json()["collision"] is False
    assert preview.json()["closes_version"]["version_label"] == "v3"

    # Commit with sign-off succeeds
    published = client.post(
        "/api/publish",
        headers=headers,
        json={
            "doc_slug": "remote-expense-cap",
            "title": "Remote Work and Travel Expense Cap",
            "category": "HR & Finance",
            "owner_team": "People Operations",
            "effective_date": "2027-01-01",
            "author_name": "Alexandr Motologa",
            "summary": "Updated FY2027 allowance",
            "change_note": "Increased stipend",
            "body_markdown": "# Remote Work (2027)\n\n## Home Office Setup Stipend\nRemote employees receive $1,500 setup stipend.",
            "confirm_cutover": True,
        },
    )
    assert published.status_code == 201
    assert published.json()["published"]["version_label"] == "v4"

    # Audit log captures queries and publish
    audit = client.get("/api/audit", headers=headers)
    assert audit.status_code == 200
    assert len(audit.json()["events"]) >= 4


def test_strip_temporal_tokens_and_scrubber_override() -> None:
    cleaned = strip_temporal_tokens("Compare 2024 vs 2026 hardware warranty and API rate cap?")
    assert "2024" not in cleaned
    assert "2026" not in cleaned
    assert "compare" not in cleaned.lower()
    assert "hardware warranty" in cleaned.lower()

    today = date(2026, 12, 19)
    overridden = extract_temporal_anchor(
        "What SLA applied in March 2025?",
        scrubber_date=date(2026, 12, 19),
        today=today,
    )
    assert overridden.as_of_date == date(2025, 3, 15)
    assert overridden.scrubber_overridden is True

    pinned = extract_temporal_anchor(
        "What SLA applied in March 2025?",
        scrubber_date=date(2026, 12, 19),
        today=today,
        ignore_text_anchor=True,
    )
    assert pinned.as_of_date == date(2026, 12, 19)
    assert pinned.scrubber_overridden is False
    assert pinned.source == "scrubber"


def test_known_at_alpha_superseded_and_diff_guards(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)
    headers = {"X-Workspace-Id": "pytest-ws-audit"}

    # Transaction-time filter excludes versions recorded after 2025-06-01
    q_hist = client.post(
        "/api/query",
        headers=headers,
        json={
            "question": "What is our enterprise SLA uptime guarantee?",
            "as_of_date": "2026-12-19",
            "known_at": "2025-06-01T00:00:00Z",
            "compare_naive": False,
        },
    )
    assert q_hist.status_code == 200
    assert all(c["recorded_at"] <= "2025-06-01T00:00:00+00:00" for c in q_hist.json()["active_chunks"])

    # In 2024, future chunks must have recency_decay == 0.0 and superseded list sorted strictly by cosine_sim
    q_2024 = client.post(
        "/api/query",
        headers=headers,
        json={
            "question": "hardware warranty and API rate cap",
            "as_of_date": "2024-06-15",
            "compare_naive": False,
        },
    )
    assert q_2024.status_code == 200
    suppressed = q_2024.json()["suppressed_chunks"]
    assert suppressed
    cos_vals = [c["cosine_sim"] for c in suppressed]
    assert cos_vals == sorted(cos_vals, reverse=True)
    for c in suppressed:
        if c["valid_from"] > "2024-06-15":
            assert c["recency_decay"] == 0.0

    # Changing alpha and half_life_days updates combined_score deterministically
    q_a = client.post(
        "/api/query",
        headers=headers,
        json={
            "question": "enterprise SLA uptime",
            "as_of_date": "2026-12-19",
            "alpha": 0.95,
            "half_life_days": 730,
            "compare_naive": False,
        },
    ).json()
    q_b = client.post(
        "/api/query",
        headers=headers,
        json={
            "question": "enterprise SLA uptime",
            "as_of_date": "2026-12-19",
            "alpha": 0.50,
            "half_life_days": 90,
            "compare_naive": False,
        },
    ).json()
    assert q_a["active_chunks"][0]["combined_score"] != q_b["active_chunks"][0]["combined_score"]
    assert "$workspace_id" in q_a["sql_preview"]
    assert "pytest-ws-audit" not in q_a["sql_preview"]

    # Self-diff returns 400
    same_diff = client.post(
        "/api/diff",
        headers=headers,
        json={"doc_slug": "api-limits-warranty", "from_version": "v2", "to_version": "v2"},
    )
    assert same_diff.status_code == 400
