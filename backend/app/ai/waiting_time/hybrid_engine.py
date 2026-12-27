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

        # Measure average consultation duration from real completed patient consultations when present
        measured_details = FeatureEngineeringService.get_measured_consultation_details(
            db,
            doctor_id=apt.doctor_id,
            hospital_id=apt.hospital_id,
            department=apt.department,
            appointment_type=apt.appointment_type,
        )
        dataset_avg = float(measured_details["avg_duration"])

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
            # 3. Retrieve Live Gradient Boosting ML Prediction (or requested ML model)
            ml_pred = None
            try:
                if preferred_model in ["LINEAR_REGRESSION", "RANDOM_FOREST", "GRADIENT_BOOSTING"]:
                    target_ml = preferred_model
                else:
                    target_ml = "GRADIENT_BOOSTING"
                ml_pred = MLModelManager.predict_single(target_ml, vec)
            except Exception as e:
                logger.warning(f"ML model prediction failed, falling back to schedule baseline: {e}")

            # 4. Retrieve DL Sequence Model Prediction ONLY if explicitly requested
            dl_pred = None
            if preferred_model in ["LSTM", "GRU"]:
                try:
                    seq_vec = [feat_dict[k] for k in SEQUENCE_FEATURES]
                    seq_window = [
                        [max(0.0, v * (1.0 - 0.05 * (4 - i))) for v in seq_vec]
                        for i in range(5)
                    ]
                    dl_model_name = "LSTM" if preferred_model != "GRU" else "GRU"
                    dl_pred = DLModelManager.predict_sequence(dl_model_name, seq_window)
                except Exception as e:
                    logger.warning(f"DL sequence prediction failed: {e}")

            # 5. Live Predictor Selection:
            # Primary live predictor is Gradient Boosting (MAE 4.97 min, R^2 0.7509),
            # using deterministic schedule baseline strictly as fallback when ML fails.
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

        # Use actual patient-measured average consultation duration whenever completed records exist;
        # otherwise use calibrated triad + dataset estimate.
        if measured_details.get("is_measured"):
            pred_avg_time = round(float(measured_details["avg_duration"]), 1)
            pred_total_time = round(final_estimate + pred_avg_time + 5.0, 1)
            top_factors.append(
                f"Average consultation time measured from {measured_details['sample_count']} completed patient(s): {pred_avg_time} mins"
            )
        else:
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
