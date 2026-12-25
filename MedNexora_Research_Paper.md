# MedNexora: An Empirical Evaluation of a Multi-Portal Outpatient Navigation, Waiting-Time Prediction, and Emergency Coordination Architecture

**Abstract** — Outpatient healthcare networks across India face fragmented specialty routing, non-adaptive waiting-time communication, front-desk concurrency conflicts across online and walk-in desks, and linguistic accessibility barriers. This paper presents **MedNexora**, an AI-driven four-portal platform uniting Patient Navigation (Port 3000), Doctor Operations (Port 3001, 12 modules), Admin Governance (Port 3002, 16 modules), and Receptionist Coordination (Port 3003) over a single FastAPI (`179` paths, `192` operations) and `42`-table SQLAlchemy architecture backing `143` hospitals across `7` Indian cities and `29` languages. Rather than reporting idealized metrics alone, we present a rigorous empirical audit spanning every AI and transactional subsystem. On the `466`-row chronological outpatient waiting-time test set (`3,101` total synthetic logs: `2,170` train / `465` validation / `466` test), standalone **Gradient Boosting** achieves **4.9743 min** MAE (`RMSE = 6.8749` min, `R² = 0.7509`), outperforming the deterministic **Schedule Baseline** (`MAE = 11.0170` min, `RMSE = 14.1873` min, `R² = -0.0610`), Linear Regression (`7.3262` min MAE, `R² = 0.5379`), Random Forest (`5.1356` min MAE, `R² = 0.7191`), PyTorch LSTM (`8.5334` min MAE row-window; `8.8026` min chronological window), and the deployed **Full Hybrid Ensemble** (`0.45 * Base + 0.35 * GBR + 0.20 * LSTM` with queue bounds: `MAE = 7.6408` min, `RMSE = 9.7681` min, `R² = 0.4970`). Auditing the TF-IDF + `LinearSVC` Clinical Triage Engine (`433` health issues, `1,299` train / `433` validation templates) reveals `0` exact string duplicates yet `100.0%` (`433/433`) source-issue and verbatim `90`-character symptom-prefix overlap (`239/433` with `SequenceMatcher >= 0.80`), explaining why internal `100.0%` template validation drops to **`30.00%` (`30/100`)** strict accuracy (**`32.00%`** clinically plausible) on `100` newly authored everyday patient queries (`0` CSV 6-gram overlaps). Finally, because PostgreSQL is unavailable on the evaluation host (`Connection refused 10061`) and the server runs on its SQLite fallback, a `20`-thread simultaneous single-slot booking stress test exposes `7/20` (`UnifiedAppointmentEngine`) and `14/20` (`AppointmentScheduler`) race double-bookings caused by SQLite ignoring `SELECT ... FOR UPDATE`. We conclude with a complete implementation maturity taxonomy and concrete architectural remedies.

**Keywords** — Healthcare Information Systems, Waiting-Time Prediction, Gradient Boosting, Recurrent Neural Networks, Clinical NLP Generalization, Concurrency Control, Multilingual Telehealth.

---

## I. Introduction

Outpatient departments (OPDs) in urban multi-hospital networks routinely suffer from compound coordination failures. Patients struggle to match colloquial symptoms to appropriate clinical specialists, experience opaque waiting-room delays when emergency cases or consultation overruns occur, and encounter language barriers in English-centric interfaces. Concurrently, hospital reception desks process counter reservations, walk-in arrivals, urgent requests, and online portal bookings simultaneously—creating race conditions when database-level row locking is absent.

We present **MedNexora**, an integrated four-portal outpatient assistance platform designed around four engineering pillars:

1. **Unified Four-Portal Relational Core**: Independent web interfaces for Patients (`3000`), Doctors (`3001`), Administrators (`3002`), and Receptionists (`3003`) orchestrated through a Node.js proxy and a shared `192`-operation FastAPI REST/SSE backend (`42` tables).
2. **Clinical & Prescription NLP Pipelines**: Word- and character-*n*-gram TF-IDF + `LinearSVC` classifiers built over `health_issues_433.csv` (`433` issues across `21` departments) and `prescription_medicine_433.csv` (`14` medicine categories, `9` safety rules), paired with GPT-4o-mini / Windows WinRT OCR prescription digitization.
3. **Emergency-Aware Triad Waiting-Time Suite**: Joint prediction of *Waiting Time*, *Consultation Duration*, and *Total Hospital Stay* over `17` operational queue/clinician features using deterministic baselines, tree ensembles, and PyTorch sequence models (`LSTM`/`GRU`), updated dynamically via Server-Sent Events (SSE).
4. **Safety-Constrained Multilingual & Emergency Workflow**: UI and guidance support for `29` Indian languages and a `16`-category GPS Emergency Assistance system enforcing non-autonomous clinical governance (receptionists cannot triage; national helpline `112` disclaimers explicitly distinguish hospital coordination from ambulance dispatch).

Unlike papers that present only internal validation splits, this study empirically stress-tests **MedNexora** as-deployed—quantifying ensemble vs. base-model trade-offs, uncovering synthetic template leakage in clinical triage, testing everyday out-of-distribution language robustness, and executing a 20-thread simultaneous slot-booking race test.

---

## II. Related Work

Prior medical informatics literature addresses clinical text routing via Support Vector Machines [1], outpatient scheduling under stochastic service times [2], and machine learning for hospital queue waiting-time estimation [3], [5]. Gradient-boosted trees [5] capture non-linear queueing interactions (clinician tardiness, emergency interruptions, queue depth), whereas recurrent architectures such as LSTM [4] and GRU model sequential drift across shifts. Most academic studies evaluate prediction models in isolation rather than auditing their behavior inside a deployed ensemble formula alongside deterministic schedule heuristics, nor do they benchmark clinical NLP classifiers on colloquial patient queries free of dataset template overlap. Our empirical evaluation bridges this gap.

---

## III. System Architecture & Technology Stack

MedNexora runs on a decoupled Node.js multi-portal gateway (`multi-portal-server.mjs`), FastAPI (`0.142.2`) backend (Port `8000`), and SQLAlchemy (`2.1.3`) ORM configured with PostgreSQL primary (`localhost:5432`) and automatic SQLite fallback (`ALLOW_SQLITE_FALLBACK = True`, active `mednexora_dev.db`).

| System Layer | Implementation Stack & Observed Versions | Repository Footprint |
|---|---|---|
| **Frontend Clients** | Next.js (`16.3.8`, Turbopack), React, TypeScript, Tailwind CSS | `97` `.ts`/`.tsx` files (`frontend/`) |
| **Multi-Portal Gateway** | `multi-portal-server.mjs` HTTP + HMR WebSocket Router | 4 ports (`3000`–`3003`) |
| **Backend API & SSE** | FastAPI `0.142.2`, PyJWT (`HS256`), `bcrypt` | `77` `.py` files; `179` paths / `192` ops |
| **Persistence Layer** | SQLAlchemy `2.1.3` (PostgreSQL configured; SQLite active fallback) | `42` relational tables |
| **AI / ML / DL** | `scikit-learn 1.9.1`, `torch 2.14.1+cpu`, `pandas 3.0.6`, `gpt-4o-mini`, WinRT OCR | `15` wait artifacts + `2` NLP pickles |
| **Geospatial & Comms** | OpenStreetMap Nominatim/Overpass, Twilio driver (configured in `.env`), Haversine | Live OSM + `143`-hospital DB fallback |

### Four-Portal Functional Responsibilities
- **Patient Portal (`3000`)**: Symptom triage, GPS/manual location resolution, OSM hospital discovery, `8`-minute slot holds, TimeTrix SSE wait tracking, NexoraLens OCR converter, chronological e-Rx view, post-consultation feedback, and `16`-category Emergency SOS (`112` warning banner).
- **Doctor Portal (`3001`, 12 Modules)**: Real-time KPIs, authorized EHR timeline, appointment & clinician urgent-approval queue, break/holiday/leave schedule, AI Waiting-Time Suite, Emergency Triage (`8` canonical states), e-Rx authoring with DDI/allergy alerts, clinical RAG assistant, reports, notifications, profile, and settings.
- **Admin Console (`3002`, 16 Modules)**: Role-based access (`6` presets, `15` permissions), hospital & doctor verification, privacy-scoped patient directory (clinical records excluded), cross-hospital appointment administration, read-only AI/ML monitoring, emergency metrics, consultation fee schedules (no payment gateway), announcements, complaints, settings, receptionist provisioning, and `AdminAuditLog`.
- **Receptionist Portal (`3003`)**: Hospital-isolated counter operations (`REC1001`–`REC1004`), mobile-deduplicated patient onboarding, unified `ONLINE`/`OFFLINE`/`WALK_IN`/`URGENT` scheduling, live check-in & queue tokens, emergency arrival coordination (no clinical triage authority), fee slips, and reports.

---

## IV. Datasets & Knowledge Engineering

1. **Multi-Hospital Directory (`mednexora_dev.db`)**: Contains **143** hospitals spanning **7** Indian cities (`Coimbatore`, `Chennai`, `Madurai`, `Bengaluru`, `Kochi`, `Nellore`, `Tirupati`) and **4** states (`Tamil Nadu`, `Karnataka`, `Kerala`, `Andhra Pradesh`), with **2,634** department records, **15,453** treatments, and **38,539** hospital-health-issue links (`HospitalHealthIssue`).
2. **Clinical & Medication Knowledge Corpora**: `health_issues_433.csv` covers **433** conditions across **22** categories mapped to **21** hospital departments (`resolve_department`). `prescription_medicine_433.csv` covers all **433** issues across **14** medicine categories alongside **9** safety rules (`medicine_safety_guide.json`).
3. **Chronological Outpatient Queue Dataset (`3,101` Logs)**: Synthesized by `SyntheticQueueDataGenerator` across 12 specialist profiles and 21 calendar days (`is_synthetic = True`), partitioned strictly chronologically into **2,170** training (`70%`), **465** validation (`15%`), and **466** holdout test (`15%`, timestamps `2026-09-18T10:20:00` to `2026-09-21T14:00:00`; test wait target `min = 0.00`, `mean = 10.75`, `std = 13.77`, `max = 57.90` min).
4. **Multilingual Catalog**: Covers **29** languages (`indian_languages.py`: English, 22 Eighth Schedule languages, and 6 additional regional languages) via Markdown-preserving UI translation over unofficial public Google Translate endpoints with English fallback.

---

## V. Methodology & Formulations

### A. Clinical Triage & Split Construction Audit
`ClinicalIntelligenceEngine` pairs a `FeatureUnion` vectorizer—word `(1,2)`-grams (`max_features=12000`, English stopwords) concatenated with character `wb` `(3,5)`-grams (`max_features=15000`)—with a `LinearSVC(C=1.5)` classifier and cosine-similarity ranking boosted by `SYMPTOM_SYNONYMS` (`12` bonus on classifier department alignment). Critically, inspection of `ClinicalIntelligenceEngine.train_and_save()` reveals that all **1,299** training texts (`3` variants $\times$ `433` issues) and **433** validation texts (`1` template $\times$ `433` issues) are generated deterministically from the **exact same `433` CSV rows**:

- *Train Variant 0*: `"{hi}. {hi}. {common_symptoms}"`
- *Train Variant 1*: `"I have {hi.lower()} and {common_symptoms[:140]}"`
- *Train Variant 2*: `"Experiencing {hi.lower()} symptoms in {category.lower()}"`
- *Validation Template*: `"Patient facing {hi} with {common_symptoms[:90]}"`

Section VI-B quantifies the resulting template leakage and its impact on unseen colloquial queries.

### B. Hybrid Triad Waiting-Time Engine (`HybridWaitingTimeEngine`)
`FeatureEngineeringService` extracts `17` non-clinical operational features (`patients_ahead`, `queue_position`, `doctor_scheduled_minutes_remaining`, `doctor_delay_minutes`, `is_doctor_emergency_duty`, `is_consultation_in_progress`, `current_consultation_elapsed_minutes`, `hist_avg_consultation_duration`, `recent_3_avg_duration`, `emergency_cases_ahead`, `completed_today_count`, `cancelled_or_noshow_today_count`, `scheduled_appointment_duration`, `day_of_week`, `hour_of_day`, `minute_of_day`, `doctor_workload_ratio`). Three sklearn targets (`waiting_time`, `avg_time`, `total_time`) and two 2-layer PyTorch recurrent networks (`QueueLSTMModel`, `QueueGRUModel`, `7` sequence features, `SEQ_LENGTH = 5`, `StandardScaler`) are persisted as static joblibs/checkpoints.

For queued appointments where `patients_ahead > 0`, `is_consultation_in_progress == 1`, or `emergency_cases_ahead > 0`, `HybridWaitingTimeEngine.predict()` synthesizes:

$$\hat{w}_{\text{raw}}(a) = 0.45\,B(a) + 0.35\,M_{\text{GBR}}(x_a) + 0.20\,D_{\text{LSTM}}(S_a)$$

$$\hat{w}(a) = \text{clip}\big(\hat{w}_{\text{raw}}(a),\; w_{\min},\; w_{\max}\big)$$

where $B(a)$ is the deterministic `BaselineWaitTimeEstimator` sum (`patients_ahead * type_dur + active_remaining + emergency_cases_ahead * 25.0`), $w_{\min} = \max(0, \text{patients\_ahead} \cdot \max(5.0, 0.45 \cdot \text{hist\_avg}))$, and $w_{\max} = \max(w_{\min}+12.0, 1.6 \cdot B(a)+10.0)$.

---

## VI. Empirical Results & Audit Findings

### A. Same-Split Waiting-Time Comparison (`n = 466` Chronological Test Set)

Table I compares the Schedule Baseline alone, Gradient Boosting alone, PyTorch sequence models, and the deployed Full Hybrid Ensemble evaluated identically across all `466` chronological holdout rows (`eval_1_2_raw.txt`, `paper_stats_raw.txt`).

| Target | Model / Configuration | Test $n$ | MAE (min) | RMSE (min) | $R^2$ | Within $\pm 5$m | Within $\pm 10$m |
|---|---|---|---|---|---|---|---|
| **Waiting Time** | Schedule Baseline alone (`BaselineWaitTimeEstimator`) | 466 | 11.0170 | 14.1873 | -0.0610 | — | — |
| | Linear Regression (`predict_single` rounded) | 466 | 7.3262 | 9.3632 | 0.5379 | 39.7% | 73.2% |
| | Random Forest (`predict_single` rounded) | 466 | 5.1356 | 7.2994 | 0.7191 | 60.1% | **86.7%** |
| | **Gradient Boosting alone (unrounded)** | 466 | 5.0335 | 6.8843 | 0.7502 | — | — |
| | **Gradient Boosting alone (`predict_single`)** | 466 | **4.9743** | **6.8749** | **0.7509** | **62.2%** | 86.1% |
| | PyTorch LSTM (5-step row window) | 466 | 8.5334 | 11.6883 | 0.2799 | — | — |
| | PyTorch LSTM (chronological sliding window) | 461 | 8.8026 | 11.8162 | 0.2700 | 42.5% | 68.1% |
| | PyTorch GRU (chronological sliding window) | 461 | 8.6990 | 11.6107 | 0.2952 | 43.4% | 65.9% |
| | **Full Hybrid (unbounded `0.45B + 0.35GBR + 0.20LSTM`)** | 466 | 7.6364 | 9.7664 | 0.4972 | — | — |
| | **Full Hybrid (`HybridWaitingTimeEngine` w/ bounds)** | 466 | **7.6408** | **9.7681** | **0.4970** | — | — |
| **Avg Consult** | **Linear Regression** | 466 | **3.3205** | **4.2051** | **0.7137** | **78.8%** | **98.3%** |
| | Random Forest | 466 | 3.4667 | 4.4214 | 0.6835 | 74.5% | 97.2% |
| | Gradient Boosting | 466 | 3.4233 | 4.3775 | 0.6898 | 75.5% | 97.6% |
| **Total Visit** | Linear Regression | 466 | 8.0768 | 9.9181 | 0.6017 | 33.0% | 68.5% |
| | Random Forest | 466 | 5.6564 | 7.7690 | 0.7556 | 57.9% | 83.3% |
| | **Gradient Boosting** | 466 | **5.1520** | **6.9582** | **0.8040** | **61.8%** | **86.7%** |

**Key Empirical Finding**: The deterministic **Schedule Baseline** fails to explain queue variance (`R² = -0.0610`, `MAE = 11.0170` min) because it omits nonlinear doctor tardiness and prior consultation duration drift. The deployed **Full Hybrid Ensemble** cuts MAE by **30.6%** relative to the Schedule Baseline (`11.0170` $\to$ `7.6408` min, `R² = 0.4970`), yet underperforms standalone **Gradient Boosting** (`MAE = 4.9743` min, `R² = 0.7509`) because assigning `45%` fixed weight to the linear baseline and `20%` to the weaker LSTM (`R² = 0.2799`) dilutes tabular tree accuracy in exchange for monotonic queue-length anchoring.

#### Age Subgroup Performance (`GradientBoostingRegressor`, `n = 466`)
| Age Subgroup | $n$ | Wait MAE (Mean) | Consult MAE (Mean) | Total Stay MAE (Mean) |
|---|---|---|---|---|
| Pediatric (`<18`) | 40 | 3.84 (6.3) min | 2.98 (20.2) min | 3.39 (34.5) min |
| Young Adult (`18–35`) | 132 | 4.03 (8.7) min | 3.43 (17.8) min | 5.01 (34.0) min |
| Adult (`36–59`) | 198 | 5.60 (11.8) min | 3.44 (19.9) min | 5.78 (39.1) min |
| Senior (`>=60`) | 96 | 5.47 (13.2) min | 3.57 (21.0) min | 4.79 (41.4) min |

### B. Clinical Split Duplicate Audit (`1,299` Train vs. `433` Validation)
Although exact string duplicates (`0/433`) and case/punctuation-normalized exact duplicates (`0/433`) are zero between `train_X` (`1,299`) and `eval_X` (`433`), string-similarity auditing confirms severe template overlap:
- **Source-Row & Prefix Leakage**: **433 / 433 (100.0%)** validation queries share the exact CSV Health Issue title AND the exact **90-character `common_symptoms[:90]` prefix** verbatim with at least one training sample.
- **Near-Duplicate Density**: **239 / 433 (55.2%)** exhibit `SequenceMatcher >= 0.80`, **69 / 433 (15.9%)** reach `>= 0.85`, and **17 / 433 (3.9%)** reach `>= 0.90` (mean max `SequenceMatcher = 0.8090`, mean max token Jaccard `= 0.6616`).
- Consequently, the cached **100.0%** department accuracy (`99.54%` Top-1 recall, `100.0%` Top-3 recall) measures template memorization rather than out-of-distribution generalization. Parallel internal metrics for `DigitalPrescriptionEngine` (`433` issues, `14` categories) similarly reflect same-corpus evaluation (`100.0%` category accuracy, `96.54%` Top-1 recall, `99.31%` Top-3 recall).

### C. Unseen Everyday Patient-Language Query Evaluation (`n = 100`)
To measure genuine colloquial generalization, we authored **100** everyday patient-language symptom queries across all **21** departments and verified **0** verbatim 6-gram overlaps with `health_issues_433.csv` (`eval_3_raw.txt`):
- **Final Hybrid `ClinicalIntelligenceEngine.analyze()` Strict Accuracy**: **`30 / 100 (30.00%)`** (`70` mismatches).
- **Pure `LinearSVC` Classifier Strict Accuracy**: **`31 / 100 (31.00%)`**.
- **Clinically Plausible (including overlapping-specialty aliases)**: **`32 / 100 (32.00%)`**.

Failure analysis exposes systematic TF-IDF keyword collisions caused by CSV boilerplate: temporal words like `"night"` repeatedly triggered `"Leg cramps at night"` (`Orthopedics`) on asthma orthopnea, insomnia, nocturia, tinnitus, and croup queries; `"heavy"` triggered `"Heavy menstrual bleeding"` on exertional angina; `"eye"`/`"urine"` caused jaundice to match `"Blood in urine"`; and febrile infectious complaints defaulted to `"Fever"` (`General Medicine`) rather than `Infectious Diseases`.

### D. PostgreSQL Reachability & 20-Thread Concurrent Booking Race Test
Direct TCP and `psycopg2` connection attempts to `postgresql://postgres:postgres@localhost:5432/mednexora_db` failed (`Connection refused (0x0000274D/10061)` on both `::1:5432` and `127.0.0.1:5432`), confirming PostgreSQL is not running on the host and MedNexora executes via its `mednexora_dev.db` SQLite fallback. Running an isolated **20-thread** simultaneous barrier stress test (`ThreadPoolExecutor(max_workers=20)`) against a single `capacity = 1` slot on the active SQLite ORM yielded:
- **`UnifiedAppointmentEngine.book_appointment` (`.with_for_update()`)**: **7 / 20 threads succeeded**, inserting **7 conflicting `Appointment` rows** for one slot while `13` raised `HTTP 409`; `AppointmentSlot.booked_count` overwrote to `1`.
- **`AppointmentScheduler.confirm_booking` (`/api/v1/appointments/book`)**: **14 / 20 threads succeeded**, inserting **14 conflicting `Appointment` rows** for one slot while `6` were rejected; `booked_count` overwrote to `1`.

Because SQLite ignores `SELECT ... FOR UPDATE`, check-then-act locking fails under true concurrency unless either PostgreSQL row locking is active or booking executes an atomic conditional `UPDATE appointment_slots SET booked_count = booked_count + 1 WHERE id = :id AND booked_count < capacity AND status = 'AVAILABLE'` paired with a partial unique index.

### E. Implementation Maturity Audit (Works / Partly Works / Mock)

| Subsystem / Feature | Observed Classification | Empirical Evidence |
|---|---|---|
| 4-Portal Proxy, JWT/bcrypt Auth, RBAC, 42-Table Schema | **Works** | Verified live across Ports `3000`–`3003`, `:8000`, `179` paths |
| 143 Hospitals & 433-Issue Clinical/Rx Datasets | **Works** | Verified DB counts (`2,634` depts, `38,539` mappings, `9` safety rules) |
| Sequential Appointment, e-Rx, Admin & Emergency Workflows | **Works** | Verified end-to-end state machines & role restrictions |
| Concurrent Double-Booking Prevention (`20` threads) | **Partly Works** | PG unreachable (`10061`); SQLite allows `7/20` & `14/20` races |
| Waiting-Time Prediction (`HybridWaitingTimeEngine`) | **Partly Works** | Synthetic training; Hybrid `7.64m` MAE worse than GBR `4.97m` |
| Clinical Triage (`ClinicalIntelligenceEngine`) | **Partly Works** | `100.0%` leaked template val vs `30.00%` on `100` colloquial queries |
| SMS OTP (`OtpService`) | **Partly Works** | `SMS_PROVIDER=twilio` + creds in `.env`; live SMS unverified |
| OpenAI GPT-4o-mini Copilot & NexoraLens OCR | **Partly Works** | Key set in `.env`; falls back to rule-based RAG & WinRT OCR |
| 29-Language Translation & Location Discovery | **Partly Works** | No Google Maps key; relies on OSM & public Google Translate |
| Feedback Sentiment Analysis (`FeedbackSentimentService`) | **Partly Works** | Lexicon-weighted heuristic scorer rather than trained ML |
| Online Payment Gateway / Billing Checkout | **Mock / Unintegrated** | `"payment_gateway_integrated": False`; fee schedules only |
| Live 112 Ambulance CAD Dispatch | **Mock / Unintegrated** | Advisory `112` banner; in-app hospital status tracking only |

---

## VII. Limitations & Concrete Engineering Priorities

1. **Retrain Clinical Triage on Colloquial Data Without Leakage**: Replace template cloning with patient-authored paraphrases split strictly by disjoint `issue_no` groups, or use medical sentence embeddings / LLM structured routing rather than raw TF-IDF similarity.
2. **Database-Agnostic Atomic Slot Updates & Hybrid Weight Rebalancing**: Replace check-then-act locking with atomic conditional `UPDATE ... WHERE booked_count < capacity` (and require PostgreSQL in production), and reduce the `0.45` baseline blend weight (or constrain bounds around `MLModelManager` GBR) to restore the `4.97` min MAE regime.
3. **Real Hospital Operational Data Calibration**: Transition waiting-time models from the `3,101`-row synthetic simulator (`is_synthetic = True`) to de-identified real timestamps recorded in `waiting_time_actuals`.

---

## VIII. Conclusion

**MedNexora** demonstrates a complete four-portal outpatient ecosystem integrating hospital discovery across `143` facilities, unified appointment pipelines, `29`-language UI support, digital prescriptions, emergency coordination, and machine-learning waiting-time forecasting within a single `42`-table relational backend. Equally important, our unvarnished empirical audit exposes critical gaps hidden by standard prototype reporting: a `30.6%` MAE gain by the Hybrid Wait Engine over a `11.02` min schedule baseline (`7.64` min vs. `11.02` min) nonetheless trails standalone Gradient Boosting (`4.97` min MAE, `R² = 0.7509`); internal `100.0%` clinical validation suffers from `100.0%` source-issue and `90`-character prefix overlap and drops to `30.00%` (`30/100`) on genuine everyday patient queries; and SQLite development fallback fails under `20`-thread slot contention (`7/20` and `14/20` duplicate bookings). Addressing these three measurable gaps—disjoint paraphrased triage training, atomic slot decrements, and real-world queue calibration—defines a clear, evidence-based roadmap from working multi-portal prototype to clinical production readiness.

---

## References
1. T. Joachims, "Text categorization with Support Vector Machines: Learning with many relevant features," in *Proc. ECML*, pp. 137–142, 1998.
2. T. Cayirli and E. Veral, "Outpatient scheduling in health care: A review of literature," *Production and Operations Management*, vol. 12, no. 4, pp. 519–549, 2003.
3. C. Curtis, C. Liu, T. J. Bollerman, and O. S. Pianykh, "Machine learning for predicting patient wait times and appointment delays," *Journal of the American College of Radiology*, vol. 15, no. 9, pp. 1310–1316, 2018.
4. S. Hochreiter and J. Schmidhuber, "Long short-term memory," *Neural Computation*, vol. 9, no. 8, pp. 1735–1780, 1997.
5. J. H. Friedman, "Greedy function approximation: A gradient boosting machine," *Annals of Statistics*, vol. 29, no. 5, pp. 1189–1232, 2001.
6. K. Cho et al., "Learning phrase representations using RNN encoder–decoder for statistical machine translation," in *Proc. EMNLP*, 2014 (GRU architecture).
7. MedNexora Empirical Evaluation Logs (`2026-12-25`), saved verbatim in workspace: `evaluation_outputs/eval_1_2_raw.txt`, `evaluation_outputs/eval_3_raw.txt`, `evaluation_outputs/eval_3_100_queries.json`, `evaluation_outputs/eval_4_pg_conn.txt`, `evaluation_outputs/eval_4_5_raw.txt`, `evaluation_outputs/eval_5_feature_audit.txt`, and `evaluation_outputs/paper_stats_raw.txt`.
