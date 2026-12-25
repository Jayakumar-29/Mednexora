from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.models.appointment import Appointment, AppointmentStatus
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine


class WaitingTimeService:
    """
    Production waiting time service backed by the MedNexora Hybrid AI/ML Prediction Engine.
    """

    @staticmethod
    def estimate(db: Session, doctor_id: int, scheduled_at) -> tuple[int, int]:
        ahead = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_([AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value]),
            Appointment.scheduled_at <= scheduled_at,
        ).count()
        patients_ahead = max(ahead - 1, 0)

        # Look up existing appointment to use dynamic hybrid prediction
        apt = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.scheduled_at == scheduled_at
        ).first()

        if apt:
            pred = HybridWaitingTimeEngine.predict(db, apt.id, persist_prediction=False)
            return int(pred.get("patients_ahead", patients_ahead)), int(round(pred.get("estimated_wait_minutes", patients_ahead * 15)))

        return patients_ahead, patients_ahead * 15
