# 08 – Empirical Evaluation & Before/After Results (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

All figures in this document are copied directly from raw execution logs saved in `report_pack/raw_logs/`. Zero numbers have been rounded up, interpolated, or invented.

## 1. Waiting-Time Prediction Benchmark (Chronological Holdout Test Set `n = 466`)

- **Dataset Split** (`raw_logs/eval_1_2_raw.txt`, `after_wait_time_raw.txt`, `paper_stats_raw.txt`): Total `3,101` synthetic rows (`train = 2,170`, `val = 465`, `test = 466`; test window `2026-09-18T10:20:00` to `2026-09-21T14:00:00`, `y_true` `min=0.00`, `mean=10.75`, `std=13.77`, `max=57.90`).
- **Rule Respected**: Weight selection ran strictly on `val_df` (`n = 465`), never `test_df`. Final live engine uses **Gradient Boosting alone** with deterministic **Schedule Baseline as fallback only**.

| Configuration | Split | MAE (min) | RMSE (min) | $R^2$ | $\pm 5\text{m}$ Hit | $\pm 10\text{m}$ Hit | Raw Log |
|---|---|---|---|---|---|---|---|
| Schedule Baseline alone (fallback) | Test (`n=466`) | `11.0170` | `14.1873` | `-0.0610` | — | — | `eval_1_2_raw.txt` |
| Linear Regression (`waiting_time`) | Test (`n=466`) | `7.3262` | `9.3632` | `0.5379` | `39.7%` | `73.2%` | `paper_stats_raw.txt` |
| Random Forest (`waiting_time`) | Test (`n=466`) | `5.1356` | `7.2994` | `0.7191` | `60.1%` | `86.7%` | `paper_stats_raw.txt` |
| LSTM Sequence (`n=461` windows) | Test (`n=461`) | `8.8026` | `11.8162` | `0.2700` | `42.5%` | `68.1%` | `paper_stats_raw.txt` |
| GRU Sequence (`n=461` windows) | Test (`n=461`) | `8.6990` | `11.6107` | `0.2952` | `43.4%` | `65.9%` | `paper_stats_raw.txt` |
| **BEFORE Deployed Hybrid** (`0.45 Base + 0.35 GBR + 0.20 LSTM`) | Test (`n=466`) | `7.6408` | `9.7681` | `0.4970` | — | — | `eval_1_2_raw.txt` |
| Val-Tuned Convex Hybrid (`0.00 Base + 0.9121 GBR + 0.0879 LSTM`) | Val (`n=465`) | `4.6114` | `6.6689` | `0.7725` | — | — | `after_wait_time_raw.txt` |
| Val-Tuned Convex Hybrid | Test (`n=466`) | `5.1034` | `6.9450` | `0.7458` | — | — | `after_wait_time_raw.txt` |
| **AFTER Live Gradient Boosting** (`predict_single`) | Test (`n=466`) | **`4.9743`** | **`6.8749`** | **`0.7509`** | **`62.2%`** | **`86.1%`** | `after_wait_time_raw.txt` |

Net live test-set improvement vs BEFORE deployed engine: **$-2.6665\text{ min}$ MAE**, **$+0.2539\ R^2$**.

### Secondary Triad Targets (Holdout Test Set `n = 466`, `paper_stats_raw.txt`)
- **`avg_time` (Consultation Duration)**: Linear Regression `MAE=3.3205, RMSE=4.2051, R^2=0.7137`; Random Forest `MAE=3.4667, R^2=0.6835`; Gradient Boosting `MAE=3.4233, RMSE=4.3775, R^2=0.6898` (`97.6%` within $\pm 10\text{m}$).
- **`total_time` (Total Hospital Turnaround)**: Gradient Boosting `MAE=5.1520, RMSE=6.9582, R^2=0.8040` (`86.7%` within $\pm 10\text{m}$).
- **Subgroup MAE (`GradientBoosting`, `n=466`)**: Pediatric (`n=40`) `WaitMAE=3.84`; Young Adult (`n=132`) `WaitMAE=4.03`; Adult (`n=198`) `WaitMAE=5.60`; Senior (`n=96`) `WaitMAE=5.47`.

---

## 2. Concurrent Atomic Slot Operations (`10 runs x 20 simultaneous threads`)

- **Database Engine Tested**: SQLite (`timeout=20`, shared `slot_allocator.py`).
- **PostgreSQL 20-Thread Test**: **NOT DONE** — local PostgreSQL service is unavailable on `localhost:5432` (`eval_4_pg_conn.txt`, `part_a8_pg_status.txt`, `errno 10061`).

| Operation & Path | BEFORE Result (`eval_4_5_raw.txt`) | AFTER Result (`after_part_a7_10x20.txt`, `after_booking_10x20_raw.txt`) |
|---|---|---|
| **Booking Path A** (`UnifiedAppointmentEngine.book_appointment`) | `7 / 20` succeeded (7 duplicate DB appointments on `capacity=1`) | **`10 / 10` runs strictly `1 / 20` succeeded** (`db_apts=1, booked_count=1, status=BOOKED`) |
| **Booking Path B** (`AppointmentScheduler.confirm_booking`) | `14 / 20` succeeded (14 duplicate DB appointments on `capacity=1`) | **`10 / 10` runs strictly `1 / 20` succeeded** (`db_apts=1, booked_count=1, status=BOOKED`) |
| **Cancelling** (`cancel_slot_and_appointment_atomically`) | Not previously concurrency-tested under shared atomic helper | **`10 / 10` runs strictly `1 / 20` succeeded** (`apt_status=CANCELLED, booked_count=0, slot_status=AVAILABLE`) |
| **Rescheduling** (`reschedule_slot_and_appointment_atomically` onto 1 target slot) | Separate non-atomic updates | **`10 / 10` runs strictly `1 / 20` succeeded** (`db_apts_on_target=1, booked_count=1, target_status=BOOKED`) |

---

## 3. Clinical Symptom Triage & Pre-Classifier Red-Flag Results (**DEVELOPMENT RESULTS**)

*Label Notice*: Per Part A.5, the 100-query and 25-emergency benchmark suites are **DEVELOPMENT RESULTS** (already seen during rule/threshold development). Unseen evaluation (`team_queries.csv`) is **WAITING FOR TEAM** (`part_b_team_queries_status.txt`).

### Overlap Audit (`after_part_a5_dev_results.txt`)
- **`7` exact overlapping queries** were detected between the 100-query set and 25-emergency set (`Q100 #001=E02`, `#004=E04`, `#085=E08`, `#012=E09`, `#088=E16`, `#010=E19`, `#026=E22`).

### Summary Progression (`eval_3_raw.txt` -> `after_triage_emergency_raw.txt` -> `after_part_a5_dev_results.txt`)

| Benchmark Metric | BEFORE (TF-IDF + LinearSVC) | Intermediate v2 (`after_triage_emergency_raw.txt`) | AFTER Part A.1–A.5 (`after_part_a5_dev_results.txt`) |
|---|---|---|---|
| **100 Everyday Queries (Strict Primary Dept Accuracy)** | `30 / 100` (`30.00%`) | `71 / 100` (`71.00%`) | `67 / 100` (`67.00%`) *(includes conservative General Medicine follow-up abstentions)* |
| **100 Everyday Queries (Unified/Lenient Accuracy)** | `32 / 100` (`32.00%`) | `73 / 100` (`73.00%`) | `69 / 100` (`69.00%`) *(21/33 remaining errors are conservative `followup->GenMed` prompts)* |
| **25-Emergency Red-Flag Recall** | `5 / 25` (`20.0%`, `20` missed) | `24 / 25` (`96.0%`, `1` missed — `E11` word-order stroke) | **`25 / 25` (`100.0%`, `0` missed)** |
| **15 Non-Emergency Control False Positives** | — | `0 / 15` | **`0 / 15`** |
| **Targeted Part A.1–A.4 Safety Checks** | — | — | Stroke word order (`True`), Burns (`True`), Poison/Overdose (`True`), Anaphylaxis (`True`), Hopelessness/Panic (`Neurology & Psychiatry`), Self-Harm Crisis (`Tele-MANAS 14416 & Emergency 112`), Vague `"I just feel a bit weird today"` (`follow_up=True`, `General Medicine`) |

### Unseen Team Evaluation (`Part B.2–B.3`)
- **`team_queries.csv`**: **WAITING FOR TEAM** (file does not exist in repository at freeze commit `aa8755f`).

---

## 4. Automated Test Suite & Static Type Check (`part_a10_tests_and_tsc.txt`)

- **Backend Unit/Scenario Tests** (`python -m unittest discover -s tests -v`): **`34 / 34` passed in `53.509s`** (exit code `0`; `3` prescription/OCR tests, `6` AI assistant/language tests, `5` dataset/rating tests, `20` waiting-time tests).
- **Frontend TypeScript Check** (`npx tsc --noEmit`): **`0` errors** (exit code `0`).
- **PostgreSQL Live 20-Thread Test**: **NOT DONE** (`eval_4_pg_conn.txt`, `part_a8_pg_status.txt`).
