# Bi-Temporal SQL Design

`temporag` stores policy versions using two orthogonal time axes:

1. **Valid time (`valid_period daterange`)**: the calendar-date interval `[valid_from, valid_to)` during which the policy terms apply to customers and employees.
2. **Transaction time (`recorded_at timestamptz`)**: the moment the version row was committed to the archive.

## Why Half-Open `daterange`?

Half-open intervals `[start, end)` satisfy three useful properties:
- **Zero gap on cutover:** if `v1` is `[2024-01-01, 2025-01-01)` and `v2` is `[2025-01-01, 2026-01-01)`, every single calendar date belongs to exactly one revision.
- **Exact boundary semantics:** querying `DATE '2025-01-01'` matches `v2` only (`valid_period @> DATE '2025-01-01'`).
- **Open-ended active versions:** setting the upper bound to `NULL` produces `[2026-01-01, )`, which remains valid for all future dates until superseded by a newly published version.

## Exclusion Constraint (GiST)

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;

ALTER TABLE public.temporag_versions
  ADD CONSTRAINT temporag_no_overlapping_versions
  EXCLUDE USING gist (
    workspace_id WITH =,
    doc_slug WITH =,
    valid_period WITH &&
  );
```

This database-level invariant guarantees that even under concurrent publish requests, two versions of the same document family inside a workspace can never overlap on the same calendar date.

## Point-in-Time Retrieval + HNSW Vector Search

```sql
SELECT
  v.doc_slug,
  v.version_number,
  v.valid_from,
  v.valid_to,
  c.section_heading,
  c.content,
  (1 - (c.embedding <=> query_vec))::double precision AS cosine_sim,
  (
    alpha * (1 - (c.embedding <=> query_vec))
    + (1 - alpha) * exp(-(ln(2.0) / half_life_days) * GREATEST(0, target_date - v.valid_from))
  )::double precision AS combined_score
FROM public.temporag_chunks c
JOIN public.temporag_versions v ON v.id = c.version_id
WHERE c.workspace_id = target_workspace
  AND v.valid_period @> target_date
  AND (target_known_at IS NULL OR v.recorded_at <= target_known_at)
ORDER BY combined_score DESC
LIMIT match_count;
```

## Atomic Cutover Transaction

When publishing a new version `v(N+1)` effective on `effective_date`:
1. Lock the latest version row for `(workspace_id, doc_slug)` with `FOR UPDATE`.
2. Verify `effective_date` is strictly greater than the current active version's `valid_from` (prevents empty ranges `[d, d)` and accidental overwrite of historical records).
3. Update the prior open-ended version's `valid_to = effective_date` and `valid_period = daterange(valid_from, effective_date, '[)')`.
4. Insert the new version row with `valid_period = daterange(effective_date, prev_upper, '[)')` (keeping `NULL` upper bound when appending at the timeline head).
5. Insert embedded chunks and append an audit event to `temporag_audit_log`.

Because all steps execute inside a single PostgreSQL RPC transaction, a constraint failure rolls back both the close and the insert together.
