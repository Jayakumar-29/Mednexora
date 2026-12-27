# 05 – Algorithms, Formulas & Real Code Extracts (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

---

## 1. Pre-Classifier Red-Flag & Self-Harm Crisis Screening
- **Location**: `backend/app/ai/clinical_engine.py` (`CRISIS_PATTERNS`, `RED_FLAG_RULES`, `detect_red_flag_emergency`)
- **Rule Order**: Runs **before** embedding classification so critical patterns are never masked by low-confidence thresholds or classifier errors. Supports bidirectional word order for stroke (`face.*droop|droop.*face`, `(slur|garbled).*speech|speech.*(slur|garbled)`, one-sided weakness), chest pain, breathing distress, burns, poisoning/overdose, anaphylaxis, unconsciousness/seizures, and self-harm (`Tele-MANAS 14416 & Emergency 112`).

```text
ALGORITHM RedFlagAndCrisisScreen(query):
  text <- strip(query).lower()
  IF matches any pattern in CRISIS_PATTERNS:
    RETURN {department="Neurology & Psychiatry", is_emergency=True, is_crisis=True, helpline="Tele-MANAS 14416 & Emergency 112"}
  FOR rule IN RED_FLAG_RULES:
    IF matches any regex in rule.patterns:
      RETURN {department=rule.department, category=rule.category, is_emergency=True, is_crisis=False}
  RETURN None
```

**Real Code Extract** (`backend/app/ai/clinical_engine.py`, lines 182–193):
```python
    {
        "category": "Stroke Signs / Acute Neurological Deficit",
        "department": "Neurology & Psychiatry",
        "preferred_issue": "Migraine",
        "patterns": [
            r"\bstroke\b",
            r"\b(?:face|facial)\b.*\bdroop(?:ing|ed|s)?\b|\bdroop(?:ing|ed|s)?\b.*\b(?:face|facial)\b",
            r"\b(?:slur(?:red|ring)?|garbled)\b.*\bspeech\b|\bspeech\b.*\b(?:slur(?:red|ring)?|garbled)\b",
            r"\b(?:sudden|acute)\s*(?:trouble|difficulty|inability|loss)\s*(?:of\s+)?(?:speaking|talking|speech|seeing)\b",
            r"\bparalys\w*\b",
```

---

## 2. Multilingual Clinical Symptom Triage & Low-Confidence Follow-Up
- **Location**: `backend/app/ai/clinical_engine.py` (`ClinicalIntelligenceEngine`)
- **Features & Settings**:
  - Encoder: `paraphrase-multilingual-MiniLM-L12-v2` (`384-d`, L2-normalized)
  - Classifier: `LogisticRegression(C=6.0, max_iter=1500, class_weight="balanced", random_state=42)` across `21` departments (`1,192` training rows including `163` everyday/multilingual examples + `433` CSV issue descriptions)
  - Validation-selected thresholds (`tune_triage_threshold.py`): `LOW_CONFIDENCE_PROB_THRESHOLD = 0.28`, `LOW_CONFIDENCE_SIM_THRESHOLD = 0.50` (gated by `top_prob < 0.55`), `LOW_CONFIDENCE_MARGIN_THRESHOLD = 0.08` (when `top_prob < 0.40`), plus `_VAGUE_NON_SPECIFIC_PATTERNS`.
  - Condition score: $\text{score}_i = 100 \cdot \cos(\mathbf{e}_q, \mathbf{e}_i) + 25\cdot\mathbb{I}[\text{dept}_i = \text{detected}] + 45\cdot\mathbb{I}[\text{redflag\_match}_i]$.

```text
ALGORITHM AnalyzeSymptoms(query):
  red_flag <- RedFlagAndCrisisScreen(query)
  q_emb <- L2Normalize(MiniLM_Encode(query))
  probs <- LogReg.predict_proba(q_emb)
  top_prob, second_prob <- top 2 sorted probs; margin <- top_prob - second_prob
  max_sim <- max(cosine_similarity(q_emb, issue_embeddings_433))
  IF red_flag is not None:
    detected_dept <- red_flag.department; needs_follow_up <- False
  ELSE IF top_prob < 0.28 OR (top_prob < 0.55 AND max_sim < 0.50) OR (top_prob < 0.40 AND margin < 0.08) OR matches_vague(query):
    detected_dept <- "General Medicine"; needs_follow_up <- True
  ELSE:
    detected_dept <- argmax_dept(probs); needs_follow_up <- False
  Rank all 433 issues by combined cosine + department bonus and return top match + related 4
```

**Real Code Extract** (`backend/app/ai/clinical_engine.py`, lines 787–796):
```python
            is_low_conf = (
                top_prob < cls.LOW_CONFIDENCE_PROB_THRESHOLD
                or (top_prob < 0.55 and max_issue_sim < cls.LOW_CONFIDENCE_SIM_THRESHOLD)
                or (top_prob < 0.40 and margin < cls.LOW_CONFIDENCE_MARGIN_THRESHOLD)
                or is_vague_phrasing
            )
            if is_low_conf:
                detected_dept = "General Medicine"
                needs_follow_up = True
                follow_up_question = _generate_followup_question(top_dept, second_dept)
```

---

## 3. Waiting-Time Prediction (Live Gradient Boosting + Schedule Fallback)
- **Location**: `backend/app/ai/waiting_time/` (`features.py`, `ml_models.py`, `hybrid_engine.py`, `baseline_estimator.py`)
- **Features (`17` operational inputs)**: `patients_ahead`, `queue_position`, `doctor_scheduled_minutes_remaining`, `doctor_delay_minutes`, `is_doctor_emergency_duty`, `is_consultation_in_progress`, `current_consultation_elapsed_minutes`, `hist_avg_consultation_duration`, `recent_3_avg_duration`, `emergency_cases_ahead`, `completed_today_count`, `cancelled_or_noshow_today_count`, `scheduled_appointment_duration`, `day_of_week`, `hour_of_day`, `minute_of_day`, `doctor_workload_ratio`.
- **Hyperparameters**: `GradientBoostingRegressor(n_estimators=100, learning_rate=0.08, max_depth=5, random_state=42)`.
- **Confidence Band Formula**: $\text{err} = \max(2.0,\ \text{round}(0.15 \cdot \hat{y}, 1))$, $\text{CI}_{\text{low}} = \max(0.0,\ \hat{y} - \text{err})$, $\text{CI}_{\text{high}} = \hat{y} + \text{err} + 2.0$.
- **Triad Average Calibration**: $\text{avg\_time} = 0.55 \cdot \hat{y}_{\text{gbr\_avg}} + 0.45 \cdot \bar{d}_{\text{dataset\_dept\_type}}$.

```text
ALGORITHM PredictWaitingTime(appointment_id):
  baseline <- BaselineWaitTimeEstimator.calculate_estimate(appointment_id)
  features <- FeatureEngineeringService.extract_features_for_appointment(appointment_id)
  IF apt.status == IN_CONSULTATION: RETURN 0.0
  IF patients_ahead == 0 AND not is_consultation_in_progress AND emergency_cases_ahead == 0: RETURN 0.0
  TRY:
    wait_min <- GBR_WaitingTime.predict(features)
    method <- "GRADIENT_BOOSTING"
  CATCH:
    wait_min <- baseline.estimated_wait_minutes
    method <- "SCHEDULE_BASELINE_FALLBACK"
  avg_time, total_time <- calibrated Triad GBR predictions
  RETURN rounded estimates, CI bounds, patients_ahead, and persist WaitingTimePrediction
```

**Real Code Extract** (`backend/app/ai/waiting_time/hybrid_engine.py`, lines 113–133):
```python
            if preferred_model == "BASELINE":
                final_estimate = base_mins
                method = "SCHEDULE_BASELINE"
            elif preferred_model in ["LSTM", "GRU"]:
                if dl_pred is not None:
                    final_estimate = dl_pred
                    method = preferred_model
                else:
                    final_estimate = base_mins
                    method = "SCHEDULE_BASELINE_FALLBACK"
            elif ml_pred is not None:
                final_estimate = ml_pred
                method = "GRADIENT_BOOSTING" if preferred_model in ["HYBRID_ENSEMBLE", "GRADIENT_BOOSTING"] else preferred_model
            else:
                final_estimate = base_mins
                method = "SCHEDULE_BASELINE_FALLBACK"
```

---

## 4. Prescription Reading (NexoraLens OCR + 433 Catalog NLP)
- **Location**: `backend/app/services/prescription_converter_service.py`, `backend/app/ai/prescription_engine.py`
- **Pipeline**: Dual optical path (OpenAI `gpt-4o-mini` Vision JSON extractor when online + configured -> automatic fallback to Windows `Windows.Media.Ocr.OcrEngine` bicubic upscaled image OCR -> regex line parser & `MEDICINE_KNOWLEDGE_CATALOG` + TF-IDF `(word (1,2) + char_wb (3,5))` + `LinearSVC` catalog mapper).

```text
ALGORITHM ConvertPrescriptionImage(image_bytes):
  TRY: structured_json <- CallOpenAIVision("gpt-4o-mini", base64(image_bytes))
  CATCH: structured_json <- None
  IF structured_json is empty:
    scaled_png <- BicubicScaleToMinWidth(image_bytes, 1400px)
    raw_text <- InvokeWinRtOcr(scaled_png)
    IF len(raw_text) < 25: raw_text <- TryInvertedGrayscaleOcr(scaled_png)
    parsed_lines <- RegexExtractDosageFrequencyDuration(raw_text)
    FOR line IN parsed_lines:
      match <- match_medicine_catalog(line) OR DigitalPrescriptionEngine.match(line)
  RETURN patient-friendly medicine schedule, timing grid, meal relation, and cautions
```

**Real Code Extract** (`backend/app/services/prescription_converter_service.py`, lines 66–81):
```python
    $scaled = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($scaled)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.DrawImage($src, 0, 0, $w, $h)
    $g.Dispose()
    $scaled.Save($scaledPath, [System.Drawing.Imaging.ImageFormat]::Png)

    $primaryText = Invoke-OcrOnFile $scaledPath
    if ($primaryText.Length -ge 25) {
        Write-Output $primaryText
        return
```

---

## 5. Hospital Geolocation & Clinical Match Ranking
- **Location**: `backend/app/services/hospital_service.py` (`haversine_distance`, `compute_clinical_match_score`)
- **Formulas**:
  - Haversine great-circle distance: $d = 2R\operatorname{atan2}(\sqrt{a}, \sqrt{1-a})$, where $R = 6371.0\text{ km}$, $a = \sin^2(\Delta\phi/2) + \cos\phi_1\cos\phi_2\sin^2(\Delta\lambda/2)$.
  - Ranking score combines: hospital-type affinity (+10..+24), high-acuity emergency/ICU match (+32 / -22 mismatch), verification flag (+12), SHA-256 deterministic per-`(specialty, issue_no, hospital)` tie-break (`0.00–47.99`), minus $1.4 \times \min(d, 100)$.

```text
ALGORITHM RankHospitals(hospitals, patient_lat, patient_lon, specialty, issue_no, is_high_acuity):
  FOR h IN hospitals:
    dist_km <- haversine_distance(patient_lat, patient_lon, h.latitude, h.longitude)
    score <- BaseSpecialtyAndDepartmentScore(h, specialty)
    IF is_high_acuity AND (h.emergency_available OR h.icu_available): score += 32.0
    score += DeterministicHashOffset(specialty, issue_no, h.code)   # 0..47.99
    score -= min(dist_km, 100.0) * 1.4
  RETURN hospitals sorted DESC by score, then ASC by dist_km
```

**Real Code Extract** (`backend/app/services/hospital_service.py`, lines 127–156):
```python
    affinity_seed = f"{spec_lower}|{issue_no}|{hospital_key}".encode("utf-8")
    digest = hashlib.sha256(affinity_seed).digest()
    deterministic_issue_fit = (int.from_bytes(digest[:4], "big") % 4800) / 100.0
    score += deterministic_issue_fit

    if distance_km is not None:
        score -= min(float(distance_km), 100.0) * 1.4
    return round(score, 3)

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (math.sin(d_lat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(R * c, 2)
```

---

## 6. Post-Consultation Feedback Scoring & Individual Doctor Rating
- **Location**: `backend/app/services/feedback_service.py`
- **Formula**: Starts every unrated doctor at `0.0`; strictly gates feedback on `Appointment.status == COMPLETED`. Polarity score blends star ratings ($0.72 \cdot r_{\text{overall}} + 0.28 \cdot r_{\text{wait}}$ scaled to `0–100`) plus lexicon net count $6.5 \times (\text{pos\_hits} - \text{neg\_hits})$ clamped to `[8.0, 99.0]`.

```text
ALGORITHM ScoreFeedbackAndDoctorAverage(appointment_id, rating, wait_rating, comment):
  ASSERT appointment.status == COMPLETED AND no duplicate feedback for appointment_id
  pos_hits <- count(tokens(comment) intersect POSITIVE_WORDS)
  neg_hits <- count(tokens(comment) intersect NEGATIVE_WORDS)
  score <- clamp(((0.72*rating + 0.28*wait_rating) / 5.0 * 100.0) + 6.5*(pos_hits - neg_hits), 8.0, 99.0)
  label <- "NEEDS_ATTENTION" if (rating <= 2 OR score < 48) else ("POSITIVE" if rating >= 4 and score >= 68 else "NEUTRAL")
  Save HospitalFeedback; Doctor average rating = AVG(HospitalFeedback.rating WHERE doctor_id == d.id)
```

**Real Code Extract** (`backend/app/services/feedback_service.py`, lines 66–77):
```python
        wait_val = float(wait_time_rating if wait_time_rating is not None else rating)
        base_score = ((float(rating) * 0.72) + (wait_val * 0.28)) / 5.0 * 100.0
        lex_shift = (pos_hits - neg_hits) * 6.5
        score = round(max(8.0, min(99.0, base_score + lex_shift)), 1)

        if rating <= 2 or (neg_hits >= 2 and rating <= 3) or score < 48.0:
            sentiment = "NEEDS_ATTENTION"
        elif rating >= 4 and neg_hits <= pos_hits and score >= 68.0:
            sentiment = "POSITIVE"
        else:
            sentiment = "NEUTRAL"
```

---

## 7. Shared Atomic Slot Booking, Cancelling & Rescheduling
- **Location**: `backend/app/ai/appointment_engine/slot_allocator.py`
- **Mechanism**: Conditional atomic SQL `UPDATE` predicate `booked_count < capacity` ensures strict mutual exclusion on both SQLite and PostgreSQL without separate locking services.

```text
ALGORITHM AtomicSlotReservation(slot_id, patient_id):
  BEGIN TRANSACTION
  updated <- SQL("UPDATE appointment_slots SET booked_count = booked_count + 1, "
                 "status = CASE WHEN booked_count + 1 >= capacity THEN 'BOOKED' ELSE 'AVAILABLE' END "
                 "WHERE id = :slot_id AND booked_count < capacity AND status IN ('AVAILABLE','HELD_BY_ME')")
  IF updated == 0: ROLLBACK; RAISE SlotConflictError
  INSERT Appointment, AppointmentQueue, AppointmentHistory, Notification; COMMIT
```

**Real Code Extract** (`backend/app/ai/appointment_engine/slot_allocator.py`, lines 49–77):
```python
    cond_stmt = (
        sa_update(AppointmentSlot)
        .where(
            AppointmentSlot.id == slot_id,
            AppointmentSlot.booked_count < AppointmentSlot.capacity,
            or_(
                AppointmentSlot.status == SlotStatus.AVAILABLE.value,
                and_(
                    AppointmentSlot.status == SlotStatus.HELD.value,
                    or_(
                        AppointmentSlot.held_by_patient_id == patient_id,
                        AppointmentSlot.held_until.is_(None),
                        AppointmentSlot.held_until <= now_cmp,
                    ),
                ),
            ),
        )
        .values(
            booked_count=AppointmentSlot.booked_count + 1,
            status=case(
                (AppointmentSlot.booked_count + 1 >= AppointmentSlot.capacity, SlotStatus.BOOKED.value),
                else_=SlotStatus.AVAILABLE.value,
            ),
            held_by_patient_id=None, held_until=None,
        )
    )
    return int(db.execute(cond_stmt).rowcount or 0)
```
