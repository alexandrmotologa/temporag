export interface PolicyChunkResult {
  chunk_id: string;
  version_id: string;
  doc_slug: string;
  doc_title: string;
  category: string;
  version_number: number;
  version_label: string;
  section_heading: string;
  content: string;
  valid_from: string;
  valid_to: string | null;
  recorded_at: string;
  is_active_on_date: boolean;
  cosine_sim: number;
  recency_decay: number;
  age_days: number;
  combined_score: number;
}

export interface DiffToken {
  text: string;
  kind: "equal" | "added" | "removed";
}

export interface DiffRow {
  op: "equal" | "insert" | "delete" | "replace";
  section: string;
  old_line_no: number | null;
  new_line_no: number | null;
  old_text: string;
  new_text: string;
  old_tokens: DiffToken[];
  new_tokens: DiffToken[];
}

export interface ClauseDiffPayload {
  from_label: string;
  to_label: string;
  stats: {
    added: number;
    removed: number;
    modified: number;
    unchanged: number;
    total_changes: number;
    similarity_ratio: number;
  };
  changed_sections: string[];
  rows: DiffRow[];
}

export interface CompareSnapshot {
  date_a: string;
  date_b: string;
  doc_slug: string | null;
  doc_title: string | null;
  version_a_label: string | null;
  version_b_label: string | null;
  chunks_a: PolicyChunkResult[];
  chunks_b: PolicyChunkResult[];
  diff: ClauseDiffPayload | null;
}

export interface QueryResponse {
  workspace_id: string;
  question: string;
  as_of_date: string;
  known_at: string | null;
  anchor: {
    label: string;
    source: string;
    compare_mode: boolean;
    scrubber_overridden: boolean;
    semantic_query: string;
  };
  scoring: {
    alpha: number;
    half_life_days: number;
  };
  sql_preview: string;
  synthesis: {
    answer: string;
    citations: string[];
    confidence: string;
    mode: string;
    suppressed_note: string;
    rate_limit_status?: string;
  };
  active_chunks: PolicyChunkResult[];
  suppressed_chunks: PolicyChunkResult[];
  naive_chunks: PolicyChunkResult[];
  naive_stale_leaks: number;
  compare: CompareSnapshot | null;
}

export interface PolicyVersion {
  id: string;
  version_number: number;
  version_label: string;
  title: string;
  summary: string;
  change_note: string;
  author_name: string;
  body_markdown: string;
  content_sha256: string;
  valid_from: string;
  valid_to: string | null;
  recorded_at: string;
  is_seeded: boolean;
}

export interface PolicyDocument {
  doc_slug: string;
  title: string;
  category: string;
  owner_team: string;
  is_seeded: boolean;
  versions: PolicyVersion[];
}

export interface TimelineResponse {
  workspace_id: string;
  storage_backend: string;
  document_count: number;
  version_count: number;
  earliest_date: string;
  documents: PolicyDocument[];
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  storage_backend: string;
  embedding_model: string;
  embedding_dim: number;
  ai_synthesis_configured: boolean;
  default_workspace: string;
  today: string;
}

export interface DiffApiResponse {
  doc_slug: string;
  title: string;
  category: string;
  from_version: {
    version_label: string;
    valid_from: string;
    valid_to: string | null;
    author_name: string;
  };
  to_version: {
    version_label: string;
    valid_from: string;
    valid_to: string | null;
    author_name: string;
  };
  diff: ClauseDiffPayload;
}

export interface PublishPreviewResponse {
  workspace_id: string;
  is_new_document: boolean;
  doc_slug: string;
  next_version_label: string;
  effective_date: string;
  collision: boolean;
  collision_reason: string | null;
  closes_version: {
    version_label: string;
    previous_range: string;
    closed_range: string;
  } | null;
  diff: ClauseDiffPayload | null;
}

export interface PublishCommitResponse {
  workspace_id: string;
  published: {
    version_id: string;
    version_number: number;
    version_label: string;
    closed_version_id: string | null;
    closed_version_label: string | null;
    chunk_count: number;
    valid_from: string;
  };
  webhook: {
    sent: boolean;
    reason?: string;
    status_code?: number;
  };
}

export interface AuditEvent {
  id: number;
  event_type: string;
  doc_slug: string | null;
  as_of_date: string | null;
  summary: string;
  details: Record<string, unknown>;
  created_at: string;
}
