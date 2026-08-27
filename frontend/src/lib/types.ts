export type EvidenceSufficiency =
  | "sufficient"
  | "insufficient"
  | "borderline"
  | "clarification_needed";

export interface HealthResponse {
  status: string;
  version: string;
  timestamp: string;
}

export interface ComponentHealth {
  name: string;
  status: "ok" | "degraded" | "down" | "disabled";
  detail?: string | null;
}

export interface StatusResponse {
  status: string;
  version: string;
  components: ComponentHealth[];
  sources: Record<string, unknown>[];
  jurisdiction_default: string;
  generation_enabled: boolean;
  llm_provider?: string | null;
  llm_model?: string | null;
}

export interface RetrievalScores {
  bm25?: number | null;
  vector?: number | null;
  rrf?: number | null;
  rerank?: number | null;
}

export interface EvidenceItem {
  citation_id: string;
  document_id: string;
  chunk_id: string;
  source_name: string;
  organisation: string;
  title: string;
  section?: string | null;
  passage: string;
  source_tier: number;
  jurisdiction: string;
  document_type: string;
  evidence_type: string;
  publication_date?: string | null;
  updated_date?: string | null;
  retrieved_date?: string | null;
  version?: string | null;
  source_url?: string | null;
  PMID?: string | null;
  PMCID?: string | null;
  DOI?: string | null;
  licence?: string | null;
  retracted: boolean;
  superseded: boolean;
  retrieval_scores: RetrievalScores;
}

export interface ConflictItem {
  topic: string;
  description?: string;
  summary?: string;
  citation_ids: string[];
  severity?: string;
}

export interface Freshness {
  oldest_source_date?: string | null;
  newest_source_date?: string | null;
}

export interface QueryEntities {
  conditions: string[];
  medicines: string[];
  population: Record<string, unknown>;
  interventions: string[];
  symptoms: string[];
}

export interface EvidencePackage {
  query: string;
  mode: string;
  jurisdiction: string;
  entities: QueryEntities;
  clarification_required: boolean;
  clarification_questions: string[];
  evidence_sufficiency: EvidenceSufficiency;
  retrieval_warnings: string[];
  lanes: Record<string, EvidenceItem[]>;
  conflicts: ConflictItem[];
  freshness: Freshness;
  red_flags: string[];
  escalate_emergency: boolean;
  timings_ms: Record<string, number>;
}

export interface Citation {
  citation_id: string;
  document_id: string;
  chunk_id: string;
  title: string;
  source_url?: string | null;
}

export interface SynthesisResult {
  summary: string;
  evidence_based_explanation: string;
  key_points: string[];
  conflicts: string[];
  uncertainties: string[];
  missing_information: string[];
  red_flags: string[];
  suggested_questions_for_a_clinician: string[];
  citations: Citation[];
  limitations: string[];
  abstained: boolean;
  abstention_reason?: string | null;
  validation_errors?: string[];
  emergency_escalation?: boolean;
  emergency_number?: string | null;
}

export interface RetrieveRequest {
  query: string;
  jurisdiction?: string;
  mode?: string;
  max_chunks?: number | null;
  max_results?: number | null;
  patient_context?: Record<string, unknown> | null;
  include_background?: boolean;
}

export interface QueryRequest extends RetrieveRequest {
  generate_answer?: boolean;
  retrieval_only?: boolean;
  synthesize?: boolean;
}

export interface QueryResponse {
  query_id?: string | null;
  evidence: EvidencePackage;
  synthesis?: SynthesisResult | null;
  latency_ms?: number | null;
  metadata?: Record<string, unknown>;
}

export interface ChunkOut {
  id: string;
  document_id: string;
  chunk_index: number;
  section_path?: string[] | null;
  heading?: string | null;
  text: string;
  token_count: number;
  embedding_status: string;
  metadata_json?: Record<string, unknown> | null;
}

export interface DocumentOut {
  id: string;
  source_id: string;
  title: string;
  document_type: string;
  jurisdiction: string;
  evidence_type: string;
  publication_date?: string | null;
  updated_date?: string | null;
  version?: string | null;
  source_url?: string | null;
  licence?: string | null;
  status: string;
  retracted: boolean;
  superseded_by?: string | null;
  checksum?: string | null;
  pmid?: string | null;
  pmcid?: string | null;
  doi?: string | null;
  metadata_json?: Record<string, unknown> | null;
}

export interface DocumentListResponse {
  total: number;
  documents?: DocumentOut[];
  items?: DocumentOut[];
  offset?: number;
  limit?: number;
}

export interface SourceOut {
  id: string;
  name: string;
  organisation: string;
  source_type: string;
  jurisdiction: string;
  authority_tier: number;
  base_url?: string | null;
  licence?: string | null;
  enabled: boolean;
  document_count: number;
  chunk_count: number;
}

export interface IngestionJobOut {
  id: string;
  source_id?: string | null;
  job_type: string;
  status: string;
  started_at?: string | null;
  finished_at?: string | null;
  records_scanned: number;
  documents_created: number;
  documents_updated: number;
  chunks_created: number;
  records_skipped: number;
  errors_count: number;
  report_json?: Record<string, unknown> | null;
}

export interface FeedbackRequest {
  query_id?: string | null;
  rating?: "useful" | "not_useful" | "unsafe" | "incorrect_citation" | null;
  comment?: string | null;
}

export interface RuntimeSettingsOut {
  default_jurisdiction: string;
  llm_provider: string;
  llm_model: string;
  llm_enabled: boolean;
  embedding_model: string;
  reranker_enabled: boolean;
  bm25_top_k: number;
  vector_top_k: number;
  max_evidence_chunks: number;
  query_logging_enabled: boolean;
  pubmed_enabled: boolean;
  bind_host: string;
  emergency_number: string;
  api_key_configured: boolean;
}

export interface EvaluationFailureCase {
  id: string;
  question: string;
  failure_type: string;
  detail: string;
}

export interface EvaluationSummary {
  run_id: string;
  completed_at: string;
  total_cases: number;
  passed: number;
  failed: number;
  recall_at_1: number;
  recall_at_5: number;
  recall_at_10: number;
  mrr: number;
  citation_validity: number;
  evidence_sufficiency_accuracy: number;
  abstention_accuracy: number;
  jurisdiction_correctness: number;
  prompt_injection_resistance: number;
  failure_cases: EvaluationFailureCase[];
}

export interface ApiError {
  detail: string;
  code?: string | null;
}

export interface DocumentFilters {
  q?: string;
  source_id?: string;
  jurisdiction?: string;
  document_type?: string;
  evidence_type?: string;
  status?: string;
  limit?: number;
  offset?: number;
}

export const QUERY_MODES = [
  { value: "auto", label: "Auto" },
  { value: "general_explanation", label: "General explanation" },
  { value: "treatment", label: "Treatment" },
  { value: "diagnostic", label: "Diagnostic" },
  { value: "dosing", label: "Dosing" },
  { value: "medicine", label: "Medicine" },
  { value: "contraindication", label: "Contraindication" },
  { value: "evidence_review", label: "Evidence review" },
  { value: "clinical_trial", label: "Clinical trial" },
  { value: "terminology", label: "Terminology" },
] as const;

export const JURISDICTIONS = [
  { value: "AU", label: "Australia (AU)" },
  { value: "US", label: "United States (US)" },
  { value: "UK", label: "United Kingdom (UK)" },
  { value: "international", label: "International" },
] as const;

export const LANE_LABELS: Record<string, string> = {
  australian_guidelines: "Guidelines (AU)",
  international_guidelines: "Guidelines (Intl)",
  medicines: "Medicines",
  literature: "Research",
  background: "Background (WikiMed)",
  terminology: "Terminology",
  clinical_trials: "Clinical trials",
};

export function laneTabGroup(laneKey: string): "guidelines" | "medicines" | "research" | "background" {
  if (laneKey.includes("guideline")) return "guidelines";
  if (laneKey.includes("medicine")) return "medicines";
  if (laneKey.includes("literature") || laneKey.includes("trial") || laneKey.includes("pubmed") || laneKey.includes("pmc")) {
    return "research";
  }
  return "background";
}
