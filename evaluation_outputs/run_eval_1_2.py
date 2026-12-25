import json
import os
import re
import sys
import difflib
from collections import Counter

import joblib
import numpy as np
import torch
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.ai.waiting_time.synthetic_data_generator import SyntheticQueueDataGenerator
from app.ai.waiting_time.features import FeatureEngineeringService, APPOINTMENT_TYPE_DEFAULT_MINUTES
from app.ai.waiting_time.ml_models import MLModelManager

FEATURE_NAMES = FeatureEngineeringService.FEATURE_NAMES
from app.ai.waiting_time.dl_models import (
    DLModelManager,
    DL_MODELS_DIR,
    SEQUENCE_FEATURES,
    SEQ_LENGTH,
    QueueLSTMModel,
)
from app.ai.clinical_engine import ClinicalIntelligenceEngine, _build_training_texts


def eval_regression(y_true, y_pred):
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(np.sqrt(mean_squared_error(y_t, y_p)))
    r2 = float(r2_score(y_t, y_p))
    return {"mae": mae, "rmse": rmse, "r2": r2}


def compute_row_schedule_baseline(row) -> float:
    """
    Mirrors BaselineWaitTimeEstimator.calculate_estimate on tabular holdout test rows:
    queue_expected_minutes = patients_ahead * type_dur
    + active_remaining_minutes (if in consultation: max(2.0, type_dur - elapsed) if elapsed < type_dur else 5.0)
    + emergency_cases_ahead * 25.0
    """
    patients_ahead = float(row["patients_ahead"])
    in_prog = float(row["is_consultation_in_progress"])
    emerg = float(row["emergency_cases_ahead"])

    if patients_ahead == 0.0 and in_prog == 0.0 and emerg == 0.0:
        return 0.0

    app_type = str(row["appointment_type"])
    sched_dur = float(row["scheduled_appointment_duration"])
    type_dur = float(APPOINTMENT_TYPE_DEFAULT_MINUTES.get(app_type, sched_dur))

    queue_expected = patients_ahead * type_dur

    if in_prog == 1.0:
        elapsed = float(row["current_consultation_elapsed_minutes"])
        if elapsed >= type_dur:
            active_rem = 5.0
        else:
            active_rem = max(2.0, type_dur - elapsed)
        queue_expected += active_rem

    if emerg > 0.0:
        queue_expected += emerg * 25.0

    return float(max(0.0, round(queue_expected, 1)))


def run_item_1():
    print("=" * 80)
    print("ITEM 1: WAITING-TIME EVALUATION ON EXACT SAME 466-ROW CHRONOLOGICAL TEST SET")
    print("=" * 80)

    df = SyntheticQueueDataGenerator.generate_chronological_dataset()
    part = SyntheticQueueDataGenerator.divide_patient_dataset(df)
    test_df = part["test_df"].reset_index(drop=True)

    print(
        f"Dataset splits: total={part['total_records']}, "
        f"train={part['train_records']}, val={part['val_records']}, test={part['test_records']}"
    )
    print(f"Test timestamp range: {test_df['timestamp'].min()} -> {test_df['timestamp'].max()}")

    y_true = test_df["waiting_time"].to_numpy(dtype=float)

    # 1) Schedule Baseline
    y_base = np.array([compute_row_schedule_baseline(row) for _, row in test_df.iterrows()], dtype=float)

    # 2) Gradient Boosting (saved artifact)
    gbr = MLModelManager.load_target_model("GRADIENT_BOOSTING", "waiting_time")
    X_test = test_df[FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_gbr_raw = gbr.predict(X_test)
    y_gbr_single = np.array([max(0.0, round(float(p), 1)) for p in y_gbr_raw], dtype=float)

    # 3) LSTM sequence predictions (saved artifact, matching HybridWaitingTimeEngine 5-step window)
    scaler = joblib.load(os.path.join(DL_MODELS_DIR, "dl_scaler.joblib"))
    lstm = QueueLSTMModel(len(SEQUENCE_FEATURES))
    lstm.load_state_dict(
        torch.load(os.path.join(DL_MODELS_DIR, "lstm_model_v1.pt"), weights_only=True)
    )
    lstm.eval()

    y_dl = []
    for _, row in test_df.iterrows():
        seq_vec = [float(row[k]) for k in SEQUENCE_FEATURES]
        seq_window = [
            [max(0.0, v * (1.0 - 0.05 * (4 - i))) for v in seq_vec]
            for i in range(SEQ_LENGTH)
        ]
        scaled = scaler.transform(np.array(seq_window))
        x_tensor = torch.tensor(scaled, dtype=torch.float32).unsqueeze(0)
        with torch.no_grad():
            pred = lstm(x_tensor).item()
        y_dl.append(float(max(0.0, round(pred, 1))))
    y_dl = np.array(y_dl, dtype=float)

    # Sanity check first 3 rows directly against MLModelManager.predict_single & DLModelManager.predict_sequence
    for idx in range(3):
        row = test_df.iloc[idx]
        vec = [float(row[f]) for f in FEATURE_NAMES]
        assert abs(MLModelManager.predict_single("GRADIENT_BOOSTING", vec) - y_gbr_single[idx]) < 1e-6
        seq_vec = [float(row[k]) for k in SEQUENCE_FEATURES]
        seq_window = [[max(0.0, v * (1.0 - 0.05 * (4 - i))) for v in seq_vec] for i in range(5)]
        assert abs(DLModelManager.predict_sequence("LSTM", seq_window) - y_dl[idx]) < 1e-6

    # 4) Full Hybrid (deployed HybridWaitingTimeEngine logic)
    y_hybrid_deployed = []
    y_hybrid_unbounded = []
    for i, row in test_df.iterrows():
        patients_ahead = float(row["patients_ahead"])
        in_prog = float(row["is_consultation_in_progress"])
        emerg = float(row["emergency_cases_ahead"])
        base_m = float(y_base[i])
        ml_m = float(y_gbr_single[i])
        dl_m = float(y_dl[i])
        dataset_avg = float(row["hist_avg_consultation_duration"])

        if patients_ahead == 0.0 and in_prog == 0.0 and emerg == 0.0:
            y_hybrid_deployed.append(0.0)
            y_hybrid_unbounded.append(0.0)
        else:
            synthesized = (0.45 * base_m) + (0.35 * ml_m) + (0.20 * dl_m)
            min_bound = max(0.0, patients_ahead * max(5.0, dataset_avg * 0.45))
            max_bound = max(min_bound + 12.0, base_m * 1.6 + 10.0)
            final_est = round(float(max(min_bound, min(synthesized, max_bound))), 1)
            y_hybrid_deployed.append(final_est)
            y_hybrid_unbounded.append(round(float(synthesized), 1))

    y_hybrid_deployed = np.array(y_hybrid_deployed, dtype=float)
    y_hybrid_unbounded = np.array(y_hybrid_unbounded, dtype=float)

    results = {
        "Schedule Baseline alone": eval_regression(y_true, y_base),
        "Gradient Boosting alone (unrounded)": eval_regression(y_true, y_gbr_raw),
        "Gradient Boosting alone (predict_single rounded)": eval_regression(y_true, y_gbr_single),
        "LSTM sequence alone": eval_regression(y_true, y_dl),
        "Full Hybrid (unbounded 0.45 Base + 0.35 GBR + 0.20 LSTM)": eval_regression(y_true, y_hybrid_unbounded),
        "Full Hybrid (deployed HybridWaitingTimeEngine w/ queue bounds)": eval_regression(y_true, y_hybrid_deployed),
    }

    print("\nSummary Metrics on n=466 Holdout Test Set:")
    print(f"{'Model':<62} | {'MAE':>7} | {'RMSE':>7} | {'R^2':>8}")
    print("-" * 92)
    for name, m in results.items():
        print(f"{name:<62} | {m['mae']:>7.4f} | {m['rmse']:>7.4f} | {m['r2']:>8.4f}")

    print("\nTarget y_true summary stats (n=466):")
    print(
        f"min={y_true.min():.2f}, mean={y_true.mean():.2f}, std={y_true.std():.2f}, max={y_true.max():.2f}"
    )

    print("\nFirst 10 Test Rows Comparison:")
    for i in range(10):
        print(
            f"  Row {i}: true={y_true[i]:5.2f} | ahead={int(test_df.iloc[i]['patients_ahead'])} "
            f"| emerg={int(test_df.iloc[i]['emergency_cases_ahead'])} "
            f"| base={y_base[i]:5.1f} | gbr={y_gbr_single[i]:5.1f} | lstm={y_dl[i]:5.1f} "
            f"| hybrid={y_hybrid_deployed[i]:5.1f}"
        )

    return results


def normalize_text(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s


def token_set(s: str):
    return set(normalize_text(s).split())


def run_item_2():
    print("\n" + "=" * 80)
    print("ITEM 2: CLINICAL ENGINE 1,299 TRAIN / 433 VALIDATION TEXTS & DUPLICATE AUDIT")
    print("=" * 80)

    records = ClinicalIntelligenceEngine._load_csv()
    train_items = []
    val_items = []

    for rec in records:
        variants = _build_training_texts(rec)
        # First 3 variants from _build_training_texts go to train_X
        for v_idx, (v_txt, v_dept) in enumerate(variants[:3]):
            train_items.append({
                "issue_no": rec["issue_no"],
                "health_issue": rec["health_issue"],
                "variant_idx": v_idx,
                "text": v_txt,
                "dept": v_dept,
                "common_symptoms": rec["common_symptoms"],
            })
        # Separate template in train_and_save goes to eval_X
        val_items.append({
            "issue_no": rec["issue_no"],
            "health_issue": rec["health_issue"],
            "text": f"Patient facing {rec['health_issue']} with {rec['common_symptoms'][:90]}",
            "dept": rec["department_name"],
            "common_symptoms": rec["common_symptoms"],
        })

    print(f"Total CSV health issues: {len(records)}")
    print(f"Training texts count: {len(train_items)} (3 variants x {len(records)} rows)")
    print(f"Validation texts count: {len(val_items)} (1 template x {len(records)} rows)")

    print("\nExact Construction Templates:")
    print("  Train Variant 0: f\"{hi}. {hi}. {common_symptoms}\"")
    print("  Train Variant 1: f\"I have {hi.lower()} and {common_symptoms[:140]}\"")
    print("  Train Variant 2: f\"Experiencing {hi.lower()} symptoms in {category.lower()}\"")
    print("  (Note: Variant 3 generated by _build_training_texts is sliced out by variants[:3])")
    print("  Validation Text: f\"Patient facing {hi} with {common_symptoms[:90]}\"")

    print("\n10 Training Examples (first 10 entries in train_X):")
    for idx, item in enumerate(train_items[:10]):
        print(f"  [Train {idx:02d}] issue_no={item['issue_no']} (var={item['variant_idx']}) dept={item['dept']} -> {item['text']!r}")

    print("\n10 Validation Examples (first 10 entries in eval_X):")
    for idx, item in enumerate(val_items[:10]):
        print(f"  [Val   {idx:02d}] issue_no={item['issue_no']} dept={item['dept']} -> {item['text']!r}")

    train_texts = [x["text"] for x in train_items]
    val_texts = [x["text"] for x in val_items]

    train_set = set(train_texts)
    val_set = set(val_texts)
    exact_cross = train_set & val_set

    train_norm = [normalize_text(t) for t in train_texts]
    val_norm = [normalize_text(t) for t in val_texts]
    norm_cross = set(train_norm) & set(val_norm)

    # Check within-split duplicates
    within_train_exact = len(train_texts) - len(train_set)
    within_val_exact = len(val_texts) - len(val_set)

    # Check near-duplicates using:
    # 1) Same source issue_no overlap (every validation item shares issue_no & symptoms[:90] & issue name with 3 train items)
    # 2) Lexical similarity (SequenceMatcher & token Jaccard) between each val text and its best matching train text
    val_by_max_seq = []
    val_by_max_jaccard = []
    shared_prefix_90_count = 0
    shared_issue_name_count = 0

    train_norm_tokens = [token_set(t) for t in train_texts]
    for v_idx, v in enumerate(val_items):
        v_n = val_norm[v_idx]
        v_tok = token_set(v["text"])
        v_sym90 = v["common_symptoms"][:90].lower().strip()
        hi_low = v["health_issue"].lower().strip()

        # Check same-issue train items first plus all train items for near-dups
        same_issue_trains = [t for t in train_items if t["issue_no"] == v["issue_no"]]
        if any(v_sym90 and v_sym90 in t["text"].lower() for t in same_issue_trains):
            shared_prefix_90_count += 1
        if any(hi_low and hi_low in t["text"].lower() for t in same_issue_trains):
            shared_issue_name_count += 1

        best_seq = 0.0
        best_jac = 0.0
        for t_idx, t_n in enumerate(train_norm):
            t_tok = train_norm_tokens[t_idx]
            inter = len(v_tok & t_tok)
            if inter == 0:
                continue
            union = len(v_tok | t_tok)
            jac = inter / union if union else 0.0
            if jac > best_jac:
                best_jac = jac
            # SequenceMatcher on candidate overlapping items
            if jac >= 0.40 or train_items[t_idx]["issue_no"] == v["issue_no"]:
                seq = difflib.SequenceMatcher(None, v_n, t_n).ratio()
                if seq > best_seq:
                    best_seq = seq
        val_by_max_seq.append(best_seq)
        val_by_max_jaccard.append(best_jac)

    seq_arr = np.array(val_by_max_seq)
    jac_arr = np.array(val_by_max_jaccard)

    print("\nDuplicate & Near-Duplicate Analysis (Train 1,299 vs Validation 433):")
    print(f"  Exact string duplicates (Train vs Val):          {len(exact_cross)}")
    print(f"  Exact string duplicates within Train (1,299):    {within_train_exact}")
    print(f"  Exact string duplicates within Val (433):        {within_val_exact}")
    print(f"  Normalized-text exact duplicates (Train vs Val): {len(norm_cross)}")
    print(f"  Val items whose source Health Issue is in Train: {shared_issue_name_count} / {len(val_items)} (100.0%)")
    print(f"  Val items sharing exact 90-char symptom prefix verbatim in Train: {shared_prefix_90_count} / {len(val_items)} ({100.0*shared_prefix_90_count/len(val_items):.2f}%)")
    print(f"  Near-duplicates by SequenceMatcher ratio >= 0.90: {int((seq_arr >= 0.90).sum())} / {len(val_items)}")
    print(f"  Near-duplicates by SequenceMatcher ratio >= 0.85: {int((seq_arr >= 0.85).sum())} / {len(val_items)}")
    print(f"  Near-duplicates by SequenceMatcher ratio >= 0.80: {int((seq_arr >= 0.80).sum())} / {len(val_items)}")
    print(f"  Near-duplicates by Token Jaccard >= 0.80:         {int((jac_arr >= 0.80).sum())} / {len(val_items)}")
    print(f"  Near-duplicates by Token Jaccard >= 0.70:         {int((jac_arr >= 0.70).sum())} / {len(val_items)}")
    print(f"  Mean max SequenceMatcher similarity (Val->Train): {seq_arr.mean():.4f} (median={np.median(seq_arr):.4f}, max={seq_arr.max():.4f})")
    print(f"  Mean max Token Jaccard similarity (Val->Train):   {jac_arr.mean():.4f} (median={np.median(jac_arr):.4f}, max={jac_arr.max():.4f})")


if __name__ == "__main__":
    run_item_1()
    run_item_2()
