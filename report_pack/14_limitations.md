# 14 – System Limitations & Clinical Readiness Gaps (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

MedNexora is an academic/prototype multi-portal demonstration system and is **NOT ready for live clinical deployment** without substantial regulatory, infrastructure, and data upgrades:

1. **Synthetic Waiting-Time Training Data**: The live `GradientBoostingRegressor` (`MAE=4.9743 min`) was trained solely on `3,101` synthetic queue rows (`is_synthetic=True`). Real clinic duration variance, unscheduled ward rounds, and true EHR check-in timestamps have never been evaluated.
2. **Unseen Clinical Triage Generalization Pending (`team_queries.csv`)**: Development triage accuracy (`67%` strict / `69%` unified on `100` dev queries, `0/25` missed dev emergencies) reflects development sets. Blind scoring on unseen `team_queries.csv` is **WAITING FOR TEAM**. Additionally, the `433` CSV dataset repeats boilerplate clinical phrases.
3. **Demo / Placeholder Hospital Directory Metadata**: All `143` hospital ratings (`3.55–4.98`), review counts, bed capacities, `24/7 Emergency` flags, and stock photos (`loremflickr`/`Unsplash`) are seeded demo values (explicitly labelled `"Demo data"` / `"DEMO LISTING"`). Real hospital bed telemetry and NABH/ABDM facility verification do not exist.
4. **No Live 112 CAD / Ambulance Dispatch**: Emergency SOS requests create internal DB records and hospital staff alerts; no integration exists with India `112` ERSS CAD or GPS ambulance fleets.
5. **No TrOCR / Unbenchmarked Handwriting OCR**: Planned TrOCR is absent; NexoraLens relies on paid OpenAI Vision (`gpt-4o-mini`) or Windows-only `Windows.Media.Ocr.OcrEngine` (fails on Linux Docker containers), with no measured accuracy benchmark on handwritten prescriptions.
6. **PostgreSQL Concurrency Untested Locally**: Although `slot_allocator.py` targets both SQLite and PostgreSQL, local PostgreSQL server verification is **NOT DONE** (`errno 10061` on port `5432`).
7. **Simulated Billing & SMS Channels**: Financial tables display fee metadata (`Doctor.consultation_fee`) without PCI-DSS payment gateway checkout; SMS OTP defaults to `mock` code path (`TWILIO_*` placeholders), and Admin notifications have no email/push delivery gateway.
8. **Static Lexicon Feedback Analysis & External Unvalidated Translation**: Admin polarity analysis uses word lists rather than transformer NLP, and non-English UI translations across `29` languages depend on public Google Translate web endpoints without medical translator QA.
9. **No Human Clinical Usability Trials**: Zero patient/doctor human-subject trials (`SUS`, clinical inter-rater agreement) have been executed.
