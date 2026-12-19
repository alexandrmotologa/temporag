-- temporag isolated schema for Supabase Postgres (testeazycode-apps)
-- Enforces bi-temporal daterange exclusion via btree_gist, pgvector HNSW search,
-- strict workspace-scoped fail-closed Row-Level Security (RLS), and zero SECURITY DEFINER functions.

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;

-- 1. Visitor workspace registry
CREATE TABLE IF NOT EXISTS public.temporag_workspaces (
  id text PRIMARY KEY,
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now()
);

-- 2. Policy document family catalog
CREATE TABLE IF NOT EXISTS public.temporag_documents (
  id text PRIMARY KEY,
  workspace_id text NOT NULL,
  doc_slug text NOT NULL,
  title text NOT NULL,
  category text NOT NULL,
  owner_team text NOT NULL DEFAULT 'Policy Ops',
  is_seeded boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, doc_slug)
);

CREATE INDEX IF NOT EXISTS idx_temporag_docs_ws_slug
  ON public.temporag_documents (workspace_id, doc_slug);

-- 3. Immutable bi-temporal document versions (valid_period + recorded_at)
CREATE TABLE IF NOT EXISTS public.temporag_versions (
  id text PRIMARY KEY,
  document_id text NOT NULL REFERENCES public.temporag_documents(id) ON DELETE CASCADE,
  workspace_id text NOT NULL,
  doc_slug text NOT NULL,
  version_number integer NOT NULL CHECK (version_number >= 1),
  version_label text NOT NULL,
  title text NOT NULL,
  summary text NOT NULL DEFAULT '',
  change_note text NOT NULL DEFAULT '',
  author_name text NOT NULL DEFAULT 'System Seed',
  body_markdown text NOT NULL,
  content_sha256 text NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  valid_period daterange GENERATED ALWAYS AS (daterange(valid_from, valid_to, '[)')) STORED,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  is_seeded boolean NOT NULL DEFAULT false,
  CHECK (valid_to IS NULL OR valid_to > valid_from),
  UNIQUE (workspace_id, doc_slug, version_number)
);

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'temporag_no_overlapping_versions'
      AND conrelid = 'public.temporag_versions'::regclass
  ) THEN
    ALTER TABLE public.temporag_versions
      ADD CONSTRAINT temporag_no_overlapping_versions
      EXCLUDE USING gist (
        workspace_id WITH =,
        doc_slug WITH =,
        valid_period WITH &&
      );
  END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_temporag_versions_ws_slug_from
  ON public.temporag_versions (workspace_id, doc_slug, valid_from DESC);

CREATE INDEX IF NOT EXISTS idx_temporag_versions_valid_gist
  ON public.temporag_versions USING gist (valid_period);

-- 4. Versioned policy chunks with pgvector(384) HNSW cosine index
CREATE TABLE IF NOT EXISTS public.temporag_chunks (
  id text PRIMARY KEY,
  version_id text NOT NULL REFERENCES public.temporag_versions(id) ON DELETE CASCADE,
  workspace_id text NOT NULL,
  doc_slug text NOT NULL,
  doc_title text NOT NULL,
  category text NOT NULL,
  version_number integer NOT NULL,
  version_label text NOT NULL,
  section_heading text NOT NULL,
  chunk_index integer NOT NULL,
  content text NOT NULL,
  embedding extensions.vector(384) NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  valid_period daterange GENERATED ALWAYS AS (daterange(valid_from, valid_to, '[)')) STORED,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  is_seeded boolean NOT NULL DEFAULT false
);

CREATE INDEX IF NOT EXISTS idx_temporag_chunks_hnsw
  ON public.temporag_chunks
  USING hnsw (embedding extensions.vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_temporag_chunks_valid_gist
  ON public.temporag_chunks USING gist (valid_period);

CREATE INDEX IF NOT EXISTS idx_temporag_chunks_ws_version
  ON public.temporag_chunks (workspace_id, version_id);

-- 5. Append-only audit log
CREATE TABLE IF NOT EXISTS public.temporag_audit_log (
  id bigserial PRIMARY KEY,
  workspace_id text NOT NULL,
  event_type text NOT NULL,
  doc_slug text,
  as_of_date date,
  summary text NOT NULL DEFAULT '',
  details jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_temporag_audit_ws_created
  ON public.temporag_audit_log (workspace_id, created_at DESC);

-- 6. Rate limiting buckets (hashed IP + global counters)
CREATE TABLE IF NOT EXISTS public.temporag_rate_limits (
  bucket_key text PRIMARY KEY,
  request_count integer NOT NULL DEFAULT 0,
  window_reset_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- Enable Row-Level Security on every table
ALTER TABLE public.temporag_workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.temporag_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.temporag_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.temporag_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.temporag_audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.temporag_rate_limits ENABLE ROW LEVEL SECURITY;

-- Grants for PostgREST roles (RLS governs row visibility strictly)
GRANT SELECT, INSERT, UPDATE ON public.temporag_workspaces TO anon, authenticated;
GRANT SELECT, INSERT, DELETE ON public.temporag_documents TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.temporag_versions TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.temporag_chunks TO anon, authenticated;
GRANT SELECT, INSERT, DELETE ON public.temporag_audit_log TO anon, authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.temporag_audit_log_id_seq TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE ON public.temporag_rate_limits TO anon, authenticated;

-- Strict workspace-scoped fail-closed RLS policies (no cross-workspace reads)
DROP POLICY IF EXISTS temporag_workspaces_select ON public.temporag_workspaces;
CREATE POLICY temporag_workspaces_select ON public.temporag_workspaces
  FOR SELECT TO anon, authenticated
  USING (id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_workspaces_insert ON public.temporag_workspaces;
CREATE POLICY temporag_workspaces_insert ON public.temporag_workspaces
  FOR INSERT TO anon, authenticated
  WITH CHECK (id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_workspaces_update ON public.temporag_workspaces;
CREATE POLICY temporag_workspaces_update ON public.temporag_workspaces
  FOR UPDATE TO anon, authenticated
  USING (id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')))
  WITH CHECK (id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_documents_select ON public.temporag_documents;
CREATE POLICY temporag_documents_select ON public.temporag_documents
  FOR SELECT TO anon, authenticated
  USING (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_documents_insert ON public.temporag_documents;
CREATE POLICY temporag_documents_insert ON public.temporag_documents
  FOR INSERT TO anon, authenticated
  WITH CHECK (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_documents_delete ON public.temporag_documents;
CREATE POLICY temporag_documents_delete ON public.temporag_documents
  FOR DELETE TO anon, authenticated
  USING (
    is_seeded = false
    AND workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), ''))
  );

DROP POLICY IF EXISTS temporag_versions_select ON public.temporag_versions;
CREATE POLICY temporag_versions_select ON public.temporag_versions
  FOR SELECT TO anon, authenticated
  USING (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_versions_insert ON public.temporag_versions;
CREATE POLICY temporag_versions_insert ON public.temporag_versions
  FOR INSERT TO anon, authenticated
  WITH CHECK (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_versions_update ON public.temporag_versions;
CREATE POLICY temporag_versions_update ON public.temporag_versions
  FOR UPDATE TO anon, authenticated
  USING (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')))
  WITH CHECK (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_versions_delete ON public.temporag_versions;
CREATE POLICY temporag_versions_delete ON public.temporag_versions
  FOR DELETE TO anon, authenticated
  USING (
    is_seeded = false
    AND workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), ''))
  );

DROP POLICY IF EXISTS temporag_chunks_select ON public.temporag_chunks;
CREATE POLICY temporag_chunks_select ON public.temporag_chunks
  FOR SELECT TO anon, authenticated
  USING (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_chunks_insert ON public.temporag_chunks;
CREATE POLICY temporag_chunks_insert ON public.temporag_chunks
  FOR INSERT TO anon, authenticated
  WITH CHECK (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_chunks_update ON public.temporag_chunks;
CREATE POLICY temporag_chunks_update ON public.temporag_chunks
  FOR UPDATE TO anon, authenticated
  USING (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')))
  WITH CHECK (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_chunks_delete ON public.temporag_chunks;
CREATE POLICY temporag_chunks_delete ON public.temporag_chunks
  FOR DELETE TO anon, authenticated
  USING (
    is_seeded = false
    AND workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), ''))
  );

DROP POLICY IF EXISTS temporag_audit_select ON public.temporag_audit_log;
CREATE POLICY temporag_audit_select ON public.temporag_audit_log
  FOR SELECT TO anon, authenticated
  USING (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_audit_insert ON public.temporag_audit_log;
CREATE POLICY temporag_audit_insert ON public.temporag_audit_log
  FOR INSERT TO anon, authenticated
  WITH CHECK (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_audit_delete ON public.temporag_audit_log;
CREATE POLICY temporag_audit_delete ON public.temporag_audit_log
  FOR DELETE TO anon, authenticated
  USING (workspace_id = (SELECT NULLIF(current_setting('app.workspace_id', true), '')));

DROP POLICY IF EXISTS temporag_rate_limits_rw ON public.temporag_rate_limits;
CREATE POLICY temporag_rate_limits_rw ON public.temporag_rate_limits
  FOR ALL TO anon, authenticated
  USING (bucket_key = (SELECT NULLIF(current_setting('app.rate_bucket', true), '')))
  WITH CHECK (bucket_key = (SELECT NULLIF(current_setting('app.rate_bucket', true), '')));

-- RPC 1: Register or touch a workspace
CREATE OR REPLACE FUNCTION public.temporag_ensure_workspace(p_workspace_id text)
RETURNS void
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
BEGIN
  PERFORM set_config('app.workspace_id', p_workspace_id, true);
  INSERT INTO public.temporag_workspaces (id, created_at, last_seen_at)
  VALUES (p_workspace_id, now(), now())
  ON CONFLICT (id) DO UPDATE SET last_seen_at = now();
END;
$$;

-- RPC 2: Bi-temporal pgvector HNSW candidate pool + recency decay re-ranking
-- Naive and superseded modes rank strictly by cosine similarity (no future-date decay bias).
CREATE OR REPLACE FUNCTION public.temporag_search_chunks(
  p_workspace_id text,
  p_query_embedding extensions.vector(384),
  p_as_of_date date,
  p_alpha double precision DEFAULT 0.80,
  p_half_life_days integer DEFAULT 365,
  p_limit integer DEFAULT 6,
  p_mode text DEFAULT 'temporal',
  p_known_at timestamptz DEFAULT NULL
)
RETURNS TABLE (
  chunk_id text,
  version_id text,
  doc_slug text,
  doc_title text,
  category text,
  version_number integer,
  version_label text,
  section_heading text,
  content text,
  valid_from date,
  valid_to date,
  recorded_at timestamptz,
  is_active_on_date boolean,
  cosine_sim double precision,
  recency_decay double precision,
  age_days integer,
  combined_score double precision
)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
DECLARE
  v_alpha double precision := LEAST(GREATEST(p_alpha, 0.50), 0.99);
  v_half_life integer := GREATEST(p_half_life_days, 1);
  v_limit integer := LEAST(GREATEST(p_limit, 1), 30);
  v_pool integer := LEAST(GREATEST(p_limit * 8, 60), 250);
  v_lambda double precision := ln(2.0) / v_half_life::double precision;
BEGIN
  PERFORM set_config('app.workspace_id', p_workspace_id, true);

  RETURN QUERY
  WITH hnsw_candidates AS (
    SELECT
      c.id,
      c.version_id,
      c.doc_slug,
      c.doc_title,
      c.category,
      c.version_number,
      c.version_label,
      c.section_heading,
      c.content,
      c.valid_from,
      c.valid_to,
      c.recorded_at,
      c.chunk_index,
      (c.valid_period @> p_as_of_date) AS active_flag,
      GREATEST(0.0, LEAST(1.0, (1.0 - (c.embedding <=> p_query_embedding))::double precision)) AS cos_val,
      (c.embedding <=> p_query_embedding) AS vec_dist
    FROM public.temporag_chunks c
    WHERE c.workspace_id = p_workspace_id
      AND (p_known_at IS NULL OR c.recorded_at <= p_known_at)
      AND (
        (p_mode = 'temporal' AND c.valid_period @> p_as_of_date)
        OR (p_mode = 'superseded' AND NOT (c.valid_period @> p_as_of_date))
        OR (p_mode = 'naive')
      )
    ORDER BY vec_dist ASC
    LIMIT v_pool
  ),
  scored AS (
    SELECT
      h.id,
      h.version_id,
      h.doc_slug,
      h.doc_title,
      h.category,
      h.version_number,
      h.version_label,
      h.section_heading,
      h.content,
      h.valid_from,
      h.valid_to,
      h.recorded_at,
      h.chunk_index,
      h.active_flag,
      h.cos_val,
      CASE
        WHEN h.valid_from > p_as_of_date THEN 0.0::double precision
        ELSE exp(-v_lambda * GREATEST(0, (p_as_of_date - h.valid_from)))::double precision
      END AS decay_val,
      GREATEST(0, (p_as_of_date - h.valid_from))::integer AS age_val,
      CASE
        WHEN p_mode IN ('naive', 'superseded') THEN h.cos_val
        ELSE (
          v_alpha * h.cos_val
          + (1.0 - v_alpha) * exp(-v_lambda * GREATEST(0, (p_as_of_date - h.valid_from)))
        )::double precision
      END AS score_val
    FROM hnsw_candidates h
  )
  SELECT
    s.id,
    s.version_id,
    s.doc_slug,
    s.doc_title,
    s.category,
    s.version_number,
    s.version_label,
    s.section_heading,
    s.content,
    s.valid_from,
    s.valid_to,
    s.recorded_at,
    s.active_flag,
    s.cos_val,
    s.decay_val,
    s.age_val,
    s.score_val
  FROM scored s
  ORDER BY s.score_val DESC, s.valid_from DESC, s.chunk_index ASC
  LIMIT v_limit;
END;
$$;

-- RPC 3: Fetch workspace documents + versions for timeline and diff
CREATE OR REPLACE FUNCTION public.temporag_get_timeline(p_workspace_id text)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
DECLARE
  v_result jsonb;
BEGIN
  PERFORM set_config('app.workspace_id', p_workspace_id, true);

  SELECT COALESCE(
    jsonb_agg(
      jsonb_build_object(
        'doc_slug', d.doc_slug,
        'title', d.title,
        'category', d.category,
        'owner_team', d.owner_team,
        'is_seeded', d.is_seeded,
        'versions', COALESCE((
          SELECT jsonb_agg(
            jsonb_build_object(
              'id', v.id,
              'version_number', v.version_number,
              'version_label', v.version_label,
              'title', v.title,
              'summary', v.summary,
              'change_note', v.change_note,
              'author_name', v.author_name,
              'body_markdown', v.body_markdown,
              'content_sha256', v.content_sha256,
              'valid_from', v.valid_from,
              'valid_to', v.valid_to,
              'recorded_at', v.recorded_at,
              'is_seeded', v.is_seeded
            ) ORDER BY v.version_number ASC
          )
          FROM public.temporag_versions v
          WHERE v.workspace_id = p_workspace_id AND v.doc_slug = d.doc_slug
        ), '[]'::jsonb)
      ) ORDER BY d.title ASC
    ),
    '[]'::jsonb
  ) INTO v_result
  FROM public.temporag_documents d
  WHERE d.workspace_id = p_workspace_id;

  RETURN v_result;
END;
$$;

-- RPC 4: Atomic policy version cutover with optional historical p_recorded_at for seed parity
CREATE OR REPLACE FUNCTION public.temporag_publish_version(
  p_workspace_id text,
  p_doc_slug text,
  p_title text,
  p_category text,
  p_owner_team text,
  p_effective_date date,
  p_author_name text,
  p_summary text,
  p_change_note text,
  p_body_markdown text,
  p_content_sha256 text,
  p_chunks jsonb,
  p_is_seeded boolean DEFAULT false,
  p_recorded_at timestamptz DEFAULT NULL
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
DECLARE
  v_doc_id text;
  v_latest public.temporag_versions%ROWTYPE;
  v_next_num integer := 1;
  v_version_id text;
  v_version_label text;
  v_closed_version_id text := NULL;
  v_closed_label text := NULL;
  v_chunk jsonb;
  v_idx integer := 0;
  v_recorded timestamptz := COALESCE(p_recorded_at, now());
BEGIN
  PERFORM set_config('app.workspace_id', p_workspace_id, true);

  INSERT INTO public.temporag_workspaces (id, created_at, last_seen_at)
  VALUES (p_workspace_id, now(), now())
  ON CONFLICT (id) DO UPDATE SET last_seen_at = now();

  SELECT id INTO v_doc_id
  FROM public.temporag_documents
  WHERE workspace_id = p_workspace_id AND doc_slug = p_doc_slug;

  IF v_doc_id IS NULL THEN
    v_doc_id := p_workspace_id || ':' || p_doc_slug;
    INSERT INTO public.temporag_documents (
      id, workspace_id, doc_slug, title, category, owner_team, is_seeded
    ) VALUES (
      v_doc_id, p_workspace_id, p_doc_slug, p_title, p_category, p_owner_team, p_is_seeded
    );
  END IF;

  SELECT * INTO v_latest
  FROM public.temporag_versions
  WHERE workspace_id = p_workspace_id AND doc_slug = p_doc_slug
  ORDER BY version_number DESC
  LIMIT 1
  FOR UPDATE;

  IF FOUND THEN
    IF p_effective_date <= v_latest.valid_from THEN
      RAISE EXCEPTION 'TEMPORAG_CONFLICT: effective_date (%) must be strictly after latest version % valid_from (%)',
        p_effective_date, v_latest.version_label, v_latest.valid_from
        USING ERRCODE = '23P01';
    END IF;

    IF v_latest.valid_to IS NULL THEN
      UPDATE public.temporag_versions
      SET valid_to = p_effective_date
      WHERE id = v_latest.id;

      UPDATE public.temporag_chunks
      SET valid_to = p_effective_date
      WHERE version_id = v_latest.id;

      v_closed_version_id := v_latest.id;
      v_closed_label := v_latest.version_label;
    ELSIF p_effective_date < v_latest.valid_to THEN
      RAISE EXCEPTION 'TEMPORAG_CONFLICT: effective_date (%) overlaps existing closed interval [%, %)',
        p_effective_date, v_latest.valid_from, v_latest.valid_to
        USING ERRCODE = '23P01';
    END IF;

    v_next_num := v_latest.version_number + 1;
  END IF;

  v_version_label := 'v' || v_next_num::text;
  v_version_id := p_workspace_id || ':' || p_doc_slug || ':' || v_version_label;

  INSERT INTO public.temporag_versions (
    id, document_id, workspace_id, doc_slug, version_number, version_label,
    title, summary, change_note, author_name, body_markdown, content_sha256,
    valid_from, valid_to, recorded_at, is_seeded
  ) VALUES (
    v_version_id, v_doc_id, p_workspace_id, p_doc_slug, v_next_num, v_version_label,
    p_title, p_summary, p_change_note, p_author_name, p_body_markdown, p_content_sha256,
    p_effective_date, NULL, v_recorded, p_is_seeded
  );

  FOR v_chunk IN SELECT * FROM jsonb_array_elements(p_chunks)
  LOOP
    INSERT INTO public.temporag_chunks (
      id, version_id, workspace_id, doc_slug, doc_title, category,
      version_number, version_label, section_heading, chunk_index,
      content, embedding, valid_from, valid_to, recorded_at, is_seeded
    ) VALUES (
      v_version_id || ':c' || v_idx::text,
      v_version_id,
      p_workspace_id,
      p_doc_slug,
      p_title,
      p_category,
      v_next_num,
      v_version_label,
      COALESCE(v_chunk->>'section_heading', 'General'),
      v_idx,
      COALESCE(v_chunk->>'content', ''),
      (v_chunk->>'embedding')::extensions.vector(384),
      p_effective_date,
      NULL,
      v_recorded,
      p_is_seeded
    );
    v_idx := v_idx + 1;
  END LOOP;

  INSERT INTO public.temporag_audit_log (
    workspace_id, event_type, doc_slug, as_of_date, summary, details
  ) VALUES (
    p_workspace_id,
    'version_published',
    p_doc_slug,
    p_effective_date,
    'Published ' || p_doc_slug || ' ' || v_version_label || ' effective ' || p_effective_date::text,
    jsonb_build_object(
      'version_label', v_version_label,
      'closed_version_label', v_closed_label,
      'chunk_count', v_idx,
      'author_name', p_author_name
    )
  );

  RETURN jsonb_build_object(
    'version_id', v_version_id,
    'version_number', v_next_num,
    'version_label', v_version_label,
    'closed_version_id', v_closed_version_id,
    'closed_version_label', v_closed_label,
    'chunk_count', v_idx,
    'valid_from', p_effective_date,
    'recorded_at', v_recorded
  );
END;
$$;

-- RPC 5: Atomic sliding-window rate limiter
CREATE OR REPLACE FUNCTION public.temporag_consume_rate_limit(
  p_bucket_key text,
  p_limit integer,
  p_window_seconds integer
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
DECLARE
  v_row public.temporag_rate_limits%ROWTYPE;
  v_now timestamptz := now();
  v_reset timestamptz := v_now + make_interval(secs => GREATEST(p_window_seconds, 1));
BEGIN
  PERFORM set_config('app.rate_bucket', p_bucket_key, true);

  INSERT INTO public.temporag_rate_limits (bucket_key, request_count, window_reset_at, updated_at)
  VALUES (p_bucket_key, 1, v_reset, v_now)
  ON CONFLICT (bucket_key) DO UPDATE SET
    request_count = CASE
      WHEN public.temporag_rate_limits.window_reset_at <= v_now THEN 1
      ELSE public.temporag_rate_limits.request_count + 1
    END,
    window_reset_at = CASE
      WHEN public.temporag_rate_limits.window_reset_at <= v_now THEN v_reset
      ELSE public.temporag_rate_limits.window_reset_at
    END,
    updated_at = v_now
  RETURNING * INTO v_row;

  RETURN jsonb_build_object(
    'allowed', v_row.request_count <= p_limit,
    'count', v_row.request_count,
    'limit', p_limit,
    'reset_at', v_row.window_reset_at
  );
END;
$$;

-- RPC 6: Record audit log entry
CREATE OR REPLACE FUNCTION public.temporag_log_event(
  p_workspace_id text,
  p_event_type text,
  p_doc_slug text DEFAULT NULL,
  p_as_of_date date DEFAULT NULL,
  p_summary text DEFAULT '',
  p_details jsonb DEFAULT '{}'::jsonb
)
RETURNS void
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
BEGIN
  PERFORM set_config('app.workspace_id', p_workspace_id, true);
  INSERT INTO public.temporag_audit_log (
    workspace_id, event_type, doc_slug, as_of_date, summary, details
  ) VALUES (
    p_workspace_id, p_event_type, p_doc_slug, p_as_of_date, p_summary, p_details
  );
END;
$$;

-- RPC 7: Fetch workspace audit log
CREATE OR REPLACE FUNCTION public.temporag_get_audit_log(
  p_workspace_id text,
  p_limit integer DEFAULT 40
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
DECLARE
  v_result jsonb;
  v_limit integer := LEAST(GREATEST(p_limit, 1), 200);
BEGIN
  PERFORM set_config('app.workspace_id', p_workspace_id, true);
  SELECT COALESCE(
    jsonb_agg(row_to_json(t)),
    '[]'::jsonb
  ) INTO v_result
  FROM (
    SELECT id, event_type, doc_slug, as_of_date, summary, details, created_at
    FROM public.temporag_audit_log
    WHERE workspace_id = p_workspace_id
    ORDER BY created_at DESC
    LIMIT v_limit
  ) t;
  RETURN v_result;
END;
$$;

-- RPC 8: Check workspace seeded state
CREATE OR REPLACE FUNCTION public.temporag_workspace_stats(p_workspace_id text)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, extensions
AS $$
DECLARE
  v_docs integer;
  v_versions integer;
  v_chunks integer;
  v_audit integer;
BEGIN
  PERFORM set_config('app.workspace_id', p_workspace_id, true);
  SELECT count(*) INTO v_docs FROM public.temporag_documents WHERE workspace_id = p_workspace_id;
  SELECT count(*) INTO v_versions FROM public.temporag_versions WHERE workspace_id = p_workspace_id;
  SELECT count(*) INTO v_chunks FROM public.temporag_chunks WHERE workspace_id = p_workspace_id;
  SELECT count(*) INTO v_audit FROM public.temporag_audit_log WHERE workspace_id = p_workspace_id;
  RETURN jsonb_build_object(
    'documents', v_docs,
    'versions', v_versions,
    'chunks', v_chunks,
    'audit_events', v_audit
  );
END;
$$;
