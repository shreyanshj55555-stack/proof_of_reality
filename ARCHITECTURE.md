# ARCHITECTURE.md — PROOF OF REALITY

This document explains **how PROOF OF REALITY is designed**, **where every file will live**, **how data is stored**, **how we keep it safe**, and **why each decision was made** — written in plain language for a solo beginner developer.

---

## 1. Design Principles

1. **Modular Monolith (Not Microservices):** One backend app and one frontend app, cleanly organized into folders by responsibility. Microservices add massive setup overhead with zero benefit for a local MVP.
2. **Local-First & Zero Cloud Cost:** Everything runs on `127.0.0.1` using SQLite, local folders, and open-source Python tools. No API keys, no hidden uploads, no internet needed at runtime.
3. **Protected Original Evidence (Not Absolute Immutability):** Once a file is uploaded, it is hashed immediately, copied into an isolated vault folder, and marked read-only as a protective measure. Read-only permissions help prevent accidental edits, **not** absolute immutability (a local administrator with filesystem access can change permissions or alter files). Whenever evidence is accessed for analysis or reporting, its SHA-256 hash will be recalculated and mismatches flagged.
4. **Grounded Explanations Only:** Every finding and every Forensic Copilot answer must trace back to real data stored in SQLite. No guessed verdicts, no invented percentages.
5. **Pluggable Analyzers:** Images and PDFs ship first. Video and audio analyzers will later drop into the same `analyzers/` folder without rewriting the API or database.
6. **Optional ExifTool:** Deep metadata extraction via ExifTool is optional. When ExifTool is unavailable, the app still works using Pillow and PyMuPDF, and `/api/v1/health` reports ExifTool availability accurately.

---

## 2. High-Level System Diagram

```mermaid
flowchart LR
    User["User (Public or Pro Mode)"] --> UI["React + Vite + TS + Tailwind<br/>(127.0.0.1:5173)"]
    UI -->|"REST JSON / Multipart<br/>/api/v1/*"| API["FastAPI Backend<br/>(127.0.0.1:8000)"]

    API --> DNA["Evidence DNA Service<br/>(hashlib SHA-256 + Event Log)"]
    API --> RC["Reality Check Orchestrator"]
    API --> TT["Truth Trail Service<br/>(Evidence Relationships)"]
    API --> CP["Forensic Copilot<br/>(Tier 1 Grounded Engine)"]
    API --> RP["Trust Report Service<br/>(ReportLab PDF)"]

    RC --> IMG["Image Analyzer<br/>(Pillow + OpenCV + ExifTool)"]
    RC --> PDF["PDF Analyzer<br/>(PyMuPDF + ExifTool)"]
    RC -.->|"Future"| VID["Video / Audio Analyzers"]

    DNA --> DB[("SQLite Database<br/>(metadata, findings, events, links)")]
    RC --> DB
    TT --> DB
    CP --> DB
    RP --> DB

    DNA --> Vault["Local Storage: vault/<br/>(Read-Only Originals)"]
    RC --> Derived["Local Storage: artifacts/<br/>(Previews, ELA Heatmaps, Thumbnails)"]
    RP --> Reports["Local Storage: reports/<br/>(Generated PDFs)"]
```

**In plain words:**  
The React browser UI talks only to FastAPI. FastAPI routes requests to focused Python services. Those services store structured facts in one SQLite database file and keep actual files cleanly separated into three local folders (`vault/`, `artifacts/`, `reports/`).

---

## 3. Proposed Folder Structure

Every folder has one clear job so you always know where to look:

```text
proof_of_reality/
├── README.md                  # Project overview & pillars
├── PROJECT_PLAN.md            # Scope, milestones, risks
├── ARCHITECTURE.md            # This file
├── API_CONTRACT.md            # REST endpoint specs & JSON examples
├── .gitignore                 # Ignore venv, node_modules, local storage, DB
│
├── backend/
│   ├── requirements.txt       # Pinned Python dependencies
│   ├── app/
│   │   ├── main.py            # FastAPI app startup, CORS, routers, /health
│   │   ├── config.py          # Central paths, size limits, tool locations
│   │   ├── db/
│   │   │   ├── database.py    # SQLite connection helper (WAL, foreign keys)
│   │   │   ├── schema.sql     # Full database table definitions
│   │   │   └── init_db.py     # Safe table creation on startup
│   │   ├── schemas/           # Pydantic request/response models (API validation)
│   │   │   ├── common.py      # Enums, error envelope, pagination
│   │   │   ├── case.py
│   │   │   ├── evidence.py
│   │   │   ├── analysis.py
│   │   │   ├── truth_trail.py
│   │   │   ├── copilot.py
│   │   │   └── report.py
│   │   ├── api/               # Thin HTTP route handlers (no heavy logic here)
│   │   │   ├── health.py
│   │   │   ├── cases.py
│   │   │   ├── evidence.py
│   │   │   ├── analysis.py
│   │   │   ├── truth_trail.py
│   │   │   ├── copilot.py
│   │   │   └── reports.py
│   │   ├── services/          # Business logic & orchestration
│   │   │   ├── storage_service.py     # Safe UUID paths, read-only vault writes
│   │   │   ├── dna_service.py         # SHA-256 hashing & hash-chained event log
│   │   │   ├── analysis_service.py    # Runs analyzers & saves findings
│   │   │   ├── truth_trail_service.py # Duplicate/similarity suggestions & link CRUD
│   │   │   ├── copilot_service.py     # Tier 1 deterministic grounded Q&A
│   │   │   └── report_service.py      # Builds report data & calls ReportLab
│   │   ├── analyzers/         # Pluggable forensic inspection modules
│   │   │   ├── base.py                # Shared BaseAnalyzer interface & result types
│   │   │   ├── file_type.py           # Magic-byte detection (safe type check)
│   │   │   ├── exiftool_runner.py     # Safe subprocess wrapper (shell=False)
│   │   │   ├── image_analyzer.py      # Pillow + OpenCV + ExifTool checks
│   │   │   └── pdf_analyzer.py        # PyMuPDF + ExifTool checks
│   │   └── reports/           # ReportLab PDF builders
│   │       ├── public_template.py     # 1–2 page plain-language PDF
│   │       └── pro_template.py        # Full forensic report PDF
│   └── tests/                 # pytest tests using small synthetic files
│       ├── conftest.py
│       ├── test_dna.py
│       ├── test_image_analyzer.py
│       ├── test_pdf_analyzer.py
│       ├── test_truth_trail.py
│       ├── test_copilot.py
│       └── test_api.py
│
├── frontend/
│   ├── package.json
│   ├── index.html
│   ├── vite.config.ts
│   ├── tsconfig.json
│   └── src/
│       ├── main.tsx
│       ├── App.tsx                    # Routing & global Mode context
│       ├── index.css                  # Tailwind CSS entry & base styles
│       ├── types/
│       │   └── api.ts                 # TypeScript types matching API_CONTRACT.md
│       ├── api/
│       │   └── client.ts              # Clean fetch wrapper for /api/v1/*
│       ├── components/                # Reusable UI pieces
│       │   ├── ModeToggle.tsx         # Public <-> Professional switch
│       │   ├── PillarStatusCards.tsx  # Separate Integrity / Authenticity / Truthfulness
│       │   ├── EvidenceUploader.tsx
│       │   ├── FindingCard.tsx        # Shows finding + benign note + limitation
│       │   ├── DnaTimeline.tsx
│       │   └── TruthTrailList.tsx     # Graph/list view of evidence links
│       └── pages/
│           ├── HomePage.tsx           # Quick upload (Public) or Dashboard (Pro)
│           ├── CasesPage.tsx          # Pro mode case list
│           ├── EvidenceDetailPage.tsx # Reality Check, DNA, Artifacts, Copilot
│           ├── TruthTrailPage.tsx     # Relationship explorer
│           └── ReportsPage.tsx        # Generated Trust Reports list/download
│
└── storage/                   # Created locally at runtime (GITIGNORED!)
    ├── proof_of_reality.db    # SQLite database file
    ├── vault/                 # Immutable uploaded originals (<uuid>.<ext>)
    ├── artifacts/             # Generated PNG previews, ELA maps, thumbnails
    └── reports/               # Generated Trust Report PDFs
```

> **Why keep `storage/` gitignored?** Evidence files, generated reports, and your local database must never be accidentally committed to Git.

---

## 4. Core Modules Explained

### 4.1 Evidence DNA (Fingerprinting & Custody History)
- **SHA-256 Hashing:** Files are read in **64 KB chunks** using Python's built-in `hashlib.sha256()`, so even large files won't eat all RAM.
- **Protected Vault Storage:** Saved under `storage/vault/<uuid>.<safe_ext>`. Original filename is stored *only* in SQLite (sanitized for display), never used as a disk path. File permissions are set read-only after ingestion as a **protective measure** (not absolute immutability — a local OS administrator can override file permissions).
- **Re-Verification on Access:** Whenever evidence is accessed for **analysis** or **report generation**, the backend will recalculate its SHA-256 hash, compare it against the recorded intake hash, log the result, and clearly flag any mismatch.
- **Duplicate Check:** Immediately queries SQLite for any existing evidence with the exact same `sha256`. Duplicates are still recorded separately (for case organization) and surfaced as a suggested `SAME_HASH_DUPLICATE` link in Truth Trail.
- **Tamper-Evident Event Log (Not Tamper-Proof):** Every action (`INGESTED`, `ANALYZED`, `INTEGRITY_VERIFIED`, `INTEGRITY_MISMATCH`, `ANALYST_NOTE`, `REPORT_GENERATED`, `LINK_ADDED`) appends a row to `evidence_events`. Each row hashes its own fields **plus** `prev_event_hash` (a lightweight local hash chain). If a single row is modified without recomputing subsequent hashes, verification detects the broken chain.
- **Important Limitations (Honesty Note):**
  - This audit log is **tamper-evident, not tamper-proof**: a local administrator with direct access to the SQLite database and vault files could alter records and recompute the entire hash chain.
  - This system does **not** provide a legally guaranteed chain of custody, and it cannot prove what happened to a file before it was uploaded.

### 4.2 Reality Check (Forensic Analysis)
Both Image and PDF analyzers implement one shared Python interface (`BaseAnalyzer.analyze(evidence_path) -> AnalysisResult`), returning:
- Extracted metadata entries (normalized key/value pairs)
- Structured **Findings** (never a binary "fake" label)
- Optional derived artifact paths (preview PNG, ELA PNG, PDF page thumbnails)
- Tool versions used (so results are reproducible)

#### Image Analyzer (Pillow + OpenCV + NumPy; Optional ExifTool Later)
| Check | Tool | Status | What It Looks For | Honest Caveat Recorded With Finding |
| :--- | :--- | :--- | :--- | :--- |
| Image properties & encoding | Pillow | Implemented (M3) | Dimensions, aspect ratio, format, color mode, file size, DPI/compression/ICC size | Cropping, resizing, screenshots, and exports change dimensions/format innocently. |
| Embedded EXIF metadata | Pillow (`getexif` + ExifIFD) | Implemented (M3) | Camera make/model, capture dates, orientation, software, other tags | **Missing metadata is normal** on social media / chat apps (`IMG_EXIF_MISSING` is informational `inconclusive`, never fake). |
| Timestamp consistency | Python + Pillow EXIF | Implemented (M3) | `DateTime` earlier than `DateTimeOriginal` | Wrong device clocks and timezone conversions can trigger this innocently. |
| Perceptual hash (`pHash`) | OpenCV + NumPy | Implemented (M3) | 64-bit DCT perceptual hash + Hamming distance helper for future Truth Trail | **NOT a cryptographic fingerprint**; estimates visual similarity only, cannot detect subtle edits or prove authenticity. |
| Error Level Analysis (ELA) | Pillow + NumPy | Implemented (M3, JPEG only) | Re-saves JPEG at quality 90 and writes derived difference PNG (`storage/artifacts/<uuid>.png`) | **Heavily affected by JPEG save history, text overlays, edges, and resizing.** Skipped on non-JPEG formats; investigative visualization only. |

#### PDF Analyzer (PyMuPDF; Optional ExifTool Later)
| Check | Tool | Status | What It Looks For | Honest Caveat Recorded With Finding |
| :--- | :--- | :--- | :--- | :--- |
| PDF header, encryption & parsing | PyMuPDF | Implemented (M4) | Valid PDF structure, password-protected (`needs_pass`) handled safely without cracking | Encrypted PDFs return `inconclusive` (`partial` run) cleanly. |
| Document metadata & dates | PyMuPDF (`doc.metadata`) | Implemented (M4) | Author, title, creator, producer, creationDate, modDate, date ordering | Metadata does NOT provide a complete edit history; editing software tags never prove a PDF is fake. |
| Document structure & page inventory | PyMuPDF | Implemented (M4) | Page count, dimensions, rotations, font list, text chars, embedded image objects | Bounded by `MAX_PDF_PAGES_PROCESSED` (200) and timeout (30s). |
| Incremental updates (`%%EOF`) | Raw byte scan | Implemented (M4) | Counts `%%EOF` markers indicating appended saves | Forms, annotations, and signatures legitimately append incremental updates. |
| Embedded files & active actions | PyMuPDF (`embfile_names`, bounded xref scan) | Implemented (M4) | Attachments, `/JS` / `/JavaScript`, `/OpenAction` / `/AA`, `/Launch`, `/RichMedia`, external URIs | Interactive forms and e-invoices legitimately use scripts or attachments; never executed. |
| Digital signatures | PyMuPDF (`get_sigflags`, widgets, xref) | Implemented (M4) | Presence of signature fields | **Presence vs cryptographic validity strictly separated** (`cryptographic_verified: false`, `inconclusive`). |
| Preview thumbnails | PyMuPDF (`get_pixmap`) | Implemented (M4) | Renders first 10 pages max at 144 DPI as PNGs in `storage/artifacts/` | Derived previews only; safe viewing without running active PDF content. |

#### Assessment Labels (Instead of a "Fake %" Score)
Every evidence item displays **three separate blocks**:
1. **`integrity`**: `MATCH` | `MISMATCH` | `NOT_YET_REVERIFIED` (purely SHA-256 math)
2. **`authenticity_signals`**:
   - `NO_TECHNICAL_ANOMALIES_OBSERVED` — Checks ran cleanly with no unusual technical signals. *(Still does NOT guarantee real-world truthfulness!)*
   - `INFORMATIONAL_NOTES_ONLY` — Normal real-world notes (e.g., stripped EXIF, PDF created via browser).
   - `REVIEW_RECOMMENDED` — One or more notable technical signals merit human review (e.g., timestamp contradiction, multiple PDF revisions, active JS, strong format mismatch).
   - `INCONCLUSIVE` — File could not be fully parsed or lacked usable data for certain checks.
3. **`truthfulness`**: Always carries the fixed honest statement:
   > *"Automated file forensics cannot determine whether the real-world claim associated with this file is true. Corroboration with external sources and human judgment are required."*

### 4.3 Truth Trail (Evidence Relationships)
Truth Trail models how pieces of evidence relate inside a case (or across the whole local workspace).

**Relationship Types:**
- `SAME_HASH_DUPLICATE` — Identical SHA-256 fingerprint (auto-suggested, mathematically exact).
- `METADATA_SIMILAR` — Matching device model, author, software, or close timestamps (auto-suggested; weak clue by itself, requires review).
- `DERIVED_FROM` — e.g., an image cropped or exported from another evidence item (manual link).
- `REFERENCES` — e.g., a PDF mentioning another document or image (manual link).
- `CORROBORATES` — Analyst judges two items support the same claim (manual link).
- `CONTRADICTS` — Analyst judges two items conflict with each other (manual link).
- `RELATED_MANUAL` — General investigator link with written note.

**Key safeguard:** Auto-discovered links always start as `status = "suggested"`. An investigator explicitly clicks **Confirm** or **Reject** with a short reason so automated hints never silently become accepted facts.

### 4.4 Forensic Copilot (100% Local, Grounded Only)
Because we cannot use paid API keys or cloud AI, and because **hallucinations are dangerous in forensics**, Copilot uses a smart **two-tier roadmap**:

- **Tier 1 (MVP — Deterministic, Template-Based Grounded Explainer):**
  - Uses explicit rules and templates to recognize common question intents (e.g., *"Why was this flagged?"*, *"Is this fake?"*, *"What does missing metadata mean?"*, *"What changed?"*, *"Summarize for a non-technical reader"*, *"Show related evidence"*, *"What are the limitations?"*).
  - Reads **only** actual stored rows from `evidence_items`, `findings`, `evidence_events`, `metadata_entries`, and `truth_trail_links`.
  - Attaches exact finding IDs/codes (`[F-001]`, `[DNA-2]`) to every claim it makes.
  - If the user asks something the tools did **not** analyze (e.g., *"Who actually took this photo?"* or *"Is this news story true?"*), Copilot refuses and replies honestly:
    > *"I cannot answer that from the current forensic findings. Automated local analysis did not establish real-world identity or truthfulness."*
  - Works on **every laptop**, runs instantly in milliseconds, and requires **zero cost** or external APIs. *(Note: deterministic templates greatly reduce invented claims, though we do **not** claim the system is guaranteed to be completely error-free or hallucination-proof — templates, intent matching, and underlying detectors can still have bugs or blind spots.)*
- **Tier 2 (Optional Future Upgrade — Local LLM via Ollama / llama.cpp):**
  - Users with a strong local PC can optionally enable a local open-weight model later.
  - Even then, the prompt strictly feeds serialized JSON findings and a verifier rejects/flags answers containing finding IDs that do not exist.
  - Tier 1 remains the reliable fallback so the app never depends on an LLM being installed.

### 4.5 Trust Report (ReportLab PDF)
Generates a clean downloadable PDF saved in `storage/reports/` and records its own SHA-256 hash in the `reports` table.
- **Public Summary Report (1–2 pages):** Plain-language overview, thumbnail preview, the 3 separate pillars (Integrity / Authenticity / Truthfulness), top findings with "What else could explain this?", SHA-256 fingerprint, and honest disclaimer.
- **Professional Forensic Report (multi-page):** Case & evidence DNA table, tool versions used, full chain-of-custody event timeline (with chain verification status), complete findings table (severity, confidence, technical JSON summary, benign explanation, limitation), key metadata appendix, embedded ELA/page thumbnail artifacts, Truth Trail links table, methodology notes, and report SHA-256.

---

## 5. SQLite Database Schema

SQLite is configured with:
- `PRAGMA foreign_keys = ON;` (protects links between tables)
- `PRAGMA journal_mode = WAL;` (better read/write safety)
- `PRAGMA busy_timeout = 5000;` (avoids quick lock errors)

### Entity Relationship Diagram

```mermaid
erDiagram
    CASES ||--o{ EVIDENCE_ITEMS : contains
    EVIDENCE_ITEMS ||--o{ EVIDENCE_EVENTS : "has custody log"
    EVIDENCE_ITEMS ||--o{ ANALYSIS_RUNS : "analyzed by"
    ANALYSIS_RUNS ||--o{ FINDINGS : produces
    EVIDENCE_ITEMS ||--o{ FINDINGS : "has findings"
    EVIDENCE_ITEMS ||--o{ METADATA_ENTRIES : "has metadata"
    EVIDENCE_ITEMS ||--o{ DERIVED_ARTIFACTS : "generates"
    EVIDENCE_ITEMS ||--o{ TRUTH_TRAIL_LINKS : "source / target"
    EVIDENCE_ITEMS ||--o{ REPORTS : "subject of"
    CASES ||--o{ REPORTS : "case report"
    EVIDENCE_ITEMS ||--o{ COPILOT_MESSAGES : "discussed in"
    CASES ||--o{ COPILOT_MESSAGES : "discussed in"
```

### Core SQL Schema (`backend/app/db/schema.sql`)

```sql
CREATE TABLE IF NOT EXISTS cases (
    id              TEXT PRIMARY KEY,              -- UUID v4
    title           TEXT NOT NULL,
    description     TEXT DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'open'   -- open | archived
        CHECK (status IN ('open', 'archived')),
    created_at      TEXT NOT NULL,                 -- ISO 8601 UTC
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_items (
    id                  TEXT PRIMARY KEY,          -- UUID v4
    case_id             TEXT REFERENCES cases(id) ON DELETE SET NULL,
    mode                TEXT NOT NULL              -- public | professional
        CHECK (mode IN ('public', 'professional')),
    original_filename   TEXT NOT NULL,             -- sanitized display name only
    declared_extension  TEXT NOT NULL,
    detected_mime       TEXT NOT NULL,
    evidence_type       TEXT NOT NULL              -- image | pdf | video | audio
        CHECK (evidence_type IN ('image', 'pdf', 'video', 'audio')),
    file_size_bytes     INTEGER NOT NULL,
    sha256              TEXT NOT NULL,             -- 64-char lowercase hex
    vault_path          TEXT NOT NULL UNIQUE,      -- relative path inside storage/vault/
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

-- Append-only Evidence DNA / Chain-of-Custody Log (locally hash-chained)
CREATE TABLE IF NOT EXISTS evidence_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_id     TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    event_type      TEXT NOT NULL,                 -- INGESTED | ANALYZED | INTEGRITY_VERIFIED | INTEGRITY_MISMATCH | ANALYST_NOTE | LINK_ADDED | REPORT_GENERATED
    actor           TEXT NOT NULL DEFAULT 'local_user',
    summary         TEXT NOT NULL,
    details_json    TEXT NOT NULL DEFAULT '{}',
    prev_event_hash TEXT,                          -- NULL only for first event of an evidence item
    event_hash      TEXT NOT NULL,                 -- SHA-256 of canonical row fields + prev_event_hash
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_evidence ON evidence_events(evidence_id, id);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id                  TEXT PRIMARY KEY,          -- UUID v4
    evidence_id         TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analyzer_name       TEXT NOT NULL,             -- image_analyzer | pdf_analyzer
    analyzer_version    TEXT NOT NULL,             -- e.g., 0.1.0
    status              TEXT NOT NULL              -- running | completed | partial | failed
        CHECK (status IN ('running', 'completed', 'partial', 'failed')),
    tool_versions_json  TEXT NOT NULL DEFAULT '{}',
    error_message       TEXT,
    started_at          TEXT NOT NULL,
    completed_at        TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_evidence ON analysis_runs(evidence_id);

CREATE TABLE IF NOT EXISTS findings (
    id                      TEXT PRIMARY KEY,      -- UUID v4
    evidence_id             TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analysis_run_id         TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    finding_code            TEXT NOT NULL,         -- e.g., F-001 (unique per evidence item)
    rule_id                 TEXT NOT NULL,         -- e.g., IMG_EXIF_MISSING, PDF_INCREMENTAL_UPDATES
    category                TEXT NOT NULL
        CHECK (category IN ('integrity', 'metadata', 'structure', 'visual_anomaly', 'security_risk')),
    severity                TEXT NOT NULL
        CHECK (severity IN ('info', 'low', 'medium', 'high')),
    confidence              TEXT NOT NULL
        CHECK (confidence IN ('low', 'medium', 'high')),
    title_public            TEXT NOT NULL,         -- plain-language headline
    title_technical         TEXT NOT NULL,         -- investigator headline
    summary_public          TEXT NOT NULL,
    summary_technical       TEXT NOT NULL,
    benign_explanation      TEXT NOT NULL,         -- REQUIRED: non-malicious explanation
    limitations             TEXT NOT NULL,         -- REQUIRED: what this check cannot prove
    technical_details_json  TEXT NOT NULL DEFAULT '{}',
    created_at              TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_findings_evidence ON findings(evidence_id);
CREATE INDEX IF NOT EXISTS idx_findings_severity ON findings(severity);

CREATE TABLE IF NOT EXISTS metadata_entries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_id     TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    source_tool     TEXT NOT NULL,                 -- exiftool | pymupdf | pillow
    group_name      TEXT NOT NULL DEFAULT 'general',
    key_name        TEXT NOT NULL,
    value_text      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_metadata_evidence ON metadata_entries(evidence_id);
CREATE INDEX IF NOT EXISTS idx_metadata_key_val ON metadata_entries(key_name, value_text);

CREATE TABLE IF NOT EXISTS derived_artifacts (
    id              TEXT PRIMARY KEY,              -- UUID v4
    evidence_id     TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    artifact_type   TEXT NOT NULL,                 -- preview_png | ela_heatmap | pdf_page_thumb
    page_number     INTEGER,                       -- populated for PDF thumbnails
    file_path       TEXT NOT NULL UNIQUE,          -- relative path inside storage/artifacts/
    mime_type       TEXT NOT NULL DEFAULT 'image/png',
    caption         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_artifacts_evidence ON derived_artifacts(evidence_id);

CREATE TABLE IF NOT EXISTS truth_trail_links (
    id                  TEXT PRIMARY KEY,          -- UUID v4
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
    origin              TEXT NOT NULL              -- auto | manual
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
    id              TEXT PRIMARY KEY,              -- UUID v4
    case_id         TEXT REFERENCES cases(id) ON DELETE SET NULL,
    evidence_id     TEXT REFERENCES evidence_items(id) ON DELETE SET NULL,
    report_type     TEXT NOT NULL
        CHECK (report_type IN ('public_summary', 'professional_forensic')),
    file_path       TEXT NOT NULL UNIQUE,          -- relative path inside storage/reports/
    report_sha256   TEXT NOT NULL,
    generated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_messages (
    id              TEXT PRIMARY KEY,              -- UUID v4
    case_id         TEXT REFERENCES cases(id) ON DELETE SET NULL,
    evidence_id     TEXT REFERENCES evidence_items(id) ON DELETE SET NULL,
    mode            TEXT NOT NULL CHECK (mode IN ('public', 'professional')),
    question        TEXT NOT NULL,
    answer          TEXT NOT NULL,
    grounding_status TEXT NOT NULL                 -- grounded | partial | insufficient_evidence
        CHECK (grounding_status IN ('grounded', 'partial', 'insufficient_evidence')),
    citations_json  TEXT NOT NULL DEFAULT '[]',
    engine          TEXT NOT NULL DEFAULT 'deterministic_v1',
    created_at      TEXT NOT NULL
);
```

Notice one super helpful design detail in the `findings` table: **`benign_explanation` and `limitations` are `NOT NULL`**. That forces our code at the database level to never store an alarming finding without also explaining harmless alternatives and what the check *cannot* prove!

---

## 6. Security Model (Practical & Beginner-Friendly)

Even for a local app, forensic tools process **untrusted files** (potentially malformed PDFs, decompression bombs, or sneaky filenames). Here is our defense-in-depth plan:

| Threat | How We Prevent It |
| :--- | :--- |
| **Network exposure** | FastAPI & Vite bind to `127.0.0.1` only (never `0.0.0.0` by default). Strict CORS allows only the local Vite origin. |
| **Path traversal** (`../../evil.py`) | Uploaded filenames are **never** used on disk. Files are stored under `<uuid>.<allowlisted_ext>` inside `storage/vault/`, with `Path.resolve()` containment checks. |
| **Fake file extensions** (`malware.exe` renamed `.jpg`) | Allowlisted extensions **plus** magic-byte header verification **plus** parser verification (Pillow / PyMuPDF). Anything else is rejected cleanly (`415 Unsupported Media Type`). |
| **Command injection via ExifTool** | ExifTool is always called with a Python list: `subprocess.run([exiftool, "-json", "-n", "--", safe_path], shell=False, timeout=20)`. Never `shell=True`, never string concatenation. |
| **Image decompression bombs & oversized files** | Enforce 25 MB upload limit **and** strict Pillow decoded pixel limit (`MAX_IMAGE_PIXELS`, configurable via `.env`). |
| **Malicious PDFs / resource exhaustion** | Enforce 50 MB upload limit, maximum total PDF page processing limit, first 10 pages for thumbnail rendering, max thumbnail DPI/dimension, and processing timeout. Inspect statically with PyMuPDF; never execute active content. |
| **XSS & HTML injection** | React auto-escapes all metadata/filenames (no `dangerouslySetInnerHTML`). PDF text and ExifTool strings are treated purely as untrusted text. |
| **SQL injection** | Parameterized `?` SQL queries everywhere. Never build SQL with f-strings. |
| **Unsafe downloads** | Downloads serve with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`. |
| **Evidence tampering post-ingest** | Read-only file permissions (protective measure, not absolute immutability); SHA-256 recalculated on access for analysis/reporting with mismatches flagged; `evidence_events` uses a **tamper-evident** (not tamper-proof) hash chain. A local admin with DB + file access could still alter records and recompute the chain; this is **not** a legally guaranteed chain of custody. |
| **Privacy leaks** | Zero external network calls, zero analytics, zero cloud APIs. Full delete endpoint removes DB rows + vault file + artifacts + reports. |

**Auth scope for MVP:** Because PROOF OF REALITY runs strictly on your own local machine (`127.0.0.1`), user login/passwords are deferred to keep MVP complexity low. If multi-user or LAN hosting is ever needed later, authentication + RBAC + PostgreSQL should be added first.

---

## 7. Architectural Decision Records (ADRs)

| # | Decision | Why We Chose It | Alternative Rejected & Why |
| :--- | :--- | :--- | :--- |
| **ADR-1** | **Modular Monolith** (1 FastAPI + 1 React app) | Easy for a solo developer to run, debug, and understand. | Microservices / Docker Swarm — huge setup cost, unnecessary locally. |
| **ADR-2** | **SQLite first** | Zero install, one portable file, handles local forensic workloads easily. | PostgreSQL — adds DB server administration too early. Can migrate later via clean service layer. |
| **ADR-3** | **Deterministic Template-Based Copilot (Tier 1) before Local LLM** | Uses only stored findings, cites IDs, refuses unsupported questions, runs on any laptop, 100% free & offline. Not claimed to be completely error-free or hallucination-proof. | Cloud LLMs (paid API, privacy risk) or mandatory local LLM (slow, high RAM/GPU requirements, higher risk of ungrounded text). |
| **ADR-4** | **Structured Findings + Honest Labels (No "Fake %")** | Scientifically defensible, avoids false accusations, clear for courts/journalists/public. | Single opaque 0–100 score — misleading and hides uncertainty. |
| **ADR-5** | **ExifTool via safe `subprocess` list** | Far broader and more accurate metadata coverage than pure-Python EXIF libraries. | Pure-Python EXIF only — misses XMP, IPTC, ICC, PDF tags, and vendor notes. |
| **ADR-6** | **ReportLab for PDF generation** | Pure Python, reliable cross-platform install on Windows with zero headless browser setup. | WeasyPrint / Puppeteer — requires GTK or Chromium binaries, common Windows beginner pain point. |
| **ADR-7** | **Public & Pro Modes share one backend** | One source of truth for facts; only presentation depth changes (`title_public` vs `title_technical`). | Separate backends — duplicates code and risks contradictory answers. |
| **ADR-8** | **Pluggable `BaseAnalyzer` interface** | Makes Video & Audio future additions isolated and low-risk. | Hardcoded image/PDF logic directly inside API routes — messy to extend. |

---

## 8. Future Extensibility (Video & Audio)

When we add **Video** and **Audio** later:
- `evidence_type` already allows `'video'` and `'audio'` in the SQLite `CHECK` constraint.
- Add `video_analyzer.py` and `audio_analyzer.py` implementing `BaseAnalyzer` (using FFmpeg/ffprobe for container metadata, streams, frame extraction, and audio spectrogram artifacts).
- Existing **Evidence DNA**, **Truth Trail**, **Forensic Copilot**, **Trust Report**, and **API paths** automatically work with the new evidence types with minimal changes.
