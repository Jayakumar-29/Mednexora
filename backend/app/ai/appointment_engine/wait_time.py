"""
MedNexora AI Appointment Engine Waiting-Time Predictor.
Delegates to the calibrated HybridWaitingTimeEngine while providing backwards compatibility.
"""
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.appointment import Appointment, AppointmentQueue
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine


class WaitTimePredictor:
    """
    Production interface for dynamic waiting-time estimation.
    Uses the multi-tier hybrid engine (Schedule Baseline + Random Forest / Gradient Boosting + LSTM / GRU sequence).
    Always includes the mandatory legal/clinical disclaimer: 'Estimated — not guaranteed'.
    """

    DISCLAIMER = "Estimated — not guaranteed"

    @classmethod
    def predict_wait_time(
        cls,
        db: Session,
        doctor_id: int,
        target_appointment_id: Optional[int] = None,
        preferred_model: str = "HYBRID_ENSEMBLE"
    ) -> Dict[str, Any]:
        """
        Calculates dynamic waiting time, estimated start, confidence intervals, and explainable factors.
        """
        # If target appointment is specified, run full hybrid prediction
        if target_appointment_id:
            pred = HybridWaitingTimeEngine.predict(
                db=db,
                appointment_id=target_appointment_id,
                preferred_model=preferred_model
            )
            return {
                "estimated_wait_minutes": pred["estimated_wait_minutes"],
                "predicted_consultation_start": pred.get("predicted_consultation_start"),
                "expected_preceding_completion": pred.get("expected_preceding_completion"),
                "model_type": pred.get("model_type", "HYBRID_ENSEMBLE"),
                "model_version": pred.get("model_version", "v2.1-hybrid"),
                "confidence_interval_low": pred.get("confidence_interval_low"),
                "confidence_interval_high": pred.get("confidence_interval_high"),
                "patients_ahead": pred.get("patients_ahead", 0),
                "top_factors": pred.get("top_factors", []),
                "disclaimer": cls.DISCLAIMER,
                "status_note": "; ".join(pred.get("top_factors", [])) if pred.get("top_factors") else "Queue operational"
            }

        # Otherwise find next waiting appointment for doctor
        next_apt = db.query(Appointment).join(
            AppointmentQueue, Appointment.id == AppointmentQueue.appointment_id
        ).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status == "WAITING"
        ).order_by(AppointmentQueue.queue_position.asc()).first()

        if next_apt:
            return cls.predict_wait_time(db, doctor_id, next_apt.id, preferred_model)

        # Fallback if no active queue
        return {
            "estimated_wait_minutes": 0,
            "patients_ahead": 0,
            "current_in_consultation": False,
            "avg_consultation_minutes": 20,
            "model_type": "SCHEDULE_BASELINE",
            "model_version": "v2.1-hybrid",
            "confidence_interval_low": 0,
            "confidence_interval_high": 5,
            "top_factors": ["No patients currently in queue"],
            "disclaimer": cls.DISCLAIMER,
            "status_note": "Consultation room currently open"
        }
