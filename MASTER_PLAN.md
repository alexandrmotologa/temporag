# `temporag`: Architecture, Engineering and Vercel Deployment Master Plan

> Bi-temporal versioned RAG and PostgreSQL `daterange` (GiST) + `pgvector` time-travel retrieval engine with recency decay scoring and policy diff verification.
> Target positioning: Applied AI Engineer, Data Versioning and RAG Systems Architect, Full-Stack Python + Next.js Developer.
> Ecosystem synergy: Solves time-dependent knowledge retrieval ("what was valid on date X?", suppressing expired price lists and policies) alongside related public retrieval and versioning repositories.

## 1. Executive Summary and Strategic Positioning

### 1.1 Real-World Business Problem
When an enterprise product aggregates live company documentation, pricing sheets, and legal policies over months or years, vectors accumulate historical versions side by side:
1. **Stale truth leaks:** Asking *"What is our enterprise SLA response time and refund window?"* retrieves high-similarity chunks from an archived `2024` policy alongside `2026`, causing the chatbot to quote expired pricing or superseded rules.
2. **Inability to answer point-in-time (`as-of`) audits:** Simply overwriting old documents breaks legal, HR, and finance audits that legitimately ask *"What refund or travel policy was in effect on March 15, 2025 when invoice #402 was signed?"*
3. **Missing version diff visibility:** Users cannot tell which clauses changed between `v1 (2024)`, `v2 (2025)`, and `v3 (2026)` inside a retrieved answer.

### 1.2 Ecosystem Positioning Across Related Repositories
Each public companion repository handles a separate retrieval, data, or diff workflow:

| Existing Project | Primary Responsibility | Difference vs `temporag` |
| --- | --- | --- |
| [vectorsync](https://github.com/alexandrmotologa/vectorsync) | Incremental CDC pipeline using SHA-256 content-hash delta detection to skip re-embedding unchanged rows | No bi-temporal `daterange` SQL retrieval, no `as-of` scrubber, no clause diffing |
| [ragdoctor](https://github.com/alexandrmotologa/ragdoctor) | Static knowledge-rot auditor (contradiction detection, dead-chunk coverage, A/B chunking simulator) | Audits static snapshots; does not enforce non-overlapping valid-time intervals at query or publish time |
| [chunkcraft](https://github.com/alexandrmotologa/chunkcraft) | Chunking benchmark and embedding evaluation studio | Measures chunk boundaries and embedding recall; no policy versioning or time-travel queries |
| [tenantrag](https://github.com/alexandrmotologa/tenantrag) | Multi-tenant RAG gateway with Postgres RLS, `pgvector` HNSW, and `tsvector` GIN RRF | Isolates tenants; does not filter by `valid_period @> target_date` or compute recency decay |
| [sqlrag](https://github.com/alexandrmotologa/sqlrag) | Dual-plane AST-verified read-only SQL + entity-scoped `pgvector` RAG | Routes structured SQL vs document chunks; no bi-temporal version cutover or line diffs |
| [ragfuzz](https://github.com/alexandrmotologa/ragfuzz) | Adversarial fuzzer and stress tester for RAG pipelines | Security/robustness fuzzing; no temporal policy archive |
| [agentmem](https://github.com/alexandrmotologa/agentmem) | Hierarchical agent memory engine with entity knowledge graph | Conversational agent memory; not formal immutable policy ledgers with GiST exclusion constraints |
| [chronos-engine](https://github.com/alexandrmotologa/chronos-engine) | Java 21 distributed delayed task and scheduling engine | Job/task scheduling on timing wheels; unrelated to RAG retrieval |
| [contracthub](https://github.com/alexandrmotologa/contracthub) | Schema Registry for Protobuf, Avro, OpenAPI, JSON Schema, GraphQL | API/event schema compatibility linting; not natural-language policy retrieval |
| [snapdiff](https://github.com/alexandrmotologa/snapdiff) | Visual regression testing with WebAssembly pixel diffing | Screenshot pixel diffs; not versioned text/clause diffs |
| `temporag` (this project) | Bi-temporal document RAG on PostgreSQL `daterange` (`GiST` exclusion) + `pgvector` with `as-of` queries, exponential recency decay, superseded-chunk suppression, atomic version cutover, and deterministic clause diffs | Dedicated temporal policy retrieval |

### 1.3 Why `daterange` Instead of `tstzrange` for Valid Time
Policy effective dates, SLA addendums, pricing sheets, and HR handbooks take effect on calendar dates (`2025-03-15`). Using PostgreSQL `daterange` with half-open bounds `[valid_from, valid_to)` enforces exact calendar-day containment (`valid_period @> target_date::date`) without timezone boundary drift, while storing `recorded_at timestamptz` supplies the second axis (**transaction time**) for true bi-temporal auditing ("what did the system believe was valid on date X, as recorded by timestamp Y?").

### 1.4 Portfolio and GitHub Positioning
- GitHub metadata coupling (12 topics across 4 dimensions):
  - Primary Domain: `temporal-rag`, `pgvector`, `knowledge-versioning`, `applied-ai`
  - Protocols / Formats: `postgresql-daterange`, `sql`, `json-schema`, `markdown-diff`
  - Engineering Patterns: `bitemporal-data`, `recency-decay`, `deterministic-fallback`
  - Stack / Category: `python`, `fastapi`, `nextjs`, `supabase` (15 total max; keep concise 12-14 topics)
- 90-second demo hook: Ask *"What is our standard hardware warranty and API rate cap?"* with the **As-Of Date Scrubber** set to **Current (`2026-12-19`)** (returns `v3` terms while suppressing `v1/v2` expired sheets cleanly), slide the date back to **`2025-03-15`** to inspect the exact policy active on that date via PostgreSQL `valid_period @> DATE '2025-03-15'`, then run **`Compare 2024 vs 2026`** to see an inline red/green clause diff with exact verbatim citations.

## 2. System Architecture

```
+-----------------------------------------------------------------------+
|       Next.js Bi-Temporal RAG Time-Travel Console (src/app/)          |
|   Query Input + Interactive As-Of Date Scrubber + Version Diff View   |
+-----------------------------------------------------------------------+
                                   |
                         REST JSON (/api/*)
                                   v
+-----------------------------------------------------------------------+
|         Python 3.12 FastAPI Temporal RAG Engine (temporag/)           |
|                                                                       |
|  +-----------------------------+     +-----------------------------+  |
|  | Temporal Anchor Extractor   |---->| PostgreSQL Range + Vector   |  |
|  | - Parses explicit ISO dates,|     | SQL Executor                |  |
|  |   quarters ("Q1 2025"),     |     | - valid_period @> $asOf     |  |
|  |   month names, and          |     | - Exponential decay boost   |  |
|  |   "compare X vs Y"          |     |   for active/recent chunks  |  |
|  | - Deterministic parser +    |     | - Naive vs Temporal mode    |  |
|  |   optional Gemini synthesis |     +-----------------------------+  |
|  +-----------------------------+                   |                  |
|                                                    v                  |
|  +-----------------------------------------------------------------+  |
|  |       Version Lifecycle & Deterministic Line Diff Synthesizer   |  |
|  |  - Never mixes expired + active clauses unless Compare mode on  |  |
|  |  - Generates verifiable v1 -> v3 clause diffs & citations       |  |
|  +-----------------------------------------------------------------+  |
+-------------------------------------|---------------------------------+
                                      |
                                      v
+-----------------------------------------------------------------------+
|   Supabase Postgres (temporag_* w/ daterange, GiST & pgvector HNSW)   |
|   + SQLite WAL local fallback when Supabase env vars are absent       |
+-----------------------------------------------------------------------+
```

## 3. Mathematical, Algorithmic and Security Rules

### 3.1 Bi-Temporal `daterange` Containment and Anti-Overlap Constraint
Every document family (`doc_slug`) stores immutable versioned rows (`v1`, `v2`, `v3`) with half-open PostgreSQL `daterange` `[valid_from, valid_to)` (with `NULL` upper bound representing an open-ended active policy):
- Exclusion constraint in Postgres schema SQL:
  `EXCLUDE USING gist (workspace_id WITH =, doc_slug WITH =, valid_period WITH &&)`
  guarantees two versions of the same policy inside a workspace can **never** claim conflicting active validity on the same calendar date.
- Point-in-time retrieval constrains candidate chunks deterministically at the SQL boundary:
  `WHERE valid_period @> $as_of_date::date`
- Optional **Transaction-Time (`recorded_at <= $known_at`)** filter allows strict bi-temporal audits: reconstructing what the archive knew at an earlier recording timestamp.
- When **Temporal Guard** is disabled (`compare_naive=true`), naive cosine ranking surfaces stale 2024 versions alongside or above 2026 edits, visually proving why temporal SQL filtering is necessary.

### 3.2 Time-Weighted Relevance Formula (`Recency Decay`)
For active/matching candidate chunks within valid window `[valid_from, valid_to)` whose effective age relative to `as_of_date` is `delta_t = max(0, (as_of_date - valid_from).days)`:
```
Score(c) = alpha * CosineSim(q, c) + (1 - alpha) * exp(-lambda * delta_t)
```
with default `alpha = 0.80` (configurable `0.50..0.95`) and `lambda = ln(2) / half_life_days` (default `half_life_days = 365`).
- In `vector` embeddings: uses a deterministic 384-dimensional local semantic hashing + n-gram + domain concept projection embedding (`temporag/embeddings.py`) that produces normalized `vector(384)` arrays with real cosine separation, zero external API cost, and guaranteed parity between local SQLite and Supabase `pgvector`. If `GEMINI_API_KEY` is present, optional synthesis turns retrieved verbatim chunks into a concise cited answer; when absent or rate-limited, a complete deterministic synthesizer produces grounded answers with exact clause citations.
- When **Compare** mode is triggered (either via UI toggle or natural language like *"Compare March 2025 vs today"* or *"2024 vs 2026"*), the engine queries `as_of_a` and `as_of_b` independently and computes deterministic line and word-level clause diffs via Python `difflib`.

### 3.3 Edge Cases Handled Explicitly
1. **Before `v1` effective date:** Querying `as_of = 2023-06-01` returns zero active chunks and clearly explains the earliest available effective date instead of leaking `v1`.
2. **Exact boundary day (`valid_from` vs `valid_to`):** Because ranges are half-open `[valid_from, valid_to)`, on the cutover day `effective_date` the old version (`[prev, effective_date)`) is already excluded and the new version (`[effective_date, ...)`) is active with zero gap and zero overlap.
3. **Future-dated scheduled version:** Publishing a version effective in the future (for example `2027-02-01`) closes the active version at `2027-02-01`, so querying today (`2026-12-19`) still serves `v3`, while scrubbing forward to `2027-02-15` previews `v4`.
4. **Retroactive insertion / collision:** Attempting to publish a version whose `effective_date <= current_active.valid_from` (or that overlaps an existing historical version without explicit superseding rules) is rejected with `409 Conflict` and diagnostic date details.
5. **Same-day version replacement:** Guarded cleanly by disallowing duplicate `effective_date` on the same `doc_slug` so `[d, d)` empty ranges can never be created.
6. **Leap-year and month-end parsing:** Explicit validation for dates like `2024-02-29` (valid) vs `2025-02-29` (rejected with `422`). Quarter anchors (`Q1 2025` -> `2025-02-15`, `Q4 2024` -> `2024-11-15`) and month-year anchors (`March 2025` -> `2025-03-15`) resolve deterministically.
7. **Empty or out-of-range query text:** Trimmed, capped at `600` chars; whitespace-only queries return `422`.
8. **XSS / Markdown safety:** Uploaded policy markdown is stored raw and rendered safely as React text nodes (no `dangerouslySetInnerHTML`).
9. **Anti-SSRF webhook delivery:** Optional Slack/audit webhook rejects non-HTTPS URLs, URLs with embedded credentials, private/loopback/link-local/metadata IP ranges (including DNS resolution verification), and enforces HMAC-SHA256 signing.
10. **Rate limiting and resilient fallback:** Supabase RPC `temporag_consume_rate_limit` enforces `8` AI synthesis calls per 2 minutes per salted IP hash, `35`/day per IP, and `150`/day global cap, falling back cleanly to deterministic synthesis whenever exhausted or offline.
11. **Workspace isolation:** Every visitor or test session uses an isolated workspace token (default seeded read/demo workspace `demo-archive`, or a newly cloned workspace for publishing mutations so public demos stay consistent). Wait: mutations work seamlessly in the user's own workspace (`X-Workspace-Id` / cookie stored per browser session, auto-seeded on first use) while preserving clean baseline data.

### 3.4 Security and Cost Guardrails
- Query text capped at `600` chars; uploaded policy versions capped at `4 MB` / `20,000` chars.
- Publishing requires explicit **Human Publish Sign-Off** (`confirm_cutover: true` plus reviewer name) when superseding an active policy.
- Atomic cutover transaction closes the prior open range (`valid_period = daterange(valid_from, new_effective_date, '[)')`) before inserting the new version, preventing transient exclusion conflicts.
- Zero secrets committed to Git; `SUPABASE_ANON_KEY` and `GEMINI_API_KEY` are read solely from environment variables on the server.

## 4. Core Workflows, Human Gates and UI Routes

1. **`/` (Time-Travel Query and Superseded-Version Guard):**
   - Natural-language ask box + interactive **Horizontal As-Of Date Scrubber (`2024-01` to `2027-06`)** with quick date presets + **Compare Naive vs Temporal SQL** toggle + **Alpha / Half-Life Decay** controls + **Compare Snapshot A vs B** panel.
   - Split view showing **Active Grounded Answer** (with exact `daterange`, cosine similarity, recency decay, and combined score) alongside **Superseded Chunks Safely Blocked** (showing exact `valid_from .. valid_to` dates of suppressed 2024/2025 revisions and similarity scores that would have fooled a naive vector search).
   - Export active query audit ledger as CSV or print-ready A4 view.
2. **`/timeline` (Policy Evolution Timeline and Side-by-Side Diff Viewer):**
   - Chronological timeline per policy family (`Enterprise SLA`, `SaaS Pricing Tiers`, `Remote Expense Cap`, `Data Retention Rules`, `API Rate Limits and Warranty`) showing half-open `[valid_from, valid_to)` bars.
   - Interactive `from_version -> to_version` clause diff inspector with unified and split line-by-line views, inline token highlights, and summary counts of added/removed/changed clauses.
   - Export diff report as CSV or A4 print view.
3. **`/publish` (Publish New Policy Version and Atomic Cutover Gate):**
   - Author or upload Markdown/text `v(N+1)` effective on a chosen `effective_date` for an existing policy family (or create a brand-new policy family).
   - Live server-side **Dry-Run Cutover Preview** showing which active range closes automatically, checking for GiST date-range collisions, and previewing the resulting clause diff against the version it supersedes.
   - Mandatory **Human Publish Sign-Off** confirmation checkbox + publisher name before committing the atomic cutover and optional HMAC-signed webhook notification.

## 5. UX, Visual Design Identity, Accessibility and Persistence

### 5.1 Differentiated Visual Identity (Archival Chrono-Ledger)
- **Design Genre and Palette:** *Archival Chrono-Ledger and Policy Timeline* on Warm Cream Paper (`#FBF9F5`) with Subtle Ledger Card (`#F4F0E8`), Deep Charcoal Ink (`#1C1917`), Muted Warm Slate (`#57534E`), Hairline Border (`#E2DBD0`), Timeline Amber (`#B45309` for historical/superseded), Active Sage (`#15803D` for currently effective), and Version Diff Violet (`#6D28D9`).
- **Typography Pairing:** `Source Serif 4` for policy headings and formal clause excerpts, `Inter` for controls and navigation, and `JetBrains Mono` (`tabular-nums`) for `YYYY-MM-DD` `daterange` intervals, `v1/v2/v3` tags, and decay scores.
- **Anti-Slop Floor:** No gradient text, no eyebrow kickers, no nested boxes, no emoji icons (Phosphor icons only), `white-space: nowrap; flex-shrink: 0` on all buttons/tabs/badges, themed focus rings and selection colors, accessible contrast `>= 4.5:1`.
- **Distinct Home (`/`) Architecture:** Anchored around the prominent **Horizontal As-Of Date Scrubber (`2024 .. 2027`) + Live Version Suppression Split** right beneath the query composer.

### 5.2 Hybrid Vercel Deployment and Persistence
- **Vercel Deployment:** Root Next.js (`src/app/`) frontend + Python 3.12 FastAPI serverless routes (`api/index.py` + `vercel.json` routing `/api/:path*` to `/api/index.py?__vercel_path=/api/:path*`; local dev rewrite in `next.config.ts`).
- **Supabase Persistence:** Isolated `temporag_*` tables in Supabase Postgres using `daterange` + `btree_gist` GiST exclusion constraint + `pgvector` (`vector(384)`) HNSW index + RLS.
- **Responsive and WCAG 2.1 AA:** Verified across `320px`, `375px`, `768px`, `1024px`, `1440px`, and `1920px` with `0` horizontal overflow and `accesslumens` (`0` Critical/Serious findings).

## 6. Directory Structure

```text
temporag/
├── api/
│   └── index.py                             # Vercel Python FastAPI ASGI entrypoint
├── temporag/
│   ├── __init__.py
│   ├── config.py                            # Env config, validation limits, defaults
│   ├── embeddings.py                        # Deterministic 384-dim semantic embeddings
│   ├── temporal.py                          # Temporal anchor parser, daterange logic, decay math
│   ├── differ.py                            # Deterministic clause diffing across version snapshots
│   ├── ai_client.py                         # Optional Gemini synthesis + deterministic fallback
│   ├── webhook.py                           # Anti-SSRF outbound webhook + HMAC-SHA256 signing
│   ├── storage.py                           # Supabase Postgres (daterange + pgvector) + SQLite WAL fallback
│   ├── seed.py                              # Multi-year (2024/2025/2026) realistic policy archive
│   └── server.py                            # FastAPI routes and Pydantic request/response contracts
├── src/
│   ├── app/                                 # /, /timeline, /publish + globals.css + layout.tsx
│   ├── components/                          # NavBar, DateScrubber, SupersededPanel, ClauseDiffViewer, etc.
│   └── lib/                                 # Typed API client, CSV export helpers
├── docs/
│   ├── ARCHITECTURE.md
│   ├── BITEMPORAL_SQL.md
│   ├── supabase_schema.sql
│   └── images/
├── tests/                                   # pytest suite covering temporal, diff, webhook, storage, API
├── pyproject.toml
├── requirements.txt
├── package.json
├── next.config.ts
├── vercel.json
├── .env.example
├── LICENSE
├── README.md
└── MASTER_PLAN.md
```

## 7. Implementation and Verification Roadmap

1. **Phase 1: Ecosystem Audit, Documentation and GitHub Setup**
   - Document ecosystem positioning, refine `MASTER_PLAN.md`, write `docs/`, `README.md`, `LICENSE`, `.env.example`, and create public GitHub repository with About and topics.
2. **Phase 2: Supabase `daterange + GiST + pgvector` Schema**
   - Create isolated `temporag_*` tables with `btree_gist` exclusion constraint, `pgvector` HNSW index, RLS, and RPC functions (`temporag_search_chunks`, `temporag_publish_version`, `temporag_consume_rate_limit`) in Supabase Postgres.
3. **Phase 3: Python Bi-Temporal Engine and FastAPI Routes (`temporag/`, `api/`, `tests/`)**
   - Implement embeddings, anchor extraction, decay scoring, clause diffing, anti-SSRF webhook, dual Supabase + SQLite WAL storage, Gemini/deterministic synthesizer, and FastAPI endpoints with full `pytest` suite.
4. **Phase 4: Next.js Archival Chrono-Ledger UI (`src/`)**
   - Build `/`, `/timeline`, and `/publish` with horizontal As-Of Date Scrubber, Superseded Chunks panel, side-by-side/unified clause diff inspector, atomic cutover gate, and CSV/A4 exports.
5. **Phase 5: Automated QA, Vercel Live Deployment and Accessibility Audit**
   - Verify `pytest`, `ruff`, `tsc --noEmit`, `eslint .`, `next build`, deploy to Vercel, verify live endpoints, run 6-viewport responsive check + `accesslumens` audit, and commit/push.
6. **Phase 6 (Deferred per request): Visual Media and Portfolio Sync**
   - Logo, screenshots, and demo GIF (`docs/images/temporag_demo.gif`) are intentionally deferred to the final stage.
