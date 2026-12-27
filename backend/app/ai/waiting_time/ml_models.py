"""
MedNexora Machine Learning Waiting-Time, Average Time, and Total Time Prediction Pipeline.
Trains, evaluates, versions, and manages models for:
1. Waiting Time (minutes from arrival/scheduled time to consultation start)
2. Average Time (doctor's consultation duration per patient)
3. Total Time (total hospital visit turnaround: waiting + consultation + triage)

Includes patient detail division:
- Chronological train/validation/test holdout splits (70% / 15% / 15%)
- Sub-group breakdown by patient age groups (Pediatric, Young Adult, Adult, Senior),
  clinical priority, and department.
"""
from typing import Dict, Any, List, Tuple, Optional
import os
import json
import logging
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import joblib

from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score

from app.ai.waiting_time.features import FeatureEngineeringService
from app.ai.waiting_time.synthetic_data_generator import SyntheticQueueDataGenerator

logger = logging.getLogger(__name__)

MODELS_DIR = os.path.join(os.path.dirname(__file__), "saved_models")
os.makedirs(MODELS_DIR, exist_ok=True)

TARGETS = ["waiting_time", "avg_time", "total_time"]


class MLModelManager:
    """
    Trains, evaluates, versions, and manages the multi-target ML prediction suite
    for Patient Waiting Time, Average Consultation Time, and Total Hospital Time.
    """

    FEATURE_COLS = FeatureEngineeringService.FEATURE_NAMES
    PRIMARY_TARGET = "waiting_time"
    _model_cache: Dict[Tuple[str, str], Any] = {}

    @classmethod
    def train_and_evaluate_all(
        cls,
        df: Optional[pd.DataFrame] = None,
        save_artifacts: bool = True
    ) -> Dict[str, Any]:
        """
        Divides patient details and trains models for all 3 targets:
        - waiting_time
        - avg_time
        - total_time
        """
        if df is None or len(df) < 50:
            logger.info("Generating chronological patient dataset with full demographics...")
            df = SyntheticQueueDataGenerator.generate_chronological_dataset()

        # 1. Divide Patient Details
        division_info = SyntheticQueueDataGenerator.divide_patient_dataset(df)
        train_df = division_info["train_df"]
        val_df = division_info["val_df"]
        test_df = division_info["test_df"]

        X_train = train_df[cls.FEATURE_COLS]
        X_val = val_df[cls.FEATURE_COLS]
        X_test = test_df[cls.FEATURE_COLS]

        model_templates = {
            "LINEAR_REGRESSION": lambda: LinearRegression(),
            "RANDOM_FOREST": lambda: RandomForestRegressor(n_estimators=100, max_depth=12, random_state=42),
            "GRADIENT_BOOSTING": lambda: GradientBoostingRegressor(n_estimators=100, learning_rate=0.08, max_depth=5, random_state=42),
        }

        results = {}
        target_evaluations = {}

        # 2. Train and Evaluate for Each Target (waiting_time, avg_time, total_time)
        for target_name in TARGETS:
            y_train = train_df[target_name]
            y_val = val_df[target_name]
            y_test = test_df[target_name]

            target_models = {}
            target_metrics = {}

            best_m_name = None
            best_val_mae = float("inf")

            for m_name, template_fn in model_templates.items():
                model = template_fn()
                model.fit(X_train, y_train)

                val_preds = np.clip(model.predict(X_val), 0, None)
                val_mae = float(mean_absolute_error(y_val, val_preds))

                test_preds = np.clip(model.predict(X_test), 0, None)
                mae = float(mean_absolute_error(y_test, test_preds))
                rmse = float(root_mean_squared_error(y_test, test_preds))
                r2 = float(r2_score(y_test, test_preds))

                # Accuracy within ±5 min and ±10 min tolerance bands
                abs_diff = np.abs(test_preds - y_test)
                within_5min = float(np.mean(abs_diff <= 5.0) * 100.0)
                within_10min = float(np.mean(abs_diff <= 10.0) * 100.0)

                if save_artifacts:
                    art_file = os.path.join(MODELS_DIR, f"{m_name.lower()}_{target_name}_v1.joblib")
                    joblib.dump(model, art_file)

                target_metrics[m_name] = {
                    "target": target_name,
                    "mae": round(mae, 2),
                    "rmse": round(rmse, 2),
                    "r2": round(r2, 4),
                    "val_mae": round(val_mae, 2),
                    "within_5min_pct": round(within_5min, 1),
                    "within_10min_pct": round(within_10min, 1),
                }

                if val_mae < best_val_mae:
                    best_val_mae = val_mae
                    best_m_name = m_name

            target_evaluations[target_name] = {
                "best_model": best_m_name,
                "best_val_mae": round(best_val_mae, 2),
                "models": target_metrics,
            }

        # 3. Demographic Sub-Group Breakdown on Holdout Test Set (for primary waiting_time)
        primary_gb = GradientBoostingRegressor(n_estimators=100, learning_rate=0.08, max_depth=5, random_state=42)
        primary_gb.fit(X_train, train_df["waiting_time"])
        test_preds = np.clip(primary_gb.predict(X_test), 0, None)
        test_df["pred_waiting_time"] = test_preds

        # Also fit avg_time and total_time for primary GB
        primary_avg_gb = GradientBoostingRegressor(n_estimators=100, learning_rate=0.08, max_depth=5, random_state=42)
        primary_avg_gb.fit(X_train, train_df["avg_time"])
        test_df["pred_avg_time"] = np.clip(primary_avg_gb.predict(X_test), 0, None)

        primary_total_gb = GradientBoostingRegressor(n_estimators=100, learning_rate=0.08, max_depth=5, random_state=42)
        primary_total_gb.fit(X_train, train_df["total_time"])
        test_df["pred_total_time"] = np.clip(primary_total_gb.predict(X_test), 0, None)

        # Breakdown by Age Groups
        age_group_metrics = {}
        for grp, sub in test_df.groupby("age_group"):
            if len(sub) > 0:
                age_group_metrics[grp] = {
                    "samples": int(len(sub)),
                    "waiting_time_mae": round(float(mean_absolute_error(sub["waiting_time"], sub["pred_waiting_time"])), 2),
                    "avg_time_mae": round(float(mean_absolute_error(sub["avg_time"], sub["pred_avg_time"])), 2),
                    "total_time_mae": round(float(mean_absolute_error(sub["total_time"], sub["pred_total_time"])), 2),
                    "mean_waiting_time": round(float(sub["waiting_time"].mean()), 1),
                    "mean_avg_consultation_time": round(float(sub["avg_time"].mean()), 1),
                    "mean_total_time": round(float(sub["total_time"].mean()), 1),
                }

        # Breakdown by Priority Tiers
        priority_metrics = {}
        for tier, sub in test_df.groupby("priority_tier"):
            if len(sub) > 0:
                priority_metrics[tier] = {
                    "samples": int(len(sub)),
                    "waiting_time_mae": round(float(mean_absolute_error(sub["waiting_time"], sub["pred_waiting_time"])), 2),
                    "total_time_mae": round(float(mean_absolute_error(sub["total_time"], sub["pred_total_time"])), 2),
                    "mean_waiting_time": round(float(sub["waiting_time"].mean()), 1),
                }

        # Breakdown by Department
        dept_metrics = {}
        for dept, sub in test_df.groupby("department"):
            if len(sub) > 0:
                dept_metrics[dept] = {
                    "samples": int(len(sub)),
                    "waiting_time_mae": round(float(mean_absolute_error(sub["waiting_time"], sub["pred_waiting_time"])), 2),
                    "avg_time_mae": round(float(mean_absolute_error(sub["avg_time"], sub["pred_avg_time"])), 2),
                    "total_time_mae": round(float(mean_absolute_error(sub["total_time"], sub["pred_total_time"])), 2),
                }

        # Legacy-compatible overall results structure
        for m_name in model_templates.keys():
            m_metrics = target_evaluations["waiting_time"]["models"][m_name]
            artifact_file = os.path.join(MODELS_DIR, f"{m_name.lower()}_v1.joblib")
            if save_artifacts:
                # also save as default waiting time artifact
                source_art = os.path.join(MODELS_DIR, f"{m_name.lower()}_waiting_time_v1.joblib")
                if os.path.exists(source_art):
                    joblib.dump(joblib.load(source_art), artifact_file)

            results[m_name] = {
                "model_name": m_name,
                "version": "v2.0-triad",
                "mae": m_metrics["mae"],
                "rmse": m_metrics["rmse"],
                "r2": m_metrics["r2"],
                "val_mae": m_metrics["val_mae"],
                "training_samples": int(len(train_df)),
                "test_samples": int(len(test_df)),
                "artifact_path": artifact_file,
                "target_evaluations": {
                    "waiting_time": target_evaluations["waiting_time"]["models"][m_name],
                    "avg_time": target_evaluations["avg_time"]["models"][m_name],
                    "total_time": target_evaluations["total_time"]["models"][m_name],
                },
                "trained_at": datetime.now(timezone.utc).isoformat(),
                "is_synthetic_training": True
            }

        return {
            "results": results,
            "target_evaluations": target_evaluations,
            "patient_division": {
                "total_records": division_info["total_records"],
                "train_records": division_info["train_records"],
                "val_records": division_info["val_records"],
                "test_records": division_info["test_records"],
                "age_group_metrics": age_group_metrics,
                "priority_metrics": priority_metrics,
                "department_metrics": dept_metrics,
            },
            "best_model": "GRADIENT_BOOSTING",
            "best_mae": target_evaluations["waiting_time"]["models"]["GRADIENT_BOOSTING"]["mae"],
            "feature_names": cls.FEATURE_COLS
        }

    @classmethod
    def load_target_model(cls, model_name: str, target: str = "waiting_time"):
        """
        Loads and caches the joblib artifact for a specific target.
        """
        cache_key = (model_name.lower(), target)
        cached = cls._model_cache.get(cache_key)
        if cached is not None:
            return cached

        file_path = os.path.join(MODELS_DIR, f"{model_name.lower()}_{target}_v1.joblib")
        if not os.path.exists(file_path):
            cls.train_and_evaluate_all()

        if os.path.exists(file_path):
            model = joblib.load(file_path)
            cls._model_cache[cache_key] = model
            return model
        return None

    @classmethod
    def load_model(cls, model_name: str):
        return cls.load_target_model(model_name, "waiting_time")

    @classmethod
    def predict_single(
        cls,
        model_name: str,
        feature_vector: List[float]
    ) -> float:
        """
        Makes a point prediction for waiting time.
        """
        model = cls.load_target_model(model_name, "waiting_time")
        if model is None:
            return max(0.0, float(feature_vector[0] * 15.0))

        X = pd.DataFrame([feature_vector], columns=cls.FEATURE_COLS, dtype=np.float32)
        pred = model.predict(X)[0]
        return float(max(0.0, round(float(pred), 1)))

    @classmethod
    def predict_triad(
        cls,
        feature_vector: List[float],
        model_name: str = "GRADIENT_BOOSTING"
    ) -> Dict[str, float]:
        """
        Predicts all 3 metrics simultaneously:
        - waiting_time: Expected wait time in minutes
        - avg_time: Expected doctor consultation time in minutes
        - total_time: Total expected hospital stay in minutes
        """
        w_model = cls.load_target_model(model_name, "waiting_time")
        a_model = cls.load_target_model(model_name, "avg_time")
        t_model = cls.load_target_model(model_name, "total_time")

        X = pd.DataFrame([feature_vector], columns=cls.FEATURE_COLS, dtype=np.float32)

        wait_val = float(w_model.predict(X)[0]) if w_model else max(0.0, float(feature_vector[0] * 15.0))
        avg_val = float(a_model.predict(X)[0]) if a_model else 15.0
        tot_val = float(t_model.predict(X)[0]) if t_model else (wait_val + avg_val + 7.0)

        # Physical sanity: total_time must be >= waiting_time + avg_time
        tot_val = max(tot_val, wait_val + avg_val)

        return {
            "waiting_time": round(max(0.0, wait_val), 1),
            "avg_time": round(max(5.0, avg_val), 1),
            "total_time": round(max(wait_val + avg_val, tot_val), 1),
        }
