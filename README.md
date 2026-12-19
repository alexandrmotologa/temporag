<p align="center">
  <img src="docs/images/logo.png" width="128" height="128" alt="temporag Chronos Tortoise Logo" />
</p>

<h1 align="center">temporag</h1>

<p align="center">
  <strong>Bi-temporal versioned RAG engine on PostgreSQL <code>daterange</code> (GiST) and <code>pgvector</code> HNSW</strong>
</p>

<p align="center">
  <a href="https://temporag.vercel.app">Live Demo</a> &bull;
  <a href="docs/ARCHITECTURE.md">Architecture</a> &bull;
  <a href="docs/BITEMPORAL_SQL.md">Bi-Temporal SQL</a> &bull;
  <a href="docs/supabase_schema.sql">Supabase Schema</a>
</p>

<p align="center">
  <img src="docs/images/temporag_demo.gif" alt="temporag interactive time-travel query, timeline diff, and atomic cutover preview" width="900" />
</p>

## What Problem It Solves

When pricing sheets, SLA agreements, and compliance policies accumulate across multiple years inside a single vector store:

1. Naive cosine similarity retrieves outdated 2024 clauses alongside 2026 rules and mixes expired numbers into live answers.
2. Overwriting old documents removes the history required to answer audit questions such as what policy applied on `2025-03-15`.
3. Users cannot verify which specific clauses changed between `v1`, `v2`, and `v3` inside a retrieved response.

`temporag` enforces non-overlapping half-open intervals `[valid_from, valid_to)` per policy family, constrains retrieval at the SQL boundary (`WHERE valid_period @> target_date`), tracks `recorded_at` transaction time, and exposes a visual diff ledger for every version transition.

## Interface Walkthrough

| Time-Travel Query (2026 Active vs Blocked) | Historical Audit (2025-03-15 + Parameterized SQL) |
| --- | --- |
| ![temporag 2026 active query and suppressed chunks](docs/images/temporag_query_2026.png) | ![temporag 2025-03-15 time-travel audit and SQL preview](docs/images/temporag_timetravel_2025.png) |

| Policy Evolution Timeline | Atomic Cutover Gate and Clause Diff |
| --- | --- |
| ![temporag policy evolution timeline bars](docs/images/temporag_timeline_diff.png) | ![temporag atomic publish preview and inline diff](docs/images/temporag_publish_gate.png) |

## Ecosystem Positioning

`temporag` covers bi-temporal policy retrieval alongside these companion repositories:

| Project | Focus | Overlap with `temporag` |
| --- | --- | --- |
| [vectorsync](https://github.com/alexandrmotologa/vectorsync) | SHA-256 content-hash CDC delta syncing | None (no `daterange` time travel or clause diffs) |
| [ragdoctor](https://github.com/alexandrmotologa/ragdoctor) | Static knowledge-rot and contradiction auditing | None (no active version cutover or `as-of` SQL guard) |
| [chunkcraft](https://github.com/alexandrmotologa/chunkcraft) | Chunk boundary and embedding benchmark suite | None (no bi-temporal policy archive) |
| [tenantrag](https://github.com/alexandrmotologa/tenantrag) | Multi-tenant RLS + `pgvector` + `tsvector` RRF gateway | None (isolates tenants, not valid-time intervals) |
| [sqlrag](https://github.com/alexandrmotologa/sqlrag) | AST-verified read-only SQL + entity-scoped RAG | None (no version timeline or recency decay) |
| `temporag` | Bi-temporal `daterange` + `pgvector` RAG, recency decay, cutover gate, line diffs | Dedicated temporal policy retrieval |

## Core Features

- **Point-in-time SQL retrieval (`as-of`):** Parses explicit ISO dates (`2025-03-15`), month names (`March 2025`), fiscal quarters (`Q1 2025`), and comparison prompts (`compare 2024 vs 2026`). Strips temporal words before embedding so cosine similarity scores policy content rather than year labels.
- **Bi-temporal transaction time (`recorded_at`):** Reconstructs both what was valid on a calendar date and what the archive had recorded up to `known_at`, matching behavior across Supabase PostgreSQL and local SQLite WAL.
- **HNSW-friendly recency decay scoring:** Pre-filters candidates inside a `WITH hnsw_candidates` CTE ordered by cosine distance, then applies `alpha * cosine_sim + (1 - alpha) * exp(-(ln(2) / half_life_days) * age_days)` strictly on active valid-time chunks.
- **Suppressed chunk guard and naive comparison:** Ranks out-of-range chunks strictly by `cosine_sim DESC` (no future-date decay bias) and compares side by side against unfiltered naive vector search.
- **Scrubber conflict clarity:** Flags when a date anchor in the question overrides the horizontal scrubber, with one-click actions to sync the scrubber or pin the scrubber date (`ignore_text_anchor`).
- **Policy evolution timeline and clause diff:** Inspects half-open `[valid_from, valid_to)` intervals across five seeded policy families (`2024` through `2026`) with unified and split line diffs, inline word changes, and self-diff protection (`400`).
- **Atomic version cutover publisher:** Dry-run previews closing the prior active range and checks for GiST overlap collisions before requiring explicit human sign-off (`confirm_cutover` and reviewer name).
- **Deterministic fallback and security controls:** Uses local 384-dim normalized semantic embeddings and deterministic verbatim synthesis when `GEMINI_API_KEY` is absent or rate-limited. Outbound policy webhooks enforce HTTPS, DNS-verified anti-SSRF IP checks, and HMAC-SHA256 signing. Strict workspace-scoped RLS policies keep `temporag_*` isolated with zero `SECURITY DEFINER` functions.

## Architecture

- **Frontend:** Next.js 15 App Router, React 19, TypeScript, Tailwind CSS v4 (`src/`). Visual identity uses an archival ledger palette (`#FBF9F5` warm cream, `#1C1917` ink, `#15803D` active sage, `#B45309` amber superseded, `#6D28D9` diff violet) with `Source Serif 4`, `Inter`, and `JetBrains Mono`.
- **Backend:** Python 3.12 FastAPI (`temporag/` and `api/index.py` for Vercel serverless routing).
- **Persistence:** Isolated `temporag_*` tables in Supabase PostgreSQL (`daterange`, `btree_gist` exclusion constraint, `pgvector` HNSW index, strict workspace RLS) with automatic SQLite WAL fallback for local development and tests.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/BITEMPORAL_SQL.md](docs/BITEMPORAL_SQL.md), and [docs/supabase_schema.sql](docs/supabase_schema.sql) for implementation details.

## Local Development

### Python API

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pytest ruff
uvicorn temporag.server:app --reload --port 8000
```

### Next.js UI

```bash
npm install
npm run dev
```

Copy `.env.example` to `.env` if you want to connect Supabase PostgREST, optional Gemini synthesis, or an outbound webhook. Without Supabase env vars, the backend persists data cleanly in `.temporag/temporag.db` using SQLite WAL.

## Testing and Verification

```bash
pytest
ruff check temporag api tests
npm run typecheck
npm run lint
npm run build
```

Verified on live production (`https://temporag.vercel.app`):
- `pytest`: 11/11 passing (including `known_at` filtering, temporal token stripping, `superseded` cosine ordering, `alpha`/`half_life_days` decay delta, anti-SSRF webhook validation, and atomic cutover conflicts).
- `ruff`, `eslint`, `tsc --noEmit`, `next build`: 0 errors.
- Responsive check (`320px`, `375px`, `768px`, `1024px`, `1440px`, `1920px`): 0px horizontal overflow and 0 wrapped controls across `/`, `/timeline`, and `/publish`.
- `accesslumens` WCAG 2.1 AA: 100/100 on `/`, `/timeline`, and `/publish`.

## API Endpoints

- `GET /api/health` - Runtime status, storage backend (`supabase` or `sqlite`), today's date, and embedding dimensionality.
- `GET /api/timeline` - All policy families and version intervals for the active workspace.
- `POST /api/query` - Bi-temporal `as-of` retrieval, suppressed chunks, optional naive comparison, and optional snapshot A vs B diff.
- `POST /api/diff` - Deterministic line and token diff between any two distinct versions of a policy family.
- `POST /api/publish/preview` - Non-mutating cutover preview, overlap validation, and clause diff check.
- `POST /api/publish` - Atomic version cutover requiring human sign-off (`confirm_cutover: true` and `author_name`).
- `GET /api/audit` - Recent query and publish audit events for the workspace.

## License

MIT. See [LICENSE](LICENSE).
