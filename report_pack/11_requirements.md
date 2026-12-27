# 11 – Requirements Specification (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

## 1. Functional Requirements

| ID | Portal / Domain | Requirement | Verification Status |
|---|---|---|---|
| `FR-01` | Patient Discovery | Detect patient GPS or accept manual city/area, search nearby hospitals using Haversine distance & OSM/seeded data | **Implemented** |
| `FR-02` | Clinical Triage | Screen red-flag emergencies (stroke, chest pain, breathing distress, burns, poisoning, anaphylaxis, crisis self-harm) before semantic classification; ask follow-up question on low-confidence/vague input | **Implemented** |
| `FR-03` | Unified Scheduling | Book (`ONLINE`, `OFFLINE`, `WALK_IN`, `URGENT`), hold, cancel, and reschedule slots atomically (`booked_count < capacity`) without double-booking | **Implemented** |
| `FR-04` | AI Waiting-Time | Predict wait minutes, avg consultation duration & total stay via Gradient Boosting (`MAE=4.9743` dev test) with live SSE queue updates & emergency recalculation | **Implemented** |
| `FR-05` | Doctor Portal (12 Modules) | Provide dashboard, authorized patient EHR timeline, appointment actions, schedule/breaks/holidays, AI wait panel, emergency triage, e-Rx authoring, AI clinical assistant, analytics export, notifications, profile & settings | **Implemented** |
| `FR-06` | Prescriptions & NexoraLens | Synchronize Doctor e-Rx to Patient horizontal Rx strip; digitize uploaded prescription images using GPT-4o-mini Vision / Windows WinRT OCR | **Implemented** |
| `FR-07` | Emergency SOS | Allow SOS creation across 16 categories with GPS coordinates, India `112` prominent notice, 8-state tracking, and doctor wait impact recalculation | **Implemented** |
| `FR-08` | Receptionist Portal | Hospital-scoped check-in, patient search/reg, online review, offline/walk-in booking, urgent requests & emergency arrival coordination | **Implemented** |
| `FR-09` | Admin Portal (16 Modules) | Manage hospitals/doctors, verify certificates/expiry, monitor AI wait metrics & feedback polarity, handle complaints, dispatch announcements & log immutable audit events | **Implemented** |
| `FR-10` | Multilingual Guidance | Deliver AI medical/scheduling chat & UI translations across `29` Indian languages with preserved English key points | **Implemented** |

## 2. Non-Functional Requirements

- **Concurrency & Data Integrity**: Exclusive single-slot allocation under `20`-thread bursts (`after_part_a7_10x20.txt`: `40/40` runs strictly `1/20` winner).
- **Security & Privacy**: `bcrypt` password hashing, `HS256` JWT (24h expiry), role-based FastAPI dependencies (`deps.py`), admin restriction on raw clinical notes, `.env` excluded from git (`part_a9_git_secret_scan.txt`).
- **Maintainability & Backward Compatibility**: Existing Patient/Doctor APIs preserved cleanly withadditive schema migrations (`init_db._apply_compatible_schema_updates`).
- **Offline Resilience**: Local HuggingFace `paraphrase-multilingual-MiniLM-L12-v2` cache (`local_files_only=True`), SQLite fallback DB, deterministic Q&A fallback, and local Windows WinRT OCR.
- **UI Transparency**: Seeded directory ratings/beds/badges clearly labelled `"Demo data"` / `"DEMO LISTING"`, excluding unverified clinical partnership claims.

## 3. Hardware & Software Requirements

### Development / Runtime Hardware (Minimum Verified Environment)
- **CPU**: Dual/Quad-core x86-64 processor (Windows environment ran PyTorch CPU `2.14.1+cpu` & MiniLM-L12 inference smoothly)
- **RAM**: Minimum `8 GB` RAM recommended (loads `MiniLM-L12-v2` ~`470 MB` + Next.js + FastAPI comfortably)
- **Storage**: `3–5 GB` free disk space (`backend/.venv`, HuggingFace model cache, `node_modules`, SQLite DB)

### Software Prerequisites
- **OS**: Windows 10/11 (required for `Windows.Media.Ocr.OcrEngine` WinRT OCR path; Linux/macOS require disabling/swapping WinRT OCR to Tesseract/OpenAI Vision)
- **Python**: `3.13` with `pip` & `venv` (`backend/.venv`, packages in `backend/requirements.txt` + `scikit-learn`, `torch`, `sentence-transformers`, `transformers`, `numpy`, `pandas`, `joblib`)
- **Node.js & npm**: `Node.js v22.14.0` (verified in project) with `Next.js 16.3.8`, `React 19.2.8`, `TypeScript 5`
- **Database**: SQLite 3 (zero-setup built-in default `mednexora_dev.db`) or PostgreSQL 14+ (`psycopg2-binary 2.9.13` ready; PostgreSQL server not tested locally)
