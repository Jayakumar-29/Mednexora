import os
import sys
import numpy as np
import joblib
import torch
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(EVAL_DIR, "..", "backend"))
os.chdir(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from sqlalchemy import inspect
from app.database.session import engine, SessionLocal
from app.models.hospital import Hospital, Department, Treatment, HospitalHealthIssue
from app.ai.waiting_time.synthetic_data_generator import SyntheticQueueDataGenerator
from app.ai.waiting_time.features import FeatureEngineeringService, APPOINTMENT_TYPE_DEFAULT_MINUTES
from app.ai.waiting_time.ml_models import MLModelManager
from app.ai.waiting_time.dl_models import DL_MODELS_DIR, SEQUENCE_FEATURES, SEQ_LENGTH, QueueLSTMModel, QueueGRUModel
from app.main import app

FEATURE_NAMES = FeatureEngineeringService.FEATURE_NAMES


def m_stats(y_t, y_p):
    y_t = np.asarray(y_t, dtype=float)
    y_p = np.asarray(y_p, dtype=float)
    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(np.sqrt(mean_squared_error(y_t, y_p)))
    r2 = float(r2_score(y_t, y_p))
    w5 = float(np.mean(np.abs(y_t - y_p) <= 5.0) * 100.0)
    w10 = float(np.mean(np.abs(y_t - y_p) <= 10.0) * 100.0)
    return mae, rmse, r2, w5, w10


def main():
    print("=== DB & APP FOOTPRINT ===")
    insp = inspect(engine)
    tables = insp.get_table_names()
    print(f"DB tables count: {len(tables)}")
    db = SessionLocal()
    try:
        h_cnt = db.query(Hospital).count()
        city_cnt = db.query(Hospital.city).distinct().count()
        state_cnt = db.query(Hospital.state).distinct().count()
        d_cnt = db.query(Department).count()
        t_cnt = db.query(Treatment).count()
        hhi_cnt = db.query(HospitalHealthIssue).count()
        print(f"Hospitals={h_cnt}, Cities={city_cnt}, States={state_cnt}, Departments={d_cnt}, Treatments={t_cnt}, HHI={hhi_cnt}")
    finally:
        db.close()

    route_paths = {r.path for r in app.routes if hasattr(r, "methods")}
    op_count = sum(len([m for m in r.methods if m not in {"HEAD", "OPTIONS"}]) for r in app.routes if hasattr(r, "methods"))
    print(f"FastAPI route paths={len(route_paths)}, operations(excl HEAD/OPTIONS)={op_count}")

    print("\n=== ALL SAVED WAIT-TIME MODELS ON 466-ROW TEST SET ===")
    df = SyntheticQueueDataGenerator.generate_chronological_dataset()
    part = SyntheticQueueDataGenerator.divide_patient_dataset(df)
    test_df = part["test_df"].reset_index(drop=True)
    X_test = test_df[FEATURE_NAMES].to_numpy(dtype=np.float32)

    for target in ["waiting_time", "avg_time", "total_time"]:
        y_t = test_df[target].to_numpy(dtype=float)
        for mname in ["LINEAR_REGRESSION", "RANDOM_FOREST", "GRADIENT_BOOSTING"]:
            model = MLModelManager.load_target_model(mname, target)
            preds = model.predict(X_test)
            if target == "waiting_time":
                preds_clip = np.array([max(0.0, round(float(p), 1)) for p in preds])
            else:
                preds_clip = np.array([max(5.0, round(float(p), 1)) for p in preds])
            mae, rmse, r2, w5, w10 = m_stats(y_t, preds_clip)
            mae_r, rmse_r, r2_r, w5_r, w10_r = m_stats(y_t, preds)
            print(f"{target:<13} | {mname:<18} | rounded: MAE={mae:.4f} RMSE={rmse:.4f} R2={r2:.4f} +-5m={w5:.1f}% +-10m={w10:.1f}% | raw: MAE={mae_r:.4f} RMSE={rmse_r:.4f} R2={r2_r:.4f}")

    # DL models: true 5-step sliding windows across test_df (n=462)
    scaler = joblib.load(os.path.join(DL_MODELS_DIR, "dl_scaler.joblib"))
    X_seq_all = test_df[SEQUENCE_FEATURES].to_numpy()
    y_wait = test_df["waiting_time"].to_numpy()
    seqs, seq_y = [], []
    for i in range(len(X_seq_all) - SEQ_LENGTH):
        seqs.append(scaler.transform(X_seq_all[i:i+SEQ_LENGTH]))
        seq_y.append(y_wait[i + SEQ_LENGTH - 1])
    seqs_t = torch.tensor(np.array(seqs), dtype=torch.float32)
    seq_y = np.array(seq_y, dtype=float)

    for dl_name, cls in [("LSTM", QueueLSTMModel), ("GRU", QueueGRUModel)]:
        net = cls(len(SEQUENCE_FEATURES))
        net.load_state_dict(torch.load(os.path.join(DL_MODELS_DIR, f"{dl_name.lower()}_model_v1.pt"), weights_only=True))
        net.eval()
        with torch.no_grad():
            p = net(seqs_t).squeeze(-1).numpy()
        mae, rmse, r2, w5, w10 = m_stats(seq_y, p)
        print(f"waiting_time  | {dl_name} (n={len(seq_y)} win) | MAE={mae:.4f} RMSE={rmse:.4f} R2={r2:.4f} +-5m={w5:.1f}% +-10m={w10:.1f}%")

    # Demographic fairness for GradientBoosting on n=466
    print("\n=== AGE SUBGROUP BREAKDOWN (GradientBoosting, n=466) ===")
    gbr_w = MLModelManager.load_target_model("GRADIENT_BOOSTING", "waiting_time")
    gbr_a = MLModelManager.load_target_model("GRADIENT_BOOSTING", "avg_time")
    gbr_t = MLModelManager.load_target_model("GRADIENT_BOOSTING", "total_time")
    pw = np.maximum(0.0, np.round(gbr_w.predict(X_test), 1))
    pa = np.maximum(5.0, np.round(gbr_a.predict(X_test), 1))
    pt = np.maximum(5.0, np.round(gbr_t.predict(X_test), 1))
    for grp in ["Pediatric", "Young Adult", "Adult", "Senior"]:
        mask = (test_df["age_group"] == grp).to_numpy()
        n_g = int(mask.sum())
        w_mae = mean_absolute_error(test_df.loc[mask, "waiting_time"], pw[mask])
        a_mae = mean_absolute_error(test_df.loc[mask, "avg_time"], pa[mask])
        t_mae = mean_absolute_error(test_df.loc[mask, "total_time"], pt[mask])
        print(f"{grp:<12} n={n_g:<3} | WaitMAE={w_mae:.2f} MeanWait={test_df.loc[mask, 'waiting_time'].mean():.1f} | AvgMAE={a_mae:.2f} MeanAvg={test_df.loc[mask, 'avg_time'].mean():.1f} | TotalMAE={t_mae:.2f} MeanTot={test_df.loc[mask, 'total_time'].mean():.1f}")


if __name__ == "__main__":
    main()
