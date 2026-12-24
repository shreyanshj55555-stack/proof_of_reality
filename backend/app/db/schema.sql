-- PROOF OF REALITY — SQLite Schema (MVP)
-- Note: In Milestone 1, tables are created safely on startup so the database
-- foundation is ready. Forensic workflows using these tables are added in Milestones 2-7.
--
-- Important integrity notes:
-- * evidence_events uses a hash chain to be TAMPER-EVIDENT (not tamper-proof).
--   A local administrator with DB and file access could alter rows and recompute hashes.
-- * Read-only vault file permissions are a protective measure, not absolute immutability.

CREATE TABLE IF NOT EXISTS cases (
    id              TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    description     TEXT DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'archived')),
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_items (
    id                  TEXT PRIMARY KEY,
    case_id             TEXT REFERENCES cases(id) ON DELETE SET NULL,
    mode                TEXT NOT NULL
        CHECK (mode IN ('public', 'professional')),
    original_filename   TEXT NOT NULL,
    declared_extension  TEXT NOT NULL,
    detected_mime       TEXT NOT NULL,
    evidence_type       TEXT NOT NULL
        CHECK (evidence_type IN ('image', 'pdf', 'video', 'audio')),
    file_size_bytes     INTEGER NOT NULL,
    sha256              TEXT NOT NULL,
    vault_path          TEXT NOT NULL UNIQUE,
    notes               TEXT DEFAULT '',
    integrity_status    TEXT NOT NULL DEFAULT 'matched_at_ingest'
        CHECK (integrity_status IN ('matched_at_ingest', 'verified_match', 'mismatch_detected')),
    authenticity_label  TEXT NOT NULL DEFAULT 'not_analyzed'
        CHECK (authenticity_label IN (
            'not_analyzed',
            'no_technical_anomalies_observed',
            'informational_notes_only',
            'review_recommended',
            'inconclusive'
        )),
    last_verified_at    TEXT,
    ingested_at         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evidence_sha256 ON evidence_items(sha256);
CREATE INDEX IF NOT EXISTS idx_evidence_case_id ON evidence_items(case_id);
CREATE INDEX IF NOT EXISTS idx_evidence_type ON evidence_items(evidence_type);

CREATE TABLE IF NOT EXISTS evidence_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_id     TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    event_type      TEXT NOT NULL,
    actor           TEXT NOT NULL DEFAULT 'local_user',
    summary         TEXT NOT NULL,
    details_json    TEXT NOT NULL DEFAULT '{}',
    prev_event_hash TEXT,
    event_hash      TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_evidence ON evidence_events(evidence_id, id);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id                  TEXT PRIMARY KEY,
    evidence_id         TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analyzer_name       TEXT NOT NULL,
    analyzer_version    TEXT NOT NULL,
    status              TEXT NOT NULL
        CHECK (status IN ('running', 'completed', 'partial', 'failed')),
    tool_versions_json  TEXT NOT NULL DEFAULT '{}',
    error_message       TEXT,
    started_at          TEXT NOT NULL,
    completed_at        TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_evidence ON analysis_runs(evidence_id);

CREATE TABLE IF NOT EXISTS findings (
    id                      TEXT PRIMARY KEY,
    evidence_id             TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analysis_run_id         TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    finding_code            TEXT NOT NULL,
    rule_id                 TEXT NOT NULL,
    category                TEXT NOT NULL
        CHECK (category IN ('integrity', 'metadata', 'structure', 'visual_anomaly', 'security_risk')),
    severity                TEXT NOT NULL
        CHECK (severity IN ('info', 'low', 'medium', 'high')),
    confidence              TEXT NOT NULL
        CHECK (confidence IN ('low', 'medium', 'high')),
    title_public            TEXT NOT NULL,
    title_technical         TEXT NOT NULL,
    summary_public          TEXT NOT NULL,
    summary_technical       TEXT NOT NULL,
    benign_explanation      TEXT NOT NULL,
    limitations             TEXT NOT NULL,
    technical_details_json  TEXT NOT NULL DEFAULT '{}',
    created_at              TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_findings_evidence ON findings(evidence_id);
CREATE INDEX IF NOT EXISTS idx_findings_severity ON findings(severity);

CREATE TABLE IF NOT EXISTS metadata_entries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_id     TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    source_tool     TEXT NOT NULL,
    group_name      TEXT NOT NULL DEFAULT 'general',
    key_name        TEXT NOT NULL,
    value_text      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_metadata_evidence ON metadata_entries(evidence_id);
CREATE INDEX IF NOT EXISTS idx_metadata_key_val ON metadata_entries(key_name, value_text);

CREATE TABLE IF NOT EXISTS derived_artifacts (
    id              TEXT PRIMARY KEY,
    evidence_id     TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    artifact_type   TEXT NOT NULL,
    page_number     INTEGER,
    file_path       TEXT NOT NULL UNIQUE,
    mime_type       TEXT NOT NULL DEFAULT 'image/png',
    caption         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_artifacts_evidence ON derived_artifacts(evidence_id);

CREATE TABLE IF NOT EXISTS truth_trail_links (
    id                  TEXT PRIMARY KEY,
    case_id             TEXT REFERENCES cases(id) ON DELETE SET NULL,
    source_evidence_id  TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    target_evidence_id  TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    link_type           TEXT NOT NULL
        CHECK (link_type IN (
            'same_hash_duplicate',
            'metadata_similar',
            'derived_from',
            'references',
            'corroborates',
            'contradicts',
            'related_manual'
        )),
    status              TEXT NOT NULL DEFAULT 'suggested'
        CHECK (status IN ('suggested', 'confirmed', 'rejected')),
    origin              TEXT NOT NULL
        CHECK (origin IN ('auto', 'manual')),
    confidence          TEXT NOT NULL DEFAULT 'medium'
        CHECK (confidence IN ('low', 'medium', 'high')),
    reason              TEXT NOT NULL DEFAULT '',
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    CHECK (source_evidence_id <> target_evidence_id),
    UNIQUE (source_evidence_id, target_evidence_id, link_type)
);

CREATE INDEX IF NOT EXISTS idx_links_source ON truth_trail_links(source_evidence_id);
CREATE INDEX IF NOT EXISTS idx_links_target ON truth_trail_links(target_evidence_id);

CREATE TABLE IF NOT EXISTS reports (
    id              TEXT PRIMARY KEY,
    case_id         TEXT REFERENCES cases(id) ON DELETE SET NULL,
    evidence_id     TEXT REFERENCES evidence_items(id) ON DELETE SET NULL,
    report_type     TEXT NOT NULL
        CHECK (report_type IN ('public_summary', 'professional_forensic')),
    file_path       TEXT NOT NULL UNIQUE,
    report_sha256   TEXT NOT NULL,
    generated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_messages (
    id               TEXT PRIMARY KEY,
    case_id          TEXT REFERENCES cases(id) ON DELETE SET NULL,
    evidence_id      TEXT REFERENCES evidence_items(id) ON DELETE SET NULL,
    mode             TEXT NOT NULL CHECK (mode IN ('public', 'professional')),
    question         TEXT NOT NULL,
    answer           TEXT NOT NULL,
    grounding_status TEXT NOT NULL
        CHECK (grounding_status IN ('grounded', 'partial', 'insufficient_evidence')),
    citations_json   TEXT NOT NULL DEFAULT '[]',
    engine           TEXT NOT NULL DEFAULT 'deterministic_v1',
    created_at       TEXT NOT NULL
);
