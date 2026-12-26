export type AppMode = 'public' | 'professional';
export type EvidenceType = 'image' | 'pdf' | 'video' | 'audio';
export type IntegrityStatus =
  | 'matched_at_ingest'
  | 'verified_match'
  | 'mismatch_detected';
export type AuthenticityLabel =
  | 'not_analyzed'
  | 'no_technical_anomalies_observed'
  | 'informational_notes_only'
  | 'review_recommended'
  | 'inconclusive';

export interface DatabaseStatus {
  status: 'connected' | 'error';
  path: string;
  error: string | null;
}

export interface ToolStatus {
  available: boolean;
  required: boolean;
  version: string | null;
  details: string | null;
}

export interface LimitsStatus {
  max_image_bytes: number;
  max_image_pixels: number;
  max_pdf_bytes: number;
  max_pdf_pages_processed: number;
  max_pdf_thumbnail_pages: number;
  max_pdf_render_dpi: number;
  pdf_processing_timeout_seconds: number;
  exiftool_timeout_seconds: number;
}

export interface HealthResponse {
  status: 'ok' | 'degraded';
  app_name: string;
  version: string;
  environment: string;
  database: DatabaseStatus;
  limits: LimitsStatus;
  tools: Record<string, ToolStatus>;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}

export interface EvidenceSummary {
  id: string;
  case_id: string | null;
  mode: AppMode;
  original_filename: string;
  declared_extension: string;
  detected_mime: string;
  evidence_type: EvidenceType;
  file_size_bytes: number;
  sha256: string;
  integrity_status: IntegrityStatus;
  authenticity_label: AuthenticityLabel;
  notes: string;
  last_verified_at: string | null;
  ingested_at: string;
}

export interface EvidenceIngestResponse extends EvidenceSummary {
  upload_status: 'registered';
  matching_evidence_ids: string[];
  fingerprint_explanation: string;
  truthfulness_note: string;
  integrity_scope_note: string;
}

export interface EvidenceDetailResponse extends EvidenceSummary {
  pillars: {
    integrity: {
      status: IntegrityStatus;
      explanation: string;
      last_verified_at: string | null;
      scope_note: string;
    };
    authenticity_signals: {
      label: AuthenticityLabel;
      explanation: string;
    };
    truthfulness: {
      status: 'not_determinable_by_file_analysis';
      explanation: string;
    };
  };
  fingerprint_explanation: string;
  matching_evidence_ids: string[];
}

export interface EvidenceListResponse {
  items: EvidenceSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface IntegrityVerificationResponse {
  evidence_id: string;
  recorded_sha256: string;
  current_sha256: string | null;
  matches: boolean;
  integrity_status: IntegrityStatus;
  dna_chain_valid: boolean;
  verified_at: string;
  message: string;
  scope_note: string;
}

export interface CustodyEvent {
  id: number;
  evidence_id: string;
  event_type: string;
  actor: string;
  summary: string;
  details: Record<string, unknown>;
  prev_event_hash: string | null;
  event_hash: string;
  created_at: string;
}

export interface CustodyHistoryResponse {
  evidence_id: string;
  chain_valid: boolean;
  limitation_note: string;
  items: CustodyEvent[];
}

export type FindingStatus = 'pass' | 'warning' | 'inconclusive' | 'error';

export interface AnalysisFinding {
  id: string;
  finding_code: string;
  rule_id: string;
  test_name: string;
  status: FindingStatus;
  category: string;
  severity: string;
  confidence: string;
  title: string;
  observation: string;
  explanation: string;
  benign_explanation: string;
  limitations: string;
  artifact_id: string | null;
  artifact_url: string | null;
  technical_details: Record<string, unknown> | null;
}

export interface DerivedArtifactItem {
  id: string;
  artifact_type: string;
  page_number: number | null;
  mime_type: string;
  caption: string;
  url: string;
  is_derived: true;
  created_at: string;
}

export interface MetadataEntryItem {
  source_tool: string;
  group_name: string;
  key_name: string;
  value_text: string;
}

export interface AnalysisRunInfo {
  id: string;
  evidence_id: string;
  analyzer_name: string;
  analyzer_version: string;
  status: 'running' | 'completed' | 'partial' | 'failed';
  tool_versions: Record<string, string | null>;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface ImageAnalysisResponse {
  evidence_id: string;
  evidence_type: EvidenceType;
  mode: AppMode;
  run: AnalysisRunInfo;
  integrity_status: IntegrityStatus;
  authenticity_label: AuthenticityLabel;
  summary_public: string;
  summary_technical: string;
  limitations_note: string;
  image_properties: Record<string, string>;
  exif_metadata: Record<string, string>;
  phash: string | null;
  phash_note: string | null;
  pdf_metadata: Record<string, string>;
  pdf_structure: Record<string, string>;
  artifacts: DerivedArtifactItem[];
  findings: AnalysisFinding[];
  metadata_entries: MetadataEntryItem[];
}

export type EvidenceAnalysisResponse = ImageAnalysisResponse;
