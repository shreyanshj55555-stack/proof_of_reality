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

### 3.3 Evidence & Evidence DNA *(Implemented in Milestone 2)*

#### `POST /evidence`
Ingest a file securely as `multipart/form-data`.

**Form Fields:**
- `file` *(required)* — image (`jpg/jpeg/png/webp/tiff`) or `pdf`
- `mode` *(optional, default `"public"`)* — `public` | `professional`
- `notes` *(optional)* — short intake note *(max 2,000 chars)*
- *(`case_id` linking is deferred until Cases CRUD is implemented in a later milestone.)*

**What the backend does:**
1. Sanitizes display filename (never used as a filesystem path) and checks extension allowlist.
2. Streams bytes in 64 KB chunks to a temporary staging file inside `storage/vault/`, enforcing **25 MB image / 50 MB PDF** limits while computing **SHA-256** (`hashlib`).
3. Ignores browser-supplied `Content-Type` headers; inspects magic-byte signatures and rejects cross-family spoofs (e.g., PDF renamed `.jpg`).
4. Validates actual structure/content using Pillow (with `MAX_IMAGE_PIXELS` cap) or PyMuPDF (`import pymupdf`).
5. Moves the file atomically to `storage/vault/<uuid><canonical_ext>` and applies read-only permissions (protective measure, not absolute immutability).
6. Writes `evidence_items` row + initial hash-chained `INGESTED` event in `evidence_events`.
7. Reports `matching_evidence_ids` for exact SHA-256 duplicates without discarding the upload.
8. Never returns `vault_path` or local filesystem paths in API responses.

**Response `201 Created`:**
```json
{
  "id": "e1f2c3d4-0000-4000-8000-000000000010",
  "case_id": null,
  "mode": "professional",
  "original_filename": "receipt_photo.jpg",
  "declared_extension": ".jpg",
  "detected_mime": "image/jpeg",
  "evidence_type": "image",
  "file_size_bytes": 245120,
  "sha256": "<64-char-hex-digest>",
  "integrity_status": "matched_at_ingest",
  "authenticity_label": "not_analyzed",
  "upload_status": "registered",
  "matching_evidence_ids": [],
  "notes": "Submitted for review",
  "last_verified_at": null,
  "ingested_at": "2026-12-24T14:05:00Z",
  "fingerprint_explanation": "A SHA-256 fingerprint is a unique 64-character summary calculated from the exact bytes of the uploaded file...",
  "integrity_scope_note": "Matches are relative to the SHA-256 hash recorded at intake...",
  "truthfulness_note": "Automated file forensics cannot determine whether the real-world claim associated with this file is true. Corroboration with external sources and human judgment are required."
}
```

#### `GET /evidence`
List evidence items (paginated). Implemented query params: `mode`, `evidence_type`, `sha256`, `q` (filename search), `limit`, `offset`.

#### `GET /evidence/{evidence_id}`
Get full Evidence DNA summary plus the **three clearly separated pillar blocks** (`integrity`, `authenticity_signals`, `truthfulness`), `fingerprint_explanation`, and `matching_evidence_ids`. Never exposes `vault_path` or local paths.

**Response `200 OK`:**
```json
{
  "id": "e1f2c3d4-0000-4000-8000-000000000010",
  "case_id": null,
  "mode": "public",
  "original_filename": "receipt_photo.jpg",
  "declared_extension": ".jpg",
  "detected_mime": "image/jpeg",
  "evidence_type": "image",
  "file_size_bytes": 245120,
  "sha256": "<64-char-hex-digest>",
  "integrity_status": "verified_match",
  "authenticity_label": "not_analyzed",
  "notes": "",
  "last_verified_at": "2026-12-24T14:06:00Z",
  "ingested_at": "2026-12-24T14:05:00Z",
  "fingerprint_explanation": "...",
  "matching_evidence_ids": [],
  "pillars": {
    "integrity": {
      "status": "verified_match",
      "explanation": "The stored file bytes currently match the SHA-256 fingerprint recorded at intake.",
      "last_verified_at": "2026-12-24T14:06:00Z",
      "scope_note": "Matches are relative to the SHA-256 hash recorded at intake..."
    },
    "authenticity_signals": {
      "label": "not_analyzed",
      "explanation": "Forensic content and metadata analysis have not been run on this file yet (planned for Milestones 3–4). No authenticity conclusion is made."
    },
    "truthfulness": {
      "status": "not_determinable_by_file_analysis",
      "explanation": "Automated file forensics cannot determine whether the real-world claim associated with this file is true. Corroboration with external sources and human judgment are required."
    }
  }
}
```
> Notice there is **never** an `"is_fake": true/false` field or a `"fake_percentage"` field anywhere in this API.

#### `DELETE /evidence/{evidence_id}` *(Planned for later milestone)*
Not yet implemented in Milestone 2.

#### `POST /evidence/{evidence_id}/verify-integrity`
Re-computes SHA-256 from the actual bytes in `storage/vault/` and compares to the stored `sha256`, updating `integrity_status` and appending `INTEGRITY_VERIFIED` or `INTEGRITY_MISMATCH` to `evidence_events`. Also detects missing/unreadable vault files cleanly and verifies the tamper-evident hash chain.

**Response `200 OK`:**
```json
{
  "evidence_id": "e1f2c3d4-0000-4000-8000-000000000010",
  "recorded_sha256": "<64-char-hex-digest>",
  "current_sha256": "<64-char-hex-digest>",
  "matches": true,
  "integrity_status": "verified_match",
  "dna_chain_valid": true,
  "verified_at": "2026-12-24T14:06:00Z",
  "message": "Integrity verified: stored file bytes match the SHA-256 fingerprint recorded at intake. This does not prove authenticity or truthfulness.",
  "scope_note": "Matches are relative to the SHA-256 hash recorded at intake..."
}
```

#### `GET /evidence/{evidence_id}/dna/events`
Returns `{ evidence_id, chain_valid, limitation_note, items }` — chronological append-only Evidence DNA custody timeline plus whether the **tamper-evident** (not tamper-proof) hash chain verifies cleanly.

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

### 3.4 Reality Check — Image & PDF Forensics *(Implemented in Milestones 3–4)*

#### `POST /evidence/{evidence_id}/analyze?mode=public|professional`
Runs `ImageAnalyzer` (for `image`) or `PdfAnalyzer` (for `pdf`) on a registered evidence item.

**Pre-checks & guarantees:**
- Returns `404 EVIDENCE_NOT_FOUND` if the evidence ID does not exist.
- Returns `415 UNSUPPORTED_EVIDENCE_TYPE` for unsupported types (e.g., `video` / `audio`).
- **Verifies SHA-256 integrity of the stored vault file BEFORE analysis** (returns `409 INTEGRITY_MISMATCH` and logs `INTEGRITY_MISMATCH` if altered or missing).
- Never modifies original vault bytes; saves derived JPEG ELA PNGs and PDF page preview PNGs (first 10 pages max, 144 DPI) under UUID filenames in `storage/artifacts/`.
- Appends an `ANALYZED` event to `evidence_events` (tamper-evident hash chain).

**Optional Request Body:**
```json
{
  "force_rerun": false
}
```
*(When `force_rerun` is `false` and a completed run already exists, returns the latest completed analysis without duplicating rows.)*

**Response `200 OK`:** Returns `EvidenceAnalysisResponse` (`ImageAnalysisResponse` alias) containing:
- `evidence_type` (`image` | `pdf`), `run`, `integrity_status`, `authenticity_label`, `summary_public`, `summary_technical`, `limitations_note`
- Image fields: `image_properties`, `exif_metadata`, `phash`, `phash_note`
- PDF fields: `pdf_metadata` (`author`, `title`, `creator`, `producer`, `creationDate`, `modDate`, etc.), `pdf_structure` (`page_count`, `pages_inspected`, `page_dimensions`, `rotations`, `font_count`, `total_text_chars`, `embedded_image_objects`, `eof_markers_count`, `signature_detected`, etc.)
- `artifacts` (`ela_heatmap` for JPEG images; `pdf_page_thumb` with `page_number` for PDFs; `is_derived: true`, `/api/v1/artifacts/{id}`)
- `findings` (each with `id`, `finding_code`, `rule_id`, `test_name`, `status` [`pass|warning|inconclusive|error`], `title`, `observation`, `explanation`, `benign_explanation`, `limitations`, `artifact_id`, `artifact_url`, `technical_details`)
- `metadata_entries` (populated in `mode=professional`; empty `[]` in `mode=public`)

#### `GET /evidence/{evidence_id}/analysis?mode=public|professional`
Retrieves the latest stored `ImageAnalysisResponse` for the evidence item (`404 ANALYSIS_NOT_FOUND` if not yet analyzed).

#### `GET /artifacts/{artifact_id}`
Serves a derived artifact image safely (`image/png`, `X-Content-Type-Options: nosniff`, `X-Artifact-Type: derived-visualization`). Never serves original evidence or exposes local filesystem paths.

#### Planned for Later Milestones *(Not Yet Implemented)*
- `GET /evidence/{evidence_id}/analysis-runs`, `GET /evidence/{evidence_id}/findings`, `GET /evidence/{evidence_id}/metadata`, `GET /evidence/{evidence_id}/artifacts` (granular endpoints if needed in later milestones).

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
