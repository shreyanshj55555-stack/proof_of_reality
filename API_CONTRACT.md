# API_CONTRACT.md — PROOF OF REALITY

This document defines the exact REST API contract between the **React frontend** and the **FastAPI backend**. Keeping this contract clear lets you build and test the backend and frontend smoothly without guesswork.

---

## 1. General Conventions

- **Base URL (local only):** `http://127.0.0.1:8000/api/v1`
- **Auto-generated interactive docs:** `http://127.0.0.1:8000/docs` *(built into FastAPI)*
- **Data format:** JSON (`application/json`), except file uploads (`multipart/form-data`) and file/PDF downloads (`application/octet-stream`, `image/png`, `application/pdf`).
- **IDs:** UUID v4 strings for primary entities (except `evidence_events.id` and `metadata_entries.id`, which are sequential integers).
- **Timestamps:** ISO 8601 UTC strings ending in `Z` (e.g., `2026-12-24T14:00:00Z`).
- **Security headers on downloads:** `X-Content-Type-Options: nosniff` and `Content-Disposition: attachment` for originals/reports.

### Standard Error Envelope
Every error response (`4xx` / `5xx`) uses the same predictable structure:

```json
{
  "error": {
    "code": "UNSUPPORTED_FILE_TYPE",
    "message": "Only JPEG, PNG, WebP, TIFF images and PDF files are supported in this version.",
    "details": {
      "detected_mime": "application/x-msdownload"
    }
  }
}
```

### Standard HTTP Status Codes
| Code | Meaning |
| :--- | :--- |
| `200 OK` | Request succeeded |
| `201 Created` | Resource created (evidence uploaded, case created, report generated) |
| `400 Bad Request` | Invalid input, malformed UUID, or business rule violation |
| `404 Not Found` | Evidence, case, link, artifact, or report not found |
| `409 Conflict` | Duplicate manual link already exists |
| `413 Payload Too Large` | File exceeds configured size limit |
| `415 Unsupported Media Type` | File extension or magic bytes do not match allowed types |
| `422 Unprocessable Entity` | Pydantic schema validation error |
| `500 Internal Server Error` | Unexpected error (no raw stack traces returned to client) |

### Pagination Query Params (on list endpoints)
- `limit` (integer, default `25`, max `100`)
- `offset` (integer, default `0`)

Paginated response wrapper:
```json
{
  "items": [],
  "total": 0,
  "limit": 25,
  "offset": 0
}
```

---

## 2. Shared Enums

| Enum | Allowed Values |
| :--- | :--- |
| `Mode` | `public`, `professional` |
| `EvidenceType` | `image`, `pdf`, `video` *(future)*, `audio` *(future)* |
| `IntegrityStatus` | `matched_at_ingest`, `verified_match`, `mismatch_detected` |
| `AuthenticityLabel` | `not_analyzed`, `no_technical_anomalies_observed`, `informational_notes_only`, `review_recommended`, `inconclusive` |
| `FindingCategory` | `integrity`, `metadata`, `structure`, `visual_anomaly`, `security_risk` |
| `Severity` | `info`, `low`, `medium`, `high` |
| `Confidence` | `low`, `medium`, `high` |
| `LinkType` | `same_hash_duplicate`, `metadata_similar`, `derived_from`, `references`, `corroborates`, `contradicts`, `related_manual` |
| `LinkStatus` | `suggested`, `confirmed`, `rejected` |
| `ReportType` | `public_summary`, `professional_forensic` |
| `GroundingStatus` | `grounded`, `partial`, `insufficient_evidence` |

---

## 3. Endpoints

### 3.1 System & Health

#### `GET /health`
Reports backend status, SQLite connectivity, and availability of local forensic tools (never fakes availability).

**Response `200 OK`:**
```json
{
  "status": "ok",
  "version": "0.1.0",
  "database": {
    "status": "connected",
    "path": "storage/proof_of_reality.db"
  },
  "limits": {
    "max_image_bytes": 26214400,
    "max_image_pixels": 40000000,
    "max_pdf_bytes": 52428800,
    "max_pdf_pages_processed": 200,
    "max_pdf_thumbnail_pages": 10,
    "max_pdf_render_dpi": 144,
    "pdf_processing_timeout_seconds": 30,
    "exiftool_timeout_seconds": 20
  },
  "tools": {
    "pillow": { "available": true, "required": true, "version": "10.xx", "details": null },
    "opencv": { "available": true, "required": true, "version": "4.xx", "details": null },
    "pymupdf": { "available": true, "required": true, "version": "1.xx", "details": null },
    "reportlab": { "available": true, "required": true, "version": "4.xx", "details": null },
    "exiftool": { "available": false, "required": false, "version": null, "details": "Optional: ExifTool not found on PATH; Pillow and PyMuPDF metadata remain available." }
  }
}
```

*(Note: `"10.xx"` etc. are format placeholders in this contract; live endpoints report real installed versions or `available: false`. If optional `exiftool` is missing, overall `status` stays `"ok"`; if SQLite or a required Python library is missing, `status` reports `"degraded"`.)*

---

### 3.2 Cases (Primarily Professional Mode)

#### `POST /cases`
Create a new investigation case.

**Request:**
```json
{
  "title": "Sample Document Review",
  "description": "Investigating two submitted PDF copies and one photo."
}
```
**Response `201 Created`:**
```json
{
  "id": "b1f2c3d4-0000-4000-8000-000000000001",
  "title": "Sample Document Review",
  "description": "Investigating two submitted PDF copies and one photo.",
  "status": "open",
  "evidence_count": 0,
  "created_at": "2026-12-24T14:00:00Z",
  "updated_at": "2026-12-24T14:00:00Z"
}
```

#### `GET /cases`
List cases (paginated). Query params: `status=open|archived`, `limit`, `offset`.

#### `GET /cases/{case_id}`
Get single case details including summary counts (`evidence_count`, `finding_counts_by_severity`, `link_count`, `report_count`).

#### `PATCH /cases/{case_id}`
Update `title`, `description`, or `status`.

#### `DELETE /cases/{case_id}`
Delete a case record. Query param `delete_evidence=false` (default keeps evidence unassigned; if `true`, deletes associated evidence files and records too).

---

### 3.3 Evidence & Evidence DNA

#### `POST /evidence`
Ingest a file securely as `multipart/form-data`.

**Form Fields:**
- `file` *(required)* — image (`jpg/jpeg/png/webp/tiff`) or `pdf`
- `mode` *(optional, default `"public"`)* — `public` | `professional`
- `case_id` *(optional)* — UUID of an existing case
- `notes` *(optional)* — short intake note

**What the backend does:**
1. Enforces max file size.
2. Checks extension allowlist **and** magic bytes.
3. Streams file into `storage/vault/<uuid>.<ext>` while computing **SHA-256**.
4. Marks file read-only on disk.
5. Writes `evidence_items` row + first hash-chained `INGESTED` event in `evidence_events`.
6. Checks for existing identical SHA-256 items and reports `matching_evidence_ids` (does **not** silently discard the upload).

**Response `201 Created`:**
```json
{
  "id": "e1f2c3d4-0000-4000-8000-000000000010",
  "case_id": "b1f2c3d4-0000-4000-8000-000000000001",
  "mode": "professional",
  "original_filename": "receipt_photo.jpg",
  "declared_extension": ".jpg",
  "detected_mime": "image/jpeg",
  "evidence_type": "image",
  "file_size_bytes": 245120,
  "sha256": "<64-char-hex-digest>",
  "integrity_status": "matched_at_ingest",
  "authenticity_label": "not_analyzed",
  "truthfulness_note": "Automated file forensics cannot determine whether the real-world claim associated with this file is true. Corroboration with external sources and human judgment are required.",
  "matching_evidence_ids": [],
  "notes": "Submitted for review",
  "ingested_at": "2026-12-24T14:05:00Z"
}
```

#### `GET /evidence`
List evidence items (paginated). Query params: `case_id`, `evidence_type`, `mode`, `sha256`, `q` (filename search), `limit`, `offset`.

#### `GET /evidence/{evidence_id}`
Get full Evidence DNA summary plus the **three clearly separated pillar blocks**:

**Response `200 OK`:**
```json
{
  "id": "e1f2c3d4-0000-4000-8000-000000000010",
  "case_id": "b1f2c3d4-0000-4000-8000-000000000001",
  "mode": "public",
  "original_filename": "receipt_photo.jpg",
  "evidence_type": "image",
  "detected_mime": "image/jpeg",
  "file_size_bytes": 245120,
  "sha256": "<64-char-hex-digest>",
  "pillars": {
    "integrity": {
      "status": "verified_match",
      "explanation": "The file bytes currently stored in the vault match the SHA-256 fingerprint recorded at intake.",
      "last_verified_at": "2026-12-24T14:06:00Z",
      "scope_note": "This confirms the file has not changed after intake. It does not prove the file was unmodified before intake."
    },
    "authenticity_signals": {
      "label": "informational_notes_only",
      "explanation": "Analysis finished with informational notes only (for example, camera metadata is absent). Missing metadata alone does not indicate tampering.",
      "finding_counts": { "info": 1, "low": 0, "medium": 0, "high": 0 }
    },
    "truthfulness": {
      "status": "not_determinable_by_file_analysis",
      "explanation": "Automated file forensics cannot prove whether the real-world event or claim associated with this file is true. External corroboration and human judgment are required."
    }
  },
  "ingested_at": "2026-12-24T14:05:00Z"
}
```
> Notice there is **never** an `"is_fake": true/false` field or a `"fake_percentage"` field anywhere in this API.

#### `DELETE /evidence/{evidence_id}`
Permanently deletes the evidence item, its vault file, derived artifacts, findings, metadata, events, and links from local storage. Returns `200 OK` with `{ "deleted_id": "..." }`.

#### `POST /evidence/{evidence_id}/verify-integrity`
Re-computes SHA-256 from the actual bytes in `storage/vault/` and compares to the stored `sha256`, appending `INTEGRITY_VERIFIED` or `INTEGRITY_MISMATCH` to `evidence_events`.

**Response `200 OK`:**
```json
{
  "evidence_id": "e1f2c3d4-0000-4000-8000-000000000010",
  "recorded_sha256": "<64-char-hex-digest>",
  "current_sha256": "<64-char-hex-digest>",
  "matches": true,
  "integrity_status": "verified_match",
  "dna_chain_valid": true,
  "verified_at": "2026-12-24T14:06:00Z"
}
```

#### `GET /evidence/{evidence_id}/dna/events`
Returns the chronological append-only Evidence DNA custody timeline plus whether the local hash chain verifies cleanly (`chain_valid: true|false`).

#### `POST /evidence/{evidence_id}/dna/events`
Append a manual investigator note event (`event_type` restricted to `ANALYST_NOTE`).

**Request:**
```json
{
  "summary": "Received original screenshot via email from requester.",
  "details": { "source_channel": "email" }
}
```

#### `GET /evidence/{evidence_id}/download`
Downloads the original vault file safely with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`.

---

### 3.4 Reality Check (Analysis, Findings, Metadata, Artifacts)

#### `POST /evidence/{evidence_id}/analyze`
Runs the appropriate analyzer (`image_analyzer` or `pdf_analyzer`) on the stored read-only original. Saves a new `analysis_runs` row, structured `findings`, `metadata_entries`, `derived_artifacts`, and appends an `ANALYZED` event to Evidence DNA.

**Request (optional body):**
```json
{
  "force_rerun": false
}
```

**Response `200 OK`:** Returns the `analysis_run` summary, updated `authenticity_label`, finding count summary, and artifact IDs.

*(MVP note: small images and PDFs run synchronously for simplicity. If heavy video/audio analyzers are added later, this endpoint can switch to returning `202 Accepted` with a job status endpoint.)*

#### `GET /evidence/{evidence_id}/analysis-runs`
Lists all analysis runs for the evidence item (newest first), including `analyzer_version`, `status`, and `tool_versions`.

#### `GET /evidence/{evidence_id}/findings`
Query params:
- `mode=public|professional` *(default `public`)*
- `category` *(optional filter)*
- `severity` *(optional filter)*

**Response `200 OK` (example showing honest, non-accusatory finding):**
```json
{
  "evidence_id": "e1f2c3d4-0000-4000-8000-000000000010",
  "mode": "public",
  "authenticity_label": "informational_notes_only",
  "items": [
    {
      "id": "f0010000-0000-4000-8000-000000000001",
      "finding_code": "F-001",
      "rule_id": "IMG_EXIF_MISSING",
      "category": "metadata",
      "severity": "info",
      "confidence": "high",
      "title": "No camera details found inside this image",
      "summary": "This image does not contain camera make, model, or capture-date metadata (EXIF).",
      "benign_explanation": "This is very common and normal. Apps like WhatsApp, Instagram, and email services automatically remove metadata to save space and protect privacy.",
      "limitations": "Missing metadata does not mean the image was edited or fake. It only means this tool has fewer technical clues to inspect.",
      "technical_details": null
    }
  ]
}
```
*(In `mode=professional`, `title`, `summary`, and `technical_details` return the detailed technical versions and raw JSON evidence.)*

#### `GET /evidence/{evidence_id}/metadata`
Query params: `group_name`, `source_tool`, `q` (search key or value). Returns extracted metadata entries.

#### `GET /evidence/{evidence_id}/artifacts`
Lists generated visual artifacts (`preview_png`, `ela_heatmap`, `pdf_page_thumb`) with `id`, `artifact_type`, `page_number`, `caption`, and URL `/api/v1/artifacts/{id}`.

#### `GET /artifacts/{artifact_id}`
Serves the generated PNG image safely (`image/png`, `X-Content-Type-Options: nosniff`).

---

### 3.5 Truth Trail (Evidence Relationships)

#### `POST /truth-trail/auto-discover`
Scans evidence items (optionally restricted to `case_id`) and creates **`suggested`** links for:
- Exact SHA-256 matches (`same_hash_duplicate`)
- Shared key metadata such as identical non-empty camera serial / author / exact software+timestamp (`metadata_similar`, tagged `confidence: "low"` or `"medium"`)

**Request:**
```json
{
  "case_id": "b1f2c3d4-0000-4000-8000-000000000001"
}
```
**Response `200 OK`:** `{ "new_suggestions_created": 2, "skipped_existing": 1 }`

#### `GET /truth-trail/graph`
Query params: `case_id`, `evidence_id`, `status=suggested|confirmed|rejected`.

**Response `200 OK`:**
```json
{
  "nodes": [
    {
      "id": "e1f2c3d4-0000-4000-8000-000000000010",
      "label": "receipt_photo.jpg",
      "evidence_type": "image",
      "authenticity_label": "informational_notes_only",
      "sha256_short": "a1b2c3d4e5f6"
    }
  ],
  "edges": [
    {
      "id": "l0010000-0000-4000-8000-000000000001",
      "source_evidence_id": "e1f2c3d4-0000-4000-8000-000000000010",
      "target_evidence_id": "e1f2c3d4-0000-4000-8000-000000000011",
      "link_type": "same_hash_duplicate",
      "status": "suggested",
      "origin": "auto",
      "confidence": "high",
      "reason": "Both files share the exact same SHA-256 fingerprint."
    }
  ]
}
```

#### `POST /truth-trail/links`
Create a manual relationship link (defaults to `origin: "manual"`, `status: "confirmed"`).

#### `PATCH /truth-trail/links/{link_id}`
Update `status` (`suggested` → `confirmed` or `rejected`), `confidence`, `link_type`, or `reason`.

#### `DELETE /truth-trail/links/{link_id}`
Remove a relationship link.

---

### 3.6 Forensic Copilot (Local Grounded Q&A)

#### `POST /copilot/ask`
Answers a question strictly using stored findings, metadata, Evidence DNA events, and Truth Trail links.

**Request:**
```json
{
  "evidence_id": "e1f2c3d4-0000-4000-8000-000000000010",
  "case_id": null,
  "mode": "public",
  "question": "Is this image fake because there is no camera data?"
}
```

**Response `200 OK`:**
```json
{
  "message_id": "m0010000-0000-4000-8000-000000000001",
  "engine": "deterministic_v1",
  "grounding_status": "grounded",
  "answer": "No — missing camera metadata alone does not mean this image is fake. Finding F-001 notes that EXIF metadata is absent, which is very common for images shared on messaging apps or social platforms. Automated analysis cannot determine whether the real-world scene or claim is true.",
  "citations": [
    {
      "type": "finding",
      "id": "f0010000-0000-4000-8000-000000000001",
      "code": "F-001",
      "excerpt": "This image does not contain camera make, model, or capture-date metadata (EXIF)."
    }
  ],
  "limitations": [
    "This explanation is generated solely from local findings recorded in this app.",
    "It cannot establish real-world truthfulness or prove intent."
  ],
  "suggested_followups": [
    "What checks were actually run on this file?",
    "Has this file changed since upload?",
    "Are there any related files in Truth Trail?"
  ]
}
```

If asked something unsupported (e.g., *"Who took this photo?"*), `grounding_status` is `"insufficient_evidence"`, `citations` is `[]`, and `answer` explicitly states that no recorded finding supports an answer.

#### `GET /copilot/history`
Query params: `evidence_id`, `case_id`, `limit`, `offset`. Returns past Copilot Q&A items for transparency.

---

### 3.7 Trust Report (PDF Export)

#### `POST /reports`
Generate a downloadable Trust Report PDF with ReportLab.

**Request:**
```json
{
  "evidence_id": "e1f2c3d4-0000-4000-8000-000000000010",
  "case_id": null,
  "report_type": "public_summary",
  "include_artifacts": true
}
```
*(Provide either `evidence_id` for a single-file report, or `case_id` for a multi-evidence case report in Professional mode.)*

**Response `201 Created`:**
```json
{
  "id": "r0010000-0000-4000-8000-000000000001",
  "report_type": "public_summary",
  "evidence_id": "e1f2c3d4-0000-4000-8000-000000000010",
  "case_id": null,
  "report_sha256": "<64-char-hex-digest>",
  "download_url": "/api/v1/reports/r0010000-0000-4000-8000-000000000001/download",
  "generated_at": "2026-12-24T14:15:00Z"
}
```

#### `GET /reports`
List generated reports (filter by `case_id`, `evidence_id`, `report_type`, paginated).

#### `GET /reports/{report_id}/download`
Streams the generated PDF with `Content-Type: application/pdf`, `Content-Disposition: attachment`, and `X-Content-Type-Options: nosniff`.

---

## 4. Future API Extensions (Post-MVP)
- `POST /evidence/{evidence_id}/analyze` will transparently support `video` and `audio` analyzers (potentially returning `202 Accepted` + `GET /jobs/{job_id}` when processing takes longer than a few seconds).
- Optional `GET /copilot/engines` if Tier 2 local LLM (Ollama) is added later.
