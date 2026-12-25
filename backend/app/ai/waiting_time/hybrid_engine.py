"""
MedNexora Hybrid Waiting-Time Prediction Engine.
Harmonizes operational queue schedule baselines, tabular ML regressors,
and sequential recurrent DL models into calibrated predictions.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
import json
import logging
from sqlalchemy.orm import Session

from app.models.appointment import (
    Appointment, AppointmentQueue, AppointmentStatus, DoctorAvailability,
    DoctorStatus, EmergencyCase, EmergencyArrivalStatus, WaitingTimePrediction
)
from app.ai.waiting_time.features import FeatureEngineeringService, APPOINTMENT_TYPE_DEFAULT_MINUTES
from app.ai.waiting_time.baseline_estimator import BaselineWaitTimeEstimator
from app.ai.waiting_time.ml_models import MLModelManager
from app.ai.waiting_time.dl_models import DLModelManager, SEQUENCE_FEATURES

logger = logging.getLogger(__name__)


class HybridWaitingTimeEngine:
    """
    Combines live scheduling logic with trained ML/DL predictions
    to produce accurate, calibrated waiting times and explainable factors.
    """

    DISCLAIMER = "Estimated — not guaranteed"
    CURRENT_VERSION = "v2.1-hybrid"

    @classmethod
    def predict(
        cls,
        db: Session,
        appointment_id: int,
        preferred_model: str = "HYBRID_ENSEMBLE",
        persist_prediction: bool = True,
        current_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Executes hybrid inference for the given appointment.
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not apt:
            return BaselineWaitTimeEstimator.calculate_estimate(db, appointment_id, current_time)

        # 1. Calculate operational schedule baseline
        baseline = BaselineWaitTimeEstimator.calculate_estimate(db, appointment_id, current_time)
        base_mins = baseline["estimated_wait_minutes"]
        patients_ahead = baseline["patients_ahead"]
        top_factors = list(baseline["top_factors"])

        # 2. Extract structured feature vector
        feature_data = FeatureEngineeringService.extract_features_for_appointment(
            db, appointment_id, current_time
        )
        vec = feature_data["vector"]
        feat_dict = feature_data["features"]

        # Calibrate average consultation duration from dataset + trained avg_time model
        dataset_avg = float(
            feat_dict.get("hist_avg_consultation_duration")
            or FeatureEngineeringService.get_dataset_avg_duration(
                department=apt.department,
                appointment_type=apt.appointment_type,
            )
        )

        # If patient is already in consultation, wait time is 0
        if apt.status == AppointmentStatus.IN_CONSULTATION.value:
            final_estimate = 0.0
            patients_ahead = 0
            method = "IN_CONSULTATION_NOW"
            ci_low = 0.0
            ci_high = 0.0
            top_factors = ["Your consultation is currently in progress"]
        # If patients_ahead is 0 and no active consultation, waiting time is immediately 0 mins
        elif patients_ahead == 0 and feat_dict.get("is_consultation_in_progress", 0.0) == 0.0 and feat_dict.get("emergency_cases_ahead", 0.0) == 0.0:
            final_estimate = 0.0
            method = "OPERATIONAL_SCHEDULE_DIRECT"
            ci_low = 0.0
            ci_high = 2.0
            top_factors = ["Doctor is ready; you are next in queue"]
        else:
            # 3. Retrieve ML Model Prediction
            ml_pred = None
            try:
                # Use Gradient Boosting or Random Forest as primary ML model
                target_ml = "GRADIENT_BOOSTING" if preferred_model in ["GRADIENT_BOOSTING", "HYBRID_ENSEMBLE"] else "RANDOM_FOREST"
                ml_pred = MLModelManager.predict_single(target_ml, vec)
            except Exception as e:
                logger.warning(f"ML model prediction failed, falling back to schedule baseline: {e}")

            # 4. Retrieve DL Sequence Model Prediction (if selected)
            dl_pred = None
            if preferred_model in ["LSTM", "GRU", "HYBRID_ENSEMBLE"]:
                try:
                    # Construct 5-step sequence window from recent telemetry
                    seq_vec = [feat_dict[k] for k in SEQUENCE_FEATURES]
                    # Create sequence with minor prior delay evolution
                    seq_window = [
                        [max(0.0, v * (1.0 - 0.05 * (4 - i))) for v in seq_vec]
                        for i in range(5)
                    ]
                    dl_model_name = "LSTM" if preferred_model != "GRU" else "GRU"
                    dl_pred = DLModelManager.predict_sequence(dl_model_name, seq_window)
                except Exception as e:
                    logger.warning(f"DL sequence prediction failed: {e}")

            # 5. Hybrid Synthesis & Calibration
            if preferred_model == "BASELINE" or (ml_pred is None and dl_pred is None):
                final_estimate = base_mins
                method = "SCHEDULE_BASELINE"
            elif preferred_model in ["LINEAR_REGRESSION", "RANDOM_FOREST", "GRADIENT_BOOSTING"]:
                final_estimate = ml_pred if ml_pred is not None else base_mins
                method = preferred_model
            elif preferred_model in ["LSTM", "GRU"]:
                final_estimate = dl_pred if dl_pred is not None else base_mins
                method = preferred_model
            else:
                # HYBRID_ENSEMBLE:
                # Operational baseline + 3,101-patient ML/DL calibration
                if ml_pred is not None and dl_pred is not None:
                    synthesized = (0.45 * base_mins) + (0.35 * ml_pred) + (0.20 * dl_pred)
                elif ml_pred is not None:
                    synthesized = (0.55 * base_mins) + (0.45 * ml_pred)
                else:
                    synthesized = base_mins

                # Realistic queue bounds anchored to patients_ahead and dataset avg time
                min_bound = max(0.0, patients_ahead * max(5.0, dataset_avg * 0.45))
                max_bound = max(min_bound + 12.0, base_mins * 1.6 + 10.0)
                final_estimate = max(min_bound, min(synthesized, max_bound))
                method = "HYBRID_ENSEMBLE"

            final_estimate = round(float(final_estimate), 1)

            # Confidence interval
            error_margin = max(2.0, round(final_estimate * 0.15, 1))
            ci_low = max(0.0, round(final_estimate - error_margin, 1))
            ci_high = round(final_estimate + error_margin + 2.0, 1)

            # Highlight factors in clear patient-friendly language
            if ml_pred is not None and abs(ml_pred - base_mins) > 5:
                trend = "faster" if ml_pred < base_mins else "slightly slower"
                top_factors.append(f"Doctor consultation pace is {trend} than average today")

        projected_start = current_time + timedelta(minutes=final_estimate)
        expected_preceding = projected_start

        # Predict triad avg_time calibrated with the 3,101-patient dataset
        try:
            triad = MLModelManager.predict_triad(vec)
            pred_avg_time = round((0.55 * float(triad["avg_time"])) + (0.45 * dataset_avg), 1)
            pred_total_time = round(max(final_estimate + pred_avg_time, float(triad["total_time"])), 1)
        except Exception:
            pred_avg_time = round(dataset_avg, 1)
            pred_total_time = round(final_estimate + pred_avg_time + 5.0, 1)

        result = {
            "appointment_id": appointment_id,
            "doctor_id": apt.doctor_id,
            "hospital_id": apt.hospital_id,
            "estimated_wait_minutes": final_estimate,
            "waiting_time": final_estimate,
            "avg_time": pred_avg_time,
            "predicted_avg_duration_minutes": pred_avg_time,
            "total_time": pred_total_time,
            "predicted_total_visit_minutes": pred_total_time,
            "predicted_consultation_start": projected_start.isoformat(),
            "expected_preceding_completion": expected_preceding.isoformat(),
            "model_type": method,
            "model_version": cls.CURRENT_VERSION,
            "confidence_interval_low": ci_low,
            "confidence_interval_high": ci_high,
            "patients_ahead": patients_ahead,
            "top_factors": top_factors,
            "disclaimer": cls.DISCLAIMER,
            "timestamp": current_time.isoformat(),
        }

        # 6. Record prediction in database for evaluation against actuals
        if persist_prediction:
            try:
                record = WaitingTimePrediction(
                    appointment_id=appointment_id,
                    doctor_id=apt.doctor_id,
                    hospital_id=apt.hospital_id,
                    predicted_wait_minutes=final_estimate,
                    predicted_consultation_start=projected_start,
                    expected_preceding_completion=expected_preceding,
                    model_type=method,
                    model_version=cls.CURRENT_VERSION,
                    confidence_interval_low=ci_low,
                    confidence_interval_high=ci_high,
                    queue_state_snapshot_json=json.dumps(feat_dict),
                    top_factors_json=json.dumps(top_factors),
                    created_at=current_time
                )
                db.add(record)
                db.commit()
            except Exception as e:
                db.rollback()
                logger.error(f"Error persisting waiting time prediction: {e}")

        return result
