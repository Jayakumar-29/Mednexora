# 01 – System Overview (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

## 1. What MedNexora Does
**MedNexora** is an AI-driven multi-hospital patient assistance and queue coordination platform built with a **Next.js 16** multi-portal frontend, a **FastAPI** Python backend, a shared **SQLite / PostgreSQL (SQLAlchemy)** database, and embedded ML/NLP pipelines:

- Helps patients discover nearby hospitals via GPS coordinates or manual location search (geodesic Haversine distance + OpenStreetMap Overpass/Nominatim lookup + 143 seeded Indian directory hospitals across 7 cities / 4 states).
- Screens free-text patient symptom queries with a pre-classifier red-flag emergency and self-harm crisis guardrail (`112` & `Tele-MANAS 14416`), followed by multilingual sentence embeddings (`paraphrase-multilingual-MiniLM-L12-v2`, 384-d) + `LogisticRegression` specialty routing and a low-confidence follow-up question prompt.
- Predicts outpatient waiting times, doctor average consultation durations, and total visit times using a **Gradient Boosting Regressor** trained on `3,101` synthetic queue logs (`MAE = 4.9743 min`, `R² = 0.7509` on the `466`-row holdout test set), with a deterministic schedule baseline fallback.
- Provides an end-to-end atomic slot reservation engine (`reserve_slot_and_book_atomically`, `cancel_slot_and_appointment_atomically`, `reschedule_slot_and_appointment_atomically`) across Online, Offline, Walk-In, and Urgent booking sources.
- Digitize printed/handwritten prescriptions ("NexoraLens") via GPT-4o-mini Vision / Windows WinRT OCR + TF-IDF/`LinearSVC` condition-to-medicine mapping and displays side-by-side patient e-Prescriptions synced from the Doctor Portal.
- Supports 29 Indian languages (UI + medical guidance) and synchronizes clinical, queue, and emergency state across four role-separated portals.

## 2. System Users & Four Portals

| Portal | Localhost Entry Point | Primary Users | Core Responsibilities |
|---|---|---|---|
| **Patient Portal** | `http://localhost:3000/patient` (`/patient/login`, `/emergency`) | Patients / Caregivers | Location detection, clinical symptom search, hospital comparison, slot booking/cancellation/rescheduling, TimeTrix wait tracker, NexoraLens & e-Rx viewer, SOS emergency requests, post-consultation feedback, 29-language selector |
| **Doctor Portal** | `http://localhost:3001` (`/doctor`, `/doctor/login`, `/doctor/dashboard`) | Verified Physicians | 12 clinical workspace modules: live queue dashboard, patient EHR timeline, appointment accept/reject/start/complete/reschedule, availability/breaks/holidays, AI wait prediction, emergency triage/assessment, e-Rx authoring & safety alerts, AI medical assistant, analytics export, notifications, profile, settings |
| **Admin Portal** | `http://localhost:3002` (`/admin`, `/admin/login`, `/admin/dashboard`) | Platform & Hospital Admins | 16 console modules: KPI dashboard, hospital CRUD/verification, doctor verification/workload, privacy-scoped patient management, cross-hospital appointments, departments/specialties, AI/ML monitoring & feedback polarity telemetry, emergency monitoring, CSV/PDF reports, fee summary, announcements, complaint desk, RBAC roles, system settings, document expiry review, audit logs |
| **Receptionist Portal** | `http://localhost:3003` (`/receptionist`, `/receptionist/login`, `/receptionist/dashboard`) | Hospital Front-Desk Staff | Hospital-scoped check-in, token generation, patient search/registration, online booking verification, offline/walk-in booking, urgent approval submission, doctor slot visibility, live queue status updates, non-clinical emergency arrival coordination, daily shift reports |

## 3. Module Inventory & Operational Status (`Works` / `Partly works` / `Mock`)

| Module | Portal(s) | Status | Real Basis / Proving Scope |
|---|---|---|---|
| **Authentication & RBAC** | All 4 Portals | **Works** | `bcrypt` password hashing + HS256 JWT tokens + role guards (`patient`, `doctor`, `admin`, `receptionist`); OTP SMS sending uses local `mock` mode unless paid Twilio env vars are active |
| **Location & Hospital Discovery** | Patient | **Partly works** | Haversine distance + OSM Nominatim/Overpass (`openstreetmap_service.py`) + 143-hospital DB; `GOOGLE_MAPS_API_KEY` is blank so Google Places is inactive; directory ratings/beds/photos are seeded **Demo data** (`Mock`) |
| **Clinical Symptom Triage & Red-Flag Screen** | Patient | **Partly works** | Pre-classifier red-flag rules (`0/25` missed dev emergencies) + MiniLM-L12-v2 + LogisticRegression (`67%` strict / `69%` unified on 100 dev queries; unseen `team_queries.csv` awaiting team) + Crisis `14416`/`112` alert + low-confidence follow-up |
| **Unified Appointment & Atomic Slot Engine** | Patient, Doctor, Receptionist | **Works** | Shared atomic SQL conditional `UPDATE booked_count < capacity`; `10/10` single-winner concurrency verified on Booking A/B, Cancelling, and Rescheduling (`after_part_a7_10x20.txt`); PostgreSQL concurrency test **NOT DONE** (no local Postgres server) |
| **AI Waiting-Time Prediction (TimeTrix)** | Patient, Doctor, Admin | **Partly works** | Live Gradient Boosting predictor (`MAE = 4.9743 min` on `466` synthetic test rows) + deterministic fallback + SSE live queue stream; trained on synthetic logs rather than real hospital EHR timestamps |
| **Digital Prescriptions (e-Rx) & NexoraLens OCR** | Doctor, Patient | **Partly works** | Doctor-to-Patient e-Rx CRUD, interaction checks, printable layout work (`unittest` passes); NexoraLens uses GPT-4o-mini Vision + Windows-only WinRT OCR (`Windows.Media.Ocr.OcrEngine`), **not** TrOCR, and handwritten accuracy is unbenchmarked |
| **SOS Emergency Assistance & Coordination** | Patient, Doctor, Receptionist, Admin | **Partly works** | 16 categories, GPS capture, 8-state lifecycle (`REQUESTED` to `COMPLETED`), wait-time queue impact recalculation; no live `112` CAD or ambulance dispatch integration |
| **Multilingual UI & AI Care Assistant** | Patient | **Partly works** | 29 Indian languages + OpenAI `gpt-4o-mini` / grounded DB fallback; offline translation relies on Google web translate endpoint (`translate.googleapis.com`) without clinical translation validation |
| **Patient Feedback & Doctor Rating** | Patient, Admin | **Partly works** | Post-consultation doctor star ratings (`0.0` initial -> real averaged feedback) work; Admin sentiment/polarity analysis uses static word-lexicon rules (`feedback_service.py`), not BERT |
| **Billing & Financial Overview** | Admin, Receptionist | **Mock** | Displays consultation fee metadata (`Doctor.consultation_fee` / `Treatment.estimated_cost`); no payment gateway or transaction clearinghouse integrated |
