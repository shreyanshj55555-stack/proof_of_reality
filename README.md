# PROOF OF REALITY

> **A local-first, hybrid AI-powered digital forensic investigation platform** built to help both ordinary users and professional investigators inspect digital evidence carefully, transparently, and offline — without paid API keys or cloud AI services.

**Project Status:** `Milestone 3 — Reality Check (Image Forensics)`  
*(Implemented: Milestone 1 skeleton & health check, Milestone 2 Evidence DNA, and Milestone 3 local image forensics — Pillow properties & EXIF inspection, 64-bit DCT pHash, JPEG-only Error Level Analysis visualization, SHA-256 verification before analysis, and `ANALYZED` custody logging in both Public and Professional dashboards. PDF forensic analysis, Truth Trail, Forensic Copilot, and PDF Trust Reports are planned for Milestones 4–7.)*

---

## What Problem Does This Solve?

Edited screenshots, altered PDFs, and re-shared media are everywhere. Most online "fake detectors" give a mysterious percentage score and upload private files to someone else's cloud server.

**PROOF OF REALITY** takes the opposite approach:
1. **Runs 100% locally** on your computer — sensitive evidence never leaves your machine and no paid API keys are required.
2. **Explains its work** — every finding links back to a concrete technical signal (metadata entry, file structure, hash, or image artifact).
3. **Refuses to overclaim** — a missing camera tag or a single warning sign is **never** labeled "FAKE" by itself.

---

## The Three Forensic Pillars (Why They Are Never Mixed Together)

Digital forensics asks three very different questions. This platform always reports them **separately**:

| Pillar | Question It Answers | How This Platform Handles It | What It Can / Cannot Prove |
| :--- | :--- | :--- | :--- |
| **Integrity** | *Has this exact file changed since we received it?* | Cryptographic **SHA-256** fingerprint (`hashlib`) + append-only event log. | **Can prove** byte-for-byte identity against a recorded hash. **Cannot prove** whether the file was already edited *before* it was received. |
| **Authenticity** | *Does this file look consistent with an unmodified original, or are there anomalies worth reviewing?* | **Reality Check** checks file signatures, metadata, PDF revisions, and image compression/noise patterns. | **Can surface** indicators and anomalies with benign alternatives. **Cannot prove** manipulation from a single clue alone. |
| **Truthfulness** | *Is the claim or story told about this file actually true in the real world?* | Explicitly marked as **outside automated file analysis**. Supported indirectly via **Truth Trail** links and human review. | **Cannot be proved** by inspecting file bytes alone. A completely unedited photo can still be shared with a false caption, and a resized screenshot can still be genuine. |

### Non-False-Accusation Policy
This project strictly enforces these rules in code, UI copy, Copilot answers, and PDF reports:
- **Missing metadata ≠ fake.** Messaging apps (WhatsApp, Telegram) and social platforms routinely strip EXIF metadata.
- **One warning ≠ proof of tampering.** Re-saving a JPEG, exporting a PDF to print, or taking a screenshot all leave technical artifacts that happen innocently every day.
- **No mystery "Fake %".** Instead of a binary verdict, findings use cautious categories (e.g., *No Technical Anomalies Observed*, *Informational Notes Only*, *Review Recommended — Notable Signals*, *Inconclusive / Insufficient Data*).
- **Real findings only.** No fabricated scores, invented metrics, or guessed explanations.

---

## Two Modes, One Platform

Both modes use the same backend and forensic engines, but present results differently:

| Feature | Public Verification Mode | Professional Investigation Mode |
| :--- | :--- | :--- |
| **Who it is for** | Ordinary users, journalists, students checking a file quickly | Investigators, analysts, researchers managing multi-file cases |
| **Language** | Plain, calm, everyday explanations | Detailed forensic terminology, raw keys, and evidence IDs |
| **Organization** | Quick single-file check (no setup required) | Case folders with multiple linked evidence items |
| **Reality Check view** | Clear summary cards + benign explanations + key caveats | Full metadata table, revision counts, ELA heatmap, artifact viewer |
| **Evidence DNA** | Simple SHA-256 fingerprint & "Verified unchanged" badge | Full append-only custody timeline, manual analyst notes, hash chain check |
| **Truth Trail** | Simple "Matching or related files found" list | Interactive relationship graph with suggest / confirm / reject workflow |
| **Trust Report PDF** | Concise 1–2 page Public Summary PDF | Comprehensive Professional Forensic Report PDF |

---

## Core Modules

| Module | What It Does | Key Tech |
| :--- | :--- | :--- |
| **Reality Check** | Runs read-only forensic inspections on **Images** and **PDFs** (Video & Audio planned later). | OpenCV, Pillow, ExifTool, PyMuPDF |
| **Evidence DNA** | Computes SHA-256 fingerprints, stores originals with read-only permissions (protective measure, not absolute immutability), detects exact duplicates, recalculates hashes on access for analysis/reporting, and maintains a **tamper-evident** (not tamper-proof) audit log. Does not claim legally guaranteed chain of custody. | Python `hashlib`, SQLite |
| **Truth Trail** | Tracks relationships between evidence items (exact duplicates, shared metadata, references, corroboration, contradictions). | SQLite graph tables + React UI |
| **Forensic Copilot** | Deterministic, template-based Q&A grounded only in actual stored findings, citing finding IDs and refusing unsupported questions. Runs locally with zero paid APIs. *(Not claimed to be guaranteed completely error-free or hallucination-proof.)* | Deterministic grounded engine first; optional local LLM (e.g., Ollama) later |
| **Trust Report** | Generates downloadable PDF reports tailored to Public or Professional mode, with its own SHA-256 checksum. | ReportLab |

---

## Supported Evidence Types

- **Phase 1 (MVP):** Images (JPEG, PNG, WebP, TIFF) and PDF documents
- **Future Phases:** Video and Audio (the analyzer architecture is pluggable so they can be added without rewriting the core app)

---

## Tech Stack (And Why)

| Layer | Choice | Simple Reason |
| :--- | :--- | :--- |
| **Frontend** | React + Vite + TypeScript + Tailwind CSS | Fast local dev, clean UI styling, type safety catches mistakes early. |
| **Backend** | Python FastAPI | Beginner-friendly Python ecosystem (great for imaging/PDF tools) with automatic API docs at `/docs`. |
| **Database** | SQLite | Zero installation, single local file, perfect for a solo local-first MVP. |
| **Image Analysis** | OpenCV + Pillow | Battle-tested libraries for dimensions, pixel stats, compression analysis (ELA), and thumbnails. |
| **Metadata** | ExifTool | Industry-standard tool for reading deep metadata across images and PDFs. |
| **PDF Analysis** | PyMuPDF (`fitz`) | Fast, reliable inspection of PDF structure, revisions, text, links, scripts, and page rendering. |
| **Hashing** | Python `hashlib` (SHA-256) | Built right into Python; cryptographic standard for file integrity. |
| **PDF Reports** | ReportLab | Pure Python PDF generation; works cleanly on Windows without complex browser/GTK dependencies. |

---

## Documentation Guide

Read these documents in order:

1. **[PROJECT_PLAN.md](file:///c:/Users/Shreya%20Jain/Desktop/proof_of_reality/PROJECT_PLAN.md)** — MVP scope, what we are *not* building yet, beginner-friendly milestones, risks, and approval checklist.
2. **[ARCHITECTURE.md](file:///c:/Users/Shreya%20Jain/Desktop/proof_of_reality/ARCHITECTURE.md)** — System diagram, proposed folder structure, core module designs, full SQLite schema, security model, and why each architectural decision was made.
3. **[API_CONTRACT.md](file:///c:/Users/Shreya%20Jain/Desktop/proof_of_reality/API_CONTRACT.md)** — Exact REST endpoints, request/response JSON shapes, error format, and grounded finding examples.

---

## Repository Inspection Note

At the time of writing these documents (Phase 0), this workspace directory (`c:\Users\Shreya Jain\Desktop\proof_of_reality`) was completely empty before these four planning files were added.

What our initial local check actually observed:
- **Node.js:** `v26.13.1` detected
- **npm:** `11.20.0` detected
- **Python:** `python.exe` could not be executed in the restricted check environment — we will verify your Python installation (`python` / `py -3`) at the start of Milestone 1
- **ExifTool:** Not currently found on `PATH` (we will either install it cleanly or let the app gracefully report it unavailable until installed)
- **Git:** No `.git` folder exists inside `proof_of_reality/` yet (an existing parent repo was detected at your home folder `C:\Users\Shreya Jain`, so running `git init` inside `proof_of_reality/` is recommended during Milestone 1 to keep this project isolated)

---

## Running Locally on Windows (PowerShell)

### 0. Prerequisites
- **Python 3.11+** (ensure *"Add python.exe to PATH"* is checked when installing from [python.org](https://www.python.org/downloads/windows/))
- **Node.js 20+ LTS** (already present on this machine: `v26.13.1`, npm `11.20.0`)
- **ExifTool (Optional):** Deep metadata extraction uses ExifTool if available on `PATH` (or configured via `EXIFTOOL_PATH` in `backend/.env`). The app still works using Pillow and PyMuPDF when ExifTool is not installed.

*(Optional recommended step: initialize a dedicated Git repo inside this project folder so it is isolated from the parent repo in your home directory: `git init`.)*

### 1. Backend Setup & Run (Terminal 1)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Health check JSON: `http://127.0.0.1:8000/api/v1/health`
- Interactive FastAPI docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Setup & Run (Terminal 2)

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

- Open in browser: `http://127.0.0.1:5173`

### 3. Run Tests & Build Checks

Backend tests (from `backend/` with `.venv` active):
```powershell
pytest -v
```

Frontend type-check and production build (from `frontend/`):
```powershell
npm run build
```

---

## Next Step

Verify Milestone 3 locally by uploading a JPEG or PNG image in **Public Mode** or **Professional Mode**, clicking **Run Image Analysis**, and reviewing the properties, EXIF tags (if present), pHash, JPEG ELA derived preview, and updated Custody History.

Once verified, let me know when you're ready for **Milestone 4: Reality Check — PDFs**.
