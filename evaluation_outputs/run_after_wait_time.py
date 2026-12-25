import os
import sys
import warnings
warnings.filterwarnings("ignore")

import joblib
import numpy as np
import torch
from scipy.optimize import minimize
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(EVAL_DIR, "..", "backend"))
os.chdir(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.ai.waiting_time.synthetic_data_generator import SyntheticQueueDataGenerator
from app.ai.waiting_time.features import FeatureEngineeringService, APPOINTMENT_TYPE_DEFAULT_MINUTES
from app.ai.waiting_time.ml_models import MLModelManager
from app.ai.waiting_time.dl_models import DL_MODELS_DIR, SEQUENCE_FEATURES, SEQ_LENGTH, QueueLSTMModel

FEATURE_NAMES = FeatureEngineeringService.FEATURE_NAMES


def row_baseline(row) -> float:
    patients_ahead = float(row["patients_ahead"])
    in_prog = float(row["is_consultation_in_progress"])
    emerg = float(row["emergency_cases_ahead"])
    if patients_ahead == 0.0 and in_prog == 0.0 and emerg == 0.0:
        return 0.0
    app_type = str(row["appointment_type"])
    sched_dur = float(row["scheduled_appointment_duration"])
    type_dur = float(APPOINTMENT_TYPE_DEFAULT_MINUTES.get(app_type, sched_dur))
    q = patients_ahead * type_dur
    if in_prog == 1.0:
        elapsed = float(row["current_consultation_elapsed_minutes"])
        q += 5.0 if elapsed >= type_dur else max(2.0, type_dur - elapsed)
    if emerg > 0.0:
        q += emerg * 25.0
    return float(max(0.0, round(q, 1)))


def predict_split(df_split, gbr, scaler, lstm):
    y_true = df_split["waiting_time"].to_numpy(dtype=float)
    y_base = np.array([row_baseline(r) for _, r in df_split.iterrows()], dtype=float)
    X = df_split[FEATURE_NAMES].to_numpy(dtype=np.float32)
    y_gbr = np.array([max(0.0, round(float(p), 1)) for p in gbr.predict(X)], dtype=float)

    y_dl = []
    for _, r in df_split.iterrows():
        seq_vec = [float(r[k]) for k in SEQUENCE_FEATURES]
        seq_win = [[max(0.0, v * (1.0 - 0.05 * (4 - i))) for v in seq_vec] for i in range(SEQ_LENGTH)]
        scaled = scaler.transform(np.array(seq_win))
        with torch.no_grad():
            p = lstm(torch.tensor(scaled, dtype=torch.float32).unsqueeze(0)).item()
        y_dl.append(float(max(0.0, round(p, 1))))
    y_dl = np.array(y_dl, dtype=float)
    return y_true, y_base, y_gbr, y_dl


def metrics(y_t, y_p):
    return (
        float(mean_absolute_error(y_t, y_p)),
        float(np.sqrt(mean_squared_error(y_t, y_p))),
        float(r2_score(y_t, y_p)),
    )


def main():
    print("=" * 84)
    print("REQUIREMENT 2 BEFORE/AFTER: GBR LIVE PREDICTOR & VALIDATION-TUNED WEIGHTS")
    print("=" * 84)

    df = SyntheticQueueDataGenerator.generate_chronological_dataset()
    part = SyntheticQueueDataGenerator.divide_patient_dataset(df)
    val_df = part["val_df"].reset_index(drop=True)
    test_df = part["test_df"].reset_index(drop=True)

    gbr = MLModelManager.load_target_model("GRADIENT_BOOSTING", "waiting_time")
    scaler = joblib.load(os.path.join(DL_MODELS_DIR, "dl_scaler.joblib"))
    lstm = QueueLSTMModel(len(SEQUENCE_FEATURES))
    lstm.load_state_dict(torch.load(os.path.join(DL_MODELS_DIR, "lstm_model_v1.pt"), weights_only=True))
    lstm.eval()

    yv_t, yv_base, yv_gbr, yv_dl = predict_split(val_df, gbr, scaler, lstm)
    yt_t, yt_base, yt_gbr, yt_dl = predict_split(test_df, gbr, scaler, lstm)

    # Optimize convex non-negative weights (w_base, w_gbr, w_lstm) ONLY on val_df (n=465)
    P_val = np.vstack([yv_base, yv_gbr, yv_dl]).T
    res = minimize(
        lambda w: float(np.mean((yv_t - P_val @ w) ** 2)),
        x0=np.array([0.0, 1.0, 0.0]),
        bounds=[(0.0, 1.0)] * 3,
        constraints=[{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}],
    )
    w_opt = res.x
    print(f"Validation-set (n={len(val_df)}) optimal convex weights (Baseline, GBR, LSTM):")
    print(f"  w_base={w_opt[0]:.4f}, w_gbr={w_opt[1]:.4f}, w_lstm={w_opt[2]:.4f}")

    # Evaluate Val MAE/RMSE/R2
    for label, yp in [
        ("Schedule Baseline (val)", yv_base),
        ("Old Hybrid 0.45/0.35/0.20 (val)", 0.45 * yv_base + 0.35 * yv_gbr + 0.20 * yv_dl),
        ("Val-Tuned Hybrid (val)", P_val @ w_opt),
        ("Gradient Boosting alone (val)", yv_gbr),
    ]:
        mae, rmse, r2 = metrics(yv_t, yp)
        print(f"  {label:<36}: MAE={mae:.4f} RMSE={rmse:.4f} R2={r2:.4f}")

    # Evaluate Test n=466
    # Before deployed formula (w/ bounds)
    y_before_deployed = []
    for i, r in test_df.iterrows():
        pa = float(r["patients_ahead"])
        if pa == 0.0 and float(r["is_consultation_in_progress"]) == 0.0 and float(r["emergency_cases_ahead"]) == 0.0:
            y_before_deployed.append(0.0)
        else:
            syn = 0.45 * yt_base[i] + 0.35 * yt_gbr[i] + 0.20 * yt_dl[i]
            mb = max(0.0, pa * max(5.0, float(r["hist_avg_consultation_duration"]) * 0.45))
            xb = max(mb + 12.0, yt_base[i] * 1.6 + 10.0)
            y_before_deployed.append(round(float(max(mb, min(syn, xb))), 1))
    y_before_deployed = np.array(y_before_deployed)

    P_test = np.vstack([yt_base, yt_gbr, yt_dl]).T
    y_val_tuned_test = np.round(np.maximum(0.0, P_test @ w_opt), 1)

    print(f"\nHoldout Test Set (n={len(test_df)}, NEVER seen during weight selection):")
    print(f"{'Configuration':<50} | {'MAE':>7} | {'RMSE':>7} | {'R^2':>8}")
    print("-" * 82)
    for name, yp in [
        ("Schedule Baseline alone (fallback only)", yt_base),
        ("BEFORE: Deployed Hybrid (0.45/0.35/0.20 + bounds)", y_before_deployed),
        ("Val-Tuned Hybrid (weights picked on val_df)", y_val_tuned_test),
        ("AFTER: Live Gradient Boosting (Baseline fallback)", yt_gbr),
    ]:
        mae, rmse, r2 = metrics(yt_t, yp)
        print(f"{name:<50} | {mae:>7.4f} | {rmse:>7.4f} | {r2:>8.4f}")


if __name__ == "__main__":
    main()
