# Architecture Overview

`temporag` splits responsibilities cleanly between a Next.js App Router frontend, a Python 3.12 FastAPI bi-temporal engine, and an isolated PostgreSQL (`daterange` + `GiST` + `pgvector`) persistence layer with an automatic SQLite WAL local fallback.

## Components

1. **Temporal Anchor Extractor (`temporag/temporal.py`)**
   - Extracts explicit ISO dates (`2025-03-15`), month-year references (`March 2025`), fiscal quarters (`Q1 2025`), relative keywords (`current`, `today`, `latest`), and comparison expressions (`compare 2024 vs 2026`, `March 2025 vs today`).
   - Falls back deterministically to the user-selected scrubber date (or today's date) when no explicit anchor appears in the question.

2. **Deterministic Semantic Embeddings (`temporag/embeddings.py`)**
   - Produces L2-normalized 384-dimensional vectors from tokenized unigrams, bigrams, character trigrams, and curated domain term groups (SLA, warranty, rate limits, pricing, expenses, retention, refunds).
   - Runs locally with zero external API latency and keeps vector dimensionality (`vector(384)`) identical across SQLite and Supabase `pgvector`.

3. **Bi-Temporal Storage Adapter (`temporag/storage.py`)**
   - **Supabase Postgres mode:** calls PostgREST tables and RPC functions (`temporag_search_chunks`, `temporag_publish_version`, `temporag_consume_rate_limit`) over `httpx` with strict timeouts.
   - **SQLite WAL fallback mode:** stores workspaces, policy documents, version records, chunks, embeddings (BLOB float32 or JSON array), audit log entries, and rate limits in a local WAL database so offline development and `pytest` execute identically without mocking SQL semantics.

4. **Recency Decay Scorer (`temporag/temporal.py`)**
   - Combines vector similarity and exponential recency weighting:
     `score = alpha * cosine_sim + (1 - alpha) * exp(-(ln(2) / half_life_days) * age_days)`
   - Surfaces both the raw cosine similarity and the decay component so auditors can inspect why a specific revision ranked first.

5. **Clause Diff Engine (`temporag/differ.py`)**
   - Segments Markdown policy bodies into logical sections and lines, aligns matching lines with `difflib.SequenceMatcher`, and emits structured `equal`, `insert`, `delete`, and `replace` operations plus inline token-level diff segments and counts.

6. **Grounded Synthesizer (`temporag/ai_client.py`)**
   - Uses Gemini when `GEMINI_API_KEY` is configured and rate limits permit.
   - Validates every synthesized JSON response strictly with Pydantic and falls back deterministically to verbatim cited answers whenever the key is missing, rate-limited, or returns invalid output.

7. **Webhook Guard (`temporag/webhook.py`)**
   - Allows optional outbound HTTPS notifications on atomic policy cutovers.
   - Enforces anti-SSRF rules: HTTPS only, no embedded credentials, DNS resolution check blocking loopback, RFC1918 private, link-local, multicast, reserved, and cloud metadata ranges, and HMAC-SHA256 `X-Temporag-Signature` headers.

## Request Flow

1. Client submits `POST /api/query` with `question`, optional `as_of_date`, `compare_naive`, `alpha`, `half_life_days`, and optional `known_at` transaction timestamp.
2. FastAPI validates payload constraints with Pydantic (`max 600 chars`, valid calendar date).
3. Engine extracts any temporal anchor or compare pair from `question`.
4. Storage executes `valid_period @> as_of_date` (plus `recorded_at <= known_at` if provided) to retrieve active chunks, and separately fetches out-of-range chunks matching the semantic query to populate the **Superseded Chunks Blocked** panel.
5. When `compare_naive` is enabled, a parallel unfiltered cosine query runs so the UI can highlight stale revisions that naive RAG would have leaked.
6. Synthesizer produces a grounded answer (Gemini or deterministic) strictly from active chunks, never mixing superseded revisions into the active answer.
