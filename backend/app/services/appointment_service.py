from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.appointment import Appointment, AppointmentHistory, AppointmentQueue, AppointmentSlot, AppointmentStatus, SlotStatus
from app.models.user import Patient
from app.ai.appointment_engine.slot_allocator import (
    cancel_slot_and_appointment_atomically,
    reschedule_slot_and_appointment_atomically,
    reserve_slot_and_book_atomically,
)
from app.services.slot_service import SlotService
from app.services.waiting_time_service import WaitingTimeService


class AppointmentService:
    @staticmethod
    def _serialize(db: Session, appointment: Appointment):
        queue = db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == appointment.id).first()
        ahead, wait = WaitingTimeService.estimate(db, appointment.doctor_id, appointment.scheduled_at)
        return {
            "id": appointment.id, "appointment_code": appointment.appointment_code,
            "status": appointment.status, "department": appointment.department,
            "requirement": appointment.requirement, "scheduled_at": appointment.scheduled_at,
            "hospital_name": appointment.hospital.name if appointment.hospital else None,
            "doctor_name": f"Dr. {appointment.doctor.full_name}" if appointment.doctor else None,
            "token": queue.token if queue else None, "patients_ahead": ahead,
            "estimated_wait_minutes": wait,
        }

    @staticmethod
    def _code() -> str:
        return f"MED-{datetime.now(timezone.utc):%Y%m%d}-{datetime.now(timezone.utc):%f}"[-24:]

    @classmethod
    def create(cls, db: Session, patient: Patient, hospital_id: int, doctor_id: int, slot_id: int, department: str, requirement: str | None):
        ok, msg, code, apt = reserve_slot_and_book_atomically(
            db,
            patient_id=patient.id,
            slot_id=slot_id,
            hospital_id=hospital_id,
            doctor_id=doctor_id,
            requirement=requirement,
            symptoms=requirement,
            booking_source="ONLINE",
            created_by_user_id=patient.user_id,
            created_by_role="patient",
            run_queue_events=False,
        )
        if not ok or apt is None:
            raise HTTPException(status_code=code if code >= 400 else 409, detail=msg)
        return cls._serialize(db, apt)

    @classmethod
    def cancel(cls, db: Session, patient: Patient, appointment_id: int):
        ok, msg, code, apt = cancel_slot_and_appointment_atomically(
            db,
            appointment_id=appointment_id,
            next_status=AppointmentStatus.CANCELLED.value,
            reason="Cancelled by patient; slot released.",
            patient_id=patient.id,
            actor_user_id=patient.user_id,
            actor_role="patient",
            allowed_current_statuses=(AppointmentStatus.CONFIRMED.value,),
            run_queue_events=False,
        )
        if not ok or apt is None:
            raise HTTPException(status_code=code if code >= 400 else 400, detail=msg)
        return cls._serialize(db, apt)

    @classmethod
    def reschedule(cls, db: Session, patient: Patient, appointment_id: int, slot_id: int):
        ok, msg, code, apt = reschedule_slot_and_appointment_atomically(
            db,
            appointment_id=appointment_id,
            new_slot_id=slot_id,
            reason="Appointment rescheduled; old slot released.",
            patient_id=patient.id,
            actor_user_id=patient.user_id,
            actor_role="patient",
            run_queue_events=False,
        )
        if not ok or apt is None:
            raise HTTPException(status_code=code if code >= 400 else 409, detail=msg)
        return cls._serialize(db, apt)
