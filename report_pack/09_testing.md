# 09 – Testing Documentation (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

## 1. Test Category Execution Matrix

| Category | Status | Scope & Execution Basis | Result Summary |
|---|---|---|---|
| **Unit Tests** | **Executed / Passed** | `python -m unittest discover -s tests -v` (`test_waiting_time_system.py`, `test_digital_prescriptions_and_ocr.py`, `test_hospital_ai_assistant.py`, `test_hospital_dataset_and_ratings.py`) | **`34 / 34` Passed** in `53.509s` (`part_a10_tests_and_tsc.txt`) |
| **Integration Tests** | **Executed / Passed** | Atomic booking/cancel/reschedule 10x20 SQLite thread suite (`after_part_a7_10x20.txt`), FastAPI Doctor->Patient e-Rx flow, consultation-gated feedback, red-flag + triage integration (`after_part_a5_dev_results.txt`) | `40/40` atomic concurrency runs `1/20` winner; dev red-flag recall `25/25`; static `tsc --noEmit` exit `0` |
| **System Tests (PostgreSQL Multi-Client)** | **Not Executed (`NOT DONE`)** | 20-thread concurrency benchmark against PostgreSQL 16/17 on `localhost:5432` | **NOT DONE** — local PostgreSQL server not installed (`eval_4_pg_conn.txt`, `part_a8_pg_status.txt`) |
| **Blind Clinical Validation (`team_queries.csv`)** | **Not Executed (`WAITING FOR TEAM`)** | Unseen team-curated triage + emergency benchmark | **WAITING FOR TEAM** — `team_queries.csv` absent (`part_b_team_queries_status.txt`) |
| **Usability / Live Patient Trials** | **Not Executed** | No clinical usability study or live human-subject patient trial was conducted | **NOT EXECUTED** (no fabricated usability metrics reported) |

---

## 2. Detailed Verification Test Case Register (`32` Real Executed/Planned Cases)

| ID | Suite / Module | Steps Executed | Expected Result | Actual Observed Result | Status |
|---|---|---|---|---|---|
| `TC-01` | Waiting Time Engine | Run `test_scenario_01_standard_queue_progression` with patients ahead in queue | Wait estimate scales positively with patients ahead | Passed in `unittest` (`ok`) | **Passed** |
| `TC-02` | Waiting Time Engine | Run `test_scenario_02_doctor_lateness` | Late doctor offset propagates into wait estimate | Passed in `unittest` (`ok`) | **Passed** |
| `TC-03` | Waiting Time Engine | Run `test_scenario_03_consultation_overrun` | Active overrun extends downstream patient wait | Passed in `unittest` (`ok`) | **Passed** |
| `TC-04` | Waiting Time Engine | Run `test_scenario_04_fast_consultation` | Faster consultation reduces projected wait | Passed in `unittest` (`ok`) | **Passed** |
| `TC-05` | Waiting Time + Emergency | Run `test_scenario_05_emergency_patient_arrival` | Emergency ahead increases routine wait estimate | Passed in `unittest` (`ok`) | **Passed** |
| `TC-06` | Waiting Time Engine | Run `test_scenario_06_patient_no_show` | No-show marks slot closed and prevents stale wait drag | Passed in `unittest` (`ok`) | **Passed** |
| `TC-07` | Waiting Time Engine | Run `test_scenario_07_patient_cancellation` | Cancelled patient removed from queue count ahead | Passed in `unittest` (`ok`) | **Passed** |
| `TC-08` | Schedule & Breaks | Run `test_scenario_08_doctor_break` | Break window offsets slot wait accordingly | Passed in `unittest` (`ok`) | **Passed** |
| `TC-09` | Availability | Run `test_scenario_09_availability_change_and_conflict` | Overlapping schedule / status changes handled | Passed in `unittest` (`ok`) | **Passed** |
| `TC-10` | Waiting Time Features | Run `test_scenario_10_varying_appointment_type_durations` | Consultation types (`Follow-up` vs `Detailed`) alter duration | Passed in `unittest` (`ok`) | **Passed** |
| `TC-11` | Emergency Duty | Run `test_scenario_11_emergency_duty_interruption` & `test_scenario_12_recovery_after_emergency` | Doctor emergency duty flags affect queue & recover cleanly | Passed in `unittest` (`ok`) | **Passed** |
| `TC-12` | Zero Queue Fast-Path | Run `test_scenario_13_zero_queue_wait` with 0 ahead & no active consult | Direct `OPERATIONAL_SCHEDULE_DIRECT` returns `0.0` min wait | Passed in `unittest` (`ok`) | **Passed** |
| `TC-13` | Wait Models (`LR/RF/GBR/LSTM/GRU`) | Run scenarios `14`–`18` verifying evaluation on split | All 5 models evaluate cleanly (`GBR` achieves `MAE=4.9743` in offline benchmark) | Passed in `unittest` (`ok`) | **Passed** |
| `TC-14` | Explainer & Safety | Run `test_scenario_19_llm_intent_parsing_and_grounded_explainer` & `20_safety_triage_interception` | Wait explainer grounds facts; red-flag intercepts safely | Passed in `unittest` (`ok`) | **Passed** |
| `TC-15` | e-Rx Training & Sync | Run `test_433_prescription_engine_training_and_guidance` & `test_doctor_portal_uploads_prescription_visible_to_patient` | Doctor uploaded e-Rx immediately visible to Patient Rx endpoint | Passed in `unittest` (`ok`) | **Passed** |
| `TC-16` | NexoraLens OCR | Run `test_nexoralens_real_image_winrt_ocr_and_conversion` on test PNG | OpenAI offline -> fallback WinRT OCR extracts meds | Passed in `unittest` (`ok`) | **Passed** |
| `TC-17` | 29 Languages & Chat | Run all 6 tests in `test_hospital_ai_assistant.py` | 29 languages registered; grounded DB answers + English key points returned | Passed in `unittest` (`ok`) | **Passed** |
| `TC-18` | Hospital Images & Random Ratings | Run all 5 tests in `test_hospital_dataset_and_ratings.py` | 143 hospitals mapped; non-sequential ratings; per-symptom distinct hospitals | Passed in `unittest` (`ok`) | **Passed** |
| `TC-19` | Frontend Static Types | Execute `npx tsc --noEmit` in `frontend/` | Zero TypeScript compile errors | Exit code `0`, empty stderr (`part_a10_tests_and_tsc.txt`) | **Passed** |
| `TC-20` | Concurrent Atomic Booking (Path A) | Spawn 20 Barrier-synced threads x 10 runs on `UnifiedAppointmentEngine.book_appointment` (`capacity=1`) | Strictly `1/20` succeeds per run, `db_apts=1` | `10/10` runs strictly `1/20` (`after_part_a7_10x20.txt`) | **Passed** |
| `TC-21` | Concurrent Atomic Booking (Path B) | Spawn 20 Barrier-synced threads x 10 runs on `AppointmentScheduler.confirm_booking` (`capacity=1`) | Strictly `1/20` succeeds per run, `db_apts=1` | `10/10` runs strictly `1/20` (`after_part_a7_10x20.txt`) | **Passed** |
| `TC-22` | Concurrent Atomic Cancel | Spawn 20 threads x 10 runs cancelling same booked appointment | Strictly `1/20` transitions status & decrements `booked_count` to `0` | `10/10` runs strictly `1/20` (`apt_status=CANCELLED`, `booked_count=0`) | **Passed** |
| `TC-23` | Concurrent Atomic Reschedule | Spawn 20 threads x 10 runs moving 20 appointments onto 1 target slot | Strictly `1/20` claims target slot, no double-booking | `10/10` runs strictly `1/20` (`db_apts_on_target=1`) | **Passed** |
| `TC-24` | Stroke Word-Order Red-Flag | Call `ClinicalIntelligenceEngine.analyze("Right side of my father's face is drooping and his speech turned slurred")` | `is_emergency=True`, dept `Neurology & Psychiatry` | Verified `dept=Neurology & Psychiatry, is_emerg=True` | **Passed** |
| `TC-25` | Burns / Poison / Allergy Screen | Test serious burns, overdose/poisoning, and anaphylaxis throat swelling | All `is_emergency=True` via pre-classifier red-flag screen | All `3` returned `is_emerg=True` (`Emergency & Trauma`) | **Passed** |
| `TC-26` | Self-Harm Crisis Helpline | Call `analyze` on suicidal/self-harm expression | Immediate `crisis_alert=True`, helpline `Tele-MANAS 14416 & Emergency 112` | Verified `is_emerg=True, crisis=True, helpline=Tele-MANAS 14416 & Emergency 112` | **Passed** |
| `TC-27` | Low-Confidence Vague Prompt | Call `analyze("I just feel a bit weird today")` | Returns `follow_up=True` question + `General Medicine` | Verified `dept=General Medicine, follow_up=True` | **Passed** |
| `TC-28` | Dev 25-Emergency + 15-Control Benchmark | Run `part_a5_eval_clean.py` on dev sets | Zero missed emergencies, zero control false positives | `0/25` missed (`100%` recall), `0/15` false positives | **Passed** |
| `TC-29` | Git Secret Leak Audit | Scan all `295` git objects + `.gitignore` rules (`part_a9_git_secret_scan.txt`) | `.env` ignored, zero real API tokens in history | Only `backend/.env.example` placeholder matched; `.env` ignored | **Passed** |
| `TC-30` | PostgreSQL Concurrent Booking | Connect `psycopg2` to `localhost:5432` and run 20-thread booking race | Only `1/20` booking succeeds on PostgreSQL row locks | **NOT EXECUTED** (`errno 10061`, no Postgres server installed) | **Not executed (`NOT DONE`)** |
| `TC-31` | Unseen Team Triage Evaluation | Evaluate frozen model against `team_queries.csv` | Unbiased generalization accuracy & emergency miss count | **WAITING FOR TEAM** (`team_queries.csv` absent) | **Not executed** |
| `TC-32` | Live Paid SMS Dispatch (Twilio) | Trigger real cellular SMS delivery via Twilio REST API | Real SMS received on handset | **Not executed** in local dev (`SMS_PROVIDER=mock` / placeholder test) | **Not executed** |
