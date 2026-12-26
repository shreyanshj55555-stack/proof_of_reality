# PROJECT_PLAN.md — PROOF OF REALITY

This plan breaks **PROOF OF REALITY** into small, safe, beginner-friendly milestones.  
Golden rule: **Finish one thin working slice, run it, test it honestly, then move to the next.**

---

## 1. MVP Scope (What We Are Building First)

### In-Scope for MVP
- **Two UI Modes:** Public Verification Mode (simple) & Professional Investigation Mode (detailed), toggleable at any time.
- **Evidence Types:** Images (`JPEG`, `PNG`, `WebP`, `TIFF`) and PDF documents (`.pdf`).
- **Evidence DNA:** Streaming SHA-256 hashing (`hashlib`), protected read-only vault storage (protective measure, not absolute immutability), duplicate hash detection, SHA-256 recalculation on access for analysis/reporting with mismatch flagging, and tamper-evident (not tamper-proof) hash-chained append-only event log. Does not claim legally guaranteed chain of custody.
- **Reality Check:**
  - *Images:* Magic-byte check, dimensions/format check, optional ExifTool metadata extraction (gracefully uses Pillow when ExifTool is absent), timestamp consistency checks, Error Level Analysis (ELA) heatmap artifact (with strong non-conclusive caveats), basic OpenCV sharpness/noise stats. Enforces 25 MB upload limit **and** decoded image pixel cap.
  - *PDFs:* Magic-byte check, PyMuPDF + optional ExifTool metadata, incremental update / revision count check (`%%EOF`), embedded images/fonts/forms inventory, active content/JS/URI/embedded-file notes, safe page thumbnail previews (first 10 pages). Enforces 50 MB upload limit **and** PDF processing resource limits.
  - *Honest reporting:* Always separate **Integrity**, **Authenticity Signals**, and **Truthfulness**. Always require `benign_explanation` and `limitations` on every finding.
- **Truth Trail (MVP level):** Auto-suggest exact SHA-256 duplicates and strong metadata matches; manual link creation; Confirm/Reject workflow; clean interactive list/node view in React.
- **Forensic Copilot (Tier 1 — Deterministic, Template-Based Grounded):** Local rule/template Q&A engine reading strictly from SQLite findings, metadata, DNA events, and Truth Trail links; cites exact finding codes (`F-001`); refuses unsupported questions. Not claimed to be guaranteed error-free or hallucination-proof.
- **Trust Report:** Two ReportLab PDF templates (`Public Summary` and `Professional Forensic`) with report SHA-256 checksums.
- **Honest Tests:** Real `pytest` tests using small synthetic files created locally during testing — no fabricated results.

### Explicitly Out-of-Scope for MVP (Save for Later!)
- Video and Audio analysis (reserved for post-MVP via `BaseAnalyzer`)
- Paid cloud APIs or cloud AI services (never required)
- Mandatory local LLM setup (Tier 2 Ollama integration is optional *after* Tier 1 works)
- Deep-learning deepfake detection models (heavy, error-prone, hard to explain honestly on CPU)
- User accounts, login/RBAC, multi-user team collaboration, PostgreSQL migration
- Reverse image search / web scraping / automated real-world fact-checking
- Docker/Kubernetes deployment (unnecessary for local beginner setup)

---

## 2. Incremental Milestone Plan

| Phase | Milestone | Complexity | Goal |
| :--- | :--- | :--- | :--- |
| **0** | Architecture & Planning | Small | Docs approved with clarifications (`README`, `PROJECT_PLAN`, `ARCHITECTURE`, `API_CONTRACT`). |
| **1** | Project Skeleton & Health Check *(Completed)* | Small | Runnable FastAPI backend + React/Vite/Tailwind frontend + SQLite initialized + tool check. |
| **2** | Evidence DNA (Upload, Vault, SHA-256) *(Completed)* | Medium | Secure file upload, magic bytes, protected vault storage, SHA-256, duplicate check, custody timeline. |
| **3** | Reality Check: Images *(Completed)* | Medium | Pillow properties/EXIF, 64-bit DCT pHash, JPEG ELA artifact, pre-analysis SHA-256 check, Public & Pro views. |
| **4** | Reality Check: PDFs *(Completed)* | Medium | PyMuPDF metadata, structure, fonts, revisions (`%%EOF`), attachments/JS, signature presence, 10-page thumbnails. |
| **5** | Trust Report (ReportLab PDF) | Small–Med | Public & Professional PDF exports with embedded previews and report SHA-256. |
| **6** | Truth Trail | Medium | Auto-discover duplicate/metadata links, manual links, Confirm/Reject UI, simple graph/list view. |
| **7** | Forensic Copilot (Tier 1 Grounded) | Medium | Local cited Q&A strictly grounded in DB findings + honest refusal on unknown questions. |
| **8** | Hardening, Tests & Polish | Medium | End-to-end tests, error handling polish, edge cases, updated README with *real* verified commands. |

---

### Milestone 1 — Project Skeleton & Health Check
- **What we build:**
  - `.gitignore` (ignores venv, `node_modules`, `storage/`)
  - `backend/` with virtual environment, `requirements.txt`, `config.py`, `database.py`, `schema.sql`, `main.py`, and `GET /api/v1/health` reporting real availability of ExifTool, Pillow, OpenCV, PyMuPDF, ReportLab.
  - `frontend/` with React + Vite + TypeScript + Tailwind CSS, clean layout shell, `ModeToggle` (Public vs Professional), and a small status indicator talking to `/health`.
- **What you will learn:** How a React frontend calls a FastAPI backend locally using CORS, and how SQLite initializes automatically.
- **Done when:**
  - Both servers start cleanly on `127.0.0.1`.
  - Browser shows "Backend connected" and real tool status (including whether ExifTool is installed).
  - SQLite file `storage/proof_of_reality.db` exists with all tables created.

### Milestone 2 — Evidence DNA (Upload, Vault, SHA-256 & Custody Log)
- **What we build:**
  - Safe file upload (`POST /evidence`), size limit, extension + magic-byte detection.
  - Streaming SHA-256 via `hashlib`, immutable read-only save to `storage/vault/<uuid>.<ext>`.
  - `GET /evidence`, `GET /evidence/{id}`, `POST /evidence/{id}/verify-integrity`, `GET/POST /evidence/{id}/dna/events`, `GET /evidence/{id}/download`, `DELETE /evidence/{id}`.
  - Basic `Cases` CRUD (`POST/GET/PATCH/DELETE /cases`) for Pro mode.
  - Frontend upload page + Evidence Detail shell displaying the **3 separate pillar cards** and custody timeline.
- **What you will learn:** Cryptographic hashing, safe file storage, append-only logs, and hash chaining.
- **Done when:**
  - Uploading an image or PDF produces a verified SHA-256 matching Windows `certutil -hashfile <file> SHA256`.
  - Uploading a renamed `.exe` or `.txt` pretending to be `.jpg` is rejected with `415`.
  - Uploading the same file twice flags the duplicate SHA-256 without overwriting the first copy.
  - Re-verifying integrity appends an `INTEGRITY_VERIFIED` event and confirms `dna_chain_valid: true`.

### Milestone 3 — Reality Check: Images
- **What we build:**
  - `analyzers/base.py`, `analyzers/exiftool_runner.py` (`shell=False`, timeout), `analyzers/image_analyzer.py`.
  - Checks: format vs extension, dimensions/color mode, ExifTool metadata, timestamp sanity, JPEG Error Level Analysis (ELA) PNG artifact, basic OpenCV sharpness/noise stats.
  - `POST /evidence/{id}/analyze`, `GET /evidence/{id}/findings`, `GET /evidence/{id}/metadata`, `GET /artifacts/{id}`.
  - Frontend `FindingCard` showing **Public** vs **Professional** wording, plus preview & ELA viewer with an honest banner explaining ELA limitations.
- **What you will learn:** Calling external CLI tools safely from Python, basic OpenCV/Pillow image operations, designing non-accusatory UX.
- **Done when:**
  - An image with stripped EXIF produces `informational_notes_only` (NOT "fake") with a clear explanation about messaging apps.
  - An image with a JPEG extension that is actually PNG bytes flags a format mismatch clearly.
  - Preview and ELA PNGs load in the UI without modifying the original vault file.

### Milestone 4 — Reality Check: PDFs
- **What we build:**
  - `analyzers/pdf_analyzer.py` using PyMuPDF + ExifTool.
  - Checks: PDF header/encryption, Info/XMP metadata & date consistency, incremental update (`%%EOF`) revision count, page/font/image/form inventory, JS/embedded-file/URI review notes, safe PNG page thumbnails (first 10 pages max).
  - Frontend PDF Findings & Page Thumbnail viewer.
- **What you will learn:** How PDF files are structured internally and why rendering to PNG is safer than displaying raw PDFs.
- **Done when:**
  - A normal 1-page PDF analyzes cleanly with page thumbnail preview.
  - A PDF saved incrementally multiple times reports the observed revision count **with** a benign explanation (forms/signatures).
  - A PDF containing links or JavaScript highlights them clearly as review/safety notes.

### Milestone 5 — Trust Report (ReportLab PDF)
- **What we build:**
  - `reports/public_template.py` (concise 1–2 page plain-language PDF) and `reports/pro_template.py` (full forensic PDF with custody table, findings table, metadata appendix, embedded thumbnails/ELA, limitations, and disclaimers).
  - `POST /reports`, `GET /reports`, `GET /reports/{id}/download`, and computes `report_sha256`.
  - Frontend Reports button & list/download page.
- **What you will learn:** Generating clean, structured PDFs programmatically in Python.
- **Done when:**
  - Both report styles generate valid downloadable PDFs without overlapping text.
  - Reports clearly separate Integrity, Authenticity Signals, and Truthfulness.
  - Each report logs a `REPORT_GENERATED` event in Evidence DNA.

### Milestone 6 — Truth Trail
- **What we build:**
  - `services/truth_trail_service.py` with auto-discovery (`same_hash_duplicate`, `metadata_similar`) and manual CRUD (`derived_from`, `references`, `corroborates`, `contradicts`, `related_manual`).
  - Confirm / Reject workflow for `suggested` links.
  - Simple, clean frontend Truth Trail view (list + lightweight visual SVG graph — no heavy charting library required for MVP!).
- **What you will learn:** Modeling graph relationships in a relational SQLite database.
- **Done when:**
  - Uploading identical files auto-suggests `same_hash_duplicate` when auto-discover runs.
  - Investigators can confirm, reject, create, and delete links with written reasons.

### Milestone 7 — Forensic Copilot (Tier 1 Grounded Local Engine)
- **What we build:**
  - `services/copilot_service.py` mapping user questions to structured read-only queries across findings, metadata, DNA events, and Truth Trail links.
  - Returns exact citations (`[F-001]`), limitations, `grounding_status`, and honest refusal when asked things the data cannot answer.
  - Stores Q&A history in `copilot_messages`.
  - Clean chat panel on the Evidence Detail page.
- **What you will learn:** Grounded AI principles, citation tracing, and refusing to hallucinate.
- **Done when:**
  - Asking *"Is this fake because metadata is missing?"* returns a cautious, grounded answer citing the exact finding code.
  - Asking *"Who actually took this photo?"* or *"Is this claim true?"* returns `insufficient_evidence` honestly.

### Milestone 8 — Hardening, Automated Tests & Polish
- **What we build:**
  - `backend/tests/` suite using `pytest` and small synthetic fixtures generated at test time (clean PNG, JPEG with EXIF, stripped JPEG, renamed file, basic PDF, multi-revision PDF).
  - Empty states, loading spinners, friendly error messages, responsive Tailwind check.
  - Update `README.md` with **verified** setup commands and real known limitations.
- **Done when:**
  - Real `pytest` run and frontend TypeScript/build check (`npm run build`) pass with genuine captured output.

---

## 3. Future Phases (After MVP Works)
- **Phase 9 — Optional Tier 2 Local LLM Copilot:** Integrate optional Ollama (`llama.cpp`) behind a strict toggle, keeping Tier 1 as fallback and verifying every cited finding ID exists in SQLite.
- **Phase 10 — Video Analysis:** Plug in `video_analyzer.py` using `ffprobe`/`ffmpeg` for container metadata, codec checks, and keyframe extraction.
- **Phase 11 — Audio Analysis:** Plug in `audio_analyzer.py` for metadata, sample-rate/bitrate checks, and spectrogram PNG artifacts.
- **Phase 12 — Team / Multi-User Deployment (Only if needed):** Authentication, role-based access, PostgreSQL migration, HTTPS reverse proxy.

---

## 4. Risks & Practical Mitigations

| Risk | Likelihood | Mitigation |
| :--- | :--- | :--- |
| **ExifTool not installed on Windows PATH** | High | `/health` explicitly reports availability; analyzer gracefully degrades (uses Pillow/PyMuPDF metadata and adds an `inconclusive` note that ExifTool was unavailable instead of crashing). |
| **Users misread ELA heatmaps as "proof of Photoshop"** | High | Show plain-language warning right next to every ELA image and PDF export explaining JPEG save history and resizing effects. |
| **Solo beginner overwhelm / scope creep** | High | Strict MVP boundaries above; build one milestone at a time; never start Video/Audio or LLMs before M1–M8 work. |
| **Corrupted or huge files crash backend** | Medium | File size limits, Pillow `MAX_IMAGE_PIXELS` cap, `subprocess` timeout, PDF page render cap (10 pages), try/except returning `partial` or `failed` analysis status cleanly. |
| **Python package install issues on Windows** | Medium | Keep dependencies minimal and well-supported (`fastapi`, `uvicorn`, `python-multipart`, `pydantic`, `pillow`, `opencv-python-headless`, `pymupdf`, `reportlab`, `pytest`). Use `opencv-python-headless` to avoid unnecessary GUI Qt bloat. |

---

## 5. Honest Verification Strategy
We will **never** invent accuracy numbers, detection percentages, or fake test reports.
When each milestone is implemented, we will verify it using:
1. Synthetic local test files with *known* ground-truth properties (e.g., we create a JPEG with no EXIF and confirm the analyzer reports missing EXIF accurately as `info`, not `fake`).
2. Manual hash comparison against Windows `certutil -hashfile <path> SHA256`.
3. Real `pytest` output and real `npm run build` / TypeScript compiler output.
4. Clearly listing what a test *proves* and what it *cannot prove*.

---

## 6. Approval Checklist Before Starting Milestone 1

Please review the four documents and confirm (or let me know what you'd like to adjust):
1. Do the **folder structure**, **SQLite schema**, and **API contracts** look clear and manageable to you?
2. Are you happy with **Tier 1 deterministic grounded Copilot** for MVP (zero API keys, zero hallucinations, optional local Ollama LLM later)?
3. Are the default MVP file limits (**25 MB images**, **50 MB PDFs**, **first 10 PDF pages rendered as thumbnails**) acceptable?
4. Do you already have **Python 3.11+** and **ExifTool** installed, or would you like simple Windows install steps at the start of Milestone 1?

Once you say **"Approved"** (with any tweaks), I will build **Milestone 1** only and wait for you to test it before moving to Milestone 2.
