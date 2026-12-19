# temporag

Bi-temporal versioned RAG retrieval engine built on PostgreSQL `daterange` (GiST exclusion) and `pgvector` HNSW, with exponential recency decay scoring, point-in-time `as-of` queries, suppressed-chunk auditing, and deterministic line-by-line policy diffs.

## What Problem It Solves

When pricing sheets, SLA agreements, and compliance policies accumulate across multiple years in a single vector store:

1. Naive cosine similarity retrieves outdated 2024 clauses alongside 2026 rules and mixes expired numbers into live answers.
2. Overwriting old documents removes the history required to answer audit questions such as what policy applied on `2025-03-15`.
3. Users cannot verify which specific clauses changed between `v1`, `v2`, and `v3` inside a retrieved response.

`temporag` enforces non-overlapping half-open intervals `[valid_from, valid_to)` per policy family, constrains retrieval at the SQL boundary (`WHERE valid_period @> target_date`), tracks `recorded_at` transaction time, and exposes a visual diff ledger for every version transition.

## Ecosystem Positioning

`temporag` complements existing repositories in `B:\workgit` with 0% functional overlap:

| Project | Focus | Overlap with `temporag` |
| --- | --- | --- |
| `vectorsync` | SHA-256 content-hash CDC delta syncing | None (no `daterange` time travel or clause diffs) |
| `ragdoctor` | Static knowledge-rot and contradiction auditing | None (no active version cutover or `as-of` SQL guard) |
| `chunkcraft` | Chunk boundary and embedding benchmark suite | None (no bi-temporal policy archive) |
| `tenantrag` | Multi-tenant RLS + `pgvector` + `tsvector` RRF gateway | None (isolates tenants, not valid-time intervals) |
| `sqlrag` | AST-verified read-only SQL + entity-scoped RAG | None (no version timeline or recency decay) |
| `temporag` | Bi-temporal `daterange` + `pgvector` RAG, recency decay, cutover gate, line diffs | Dedicated temporal policy retrieval |

## Core Features

- **Point-in-time SQL retrieval (`as-of`):** Parses explicit ISO dates (`2025-03-15`), month names (`March 2025`), fiscal quarters (`Q1 2025`), and comparison prompts (`compare 2024 vs 2026`). Filters candidates with `valid_period @> target_date::date` and optional `recorded_at <= known_at`.
- **Recency decay scoring:** Combines cosine similarity and exponential age decay: `alpha * cosine_sim + (1 - alpha) * exp(-(ln(2) / half_life_days) * age_days)`.
- **Superseded chunk guard and naive comparison:** Separates active grounded evidence from suppressed out-of-range chunks and offers a side-by-side toggle proving what naive cosine search leaks.
- **Policy evolution timeline and clause diff:** Inspects half-open `[valid_from, valid_to)` intervals across five seeded policy families (`2024` through `2026`) with unified and split line-level diffs plus inline word changes.
- **Atomic version cutover publisher:** Dry-run previews closing the prior active range and checks for GiST overlap collisions before requiring explicit human sign-off to commit a new version.
- **Deterministic fallback and security controls:** Uses local 384-dim normalized semantic embeddings and deterministic verbatim synthesis when `GEMINI_API_KEY` is absent or rate-limited. Outbound policy webhooks enforce HTTPS, DNS-verified anti-SSRF IP checks, and HMAC-SHA256 signing.

## Architecture

- **Frontend:** Next.js 15 App Router, React 19, TypeScript, Tailwind CSS v4 (`src/`). Visual identity uses an archival ledger palette (`#FBF9F5` warm cream, `#1C1917` ink, `#15803D` active sage, `#B45309` amber superseded, `#6D28D9` diff violet) with `Source Serif 4`, `Inter`, and `JetBrains Mono`.
- **Backend:** Python 3.12 FastAPI (`temporag/` and `api/index.py` for Vercel serverless routing).
- **Persistence:** Isolated `temporag_*` tables in Supabase PostgreSQL (`daterange`, `btree_gist` exclusion constraint, `pgvector` HNSW index, RLS, zero `SECURITY DEFINER` functions) with automatic SQLite WAL fallback for local development and tests.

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

## API Endpoints

- `GET /api/health` - Runtime status, storage backend (`supabase` or `sqlite`), and embedding dimensionality.
- `GET /api/timeline` - All policy families and version intervals for the active workspace.
- `POST /api/query` - Bi-temporal `as-of` retrieval, superseded chunks, optional naive comparison, and optional snapshot A vs B diff.
- `POST /api/diff` - Deterministic line and token diff between any two versions of a policy family.
- `POST /api/publish/preview` - Non-mutating cutover preview, overlap validation, and clause diff check.
- `POST /api/publish` - Atomic version cutover requiring human sign-off (`confirm_cutover: true` and `author_name`).
- `GET /api/audit` - Recent query and publish audit events for the workspace.

## License

MIT. See [LICENSE](LICENSE).
