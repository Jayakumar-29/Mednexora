from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.appointment import Appointment, AppointmentHistory, AppointmentQueue, AppointmentSlot, AppointmentStatus, SlotStatus
from app.models.user import Patient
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
        slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id, AppointmentSlot.doctor_id == doctor_id).with_for_update().first()
        if not slot or not slot.doctor.user.is_active or slot.availability.status not in ("ACTIVE", "EMERGENCY_DUTY"):
            raise HTTPException(status_code=400, detail="This doctor is unavailable for the selected slot.")
        if slot.status != SlotStatus.AVAILABLE.value or SlotService.remaining(slot) < 1:
            raise HTTPException(status_code=409, detail="This slot is no longer available. Please choose another time.")
        if slot.doctor.hospital_id != hospital_id:
            raise HTTPException(status_code=400, detail="Selected doctor does not belong to this hospital.")
        appointment = Appointment(
            appointment_code=cls._code(), patient_id=patient.id, hospital_id=hospital_id,
            doctor_id=doctor_id, slot_id=slot.id, department=department, requirement=requirement,
            scheduled_at=slot.starts_at,
        )
        slot.booked_count += 1
        if SlotService.remaining(slot) == 0:
            slot.status = SlotStatus.BOOKED.value
        db.add(appointment)
        db.flush()
        position = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id, Appointment.status == AppointmentStatus.CONFIRMED.value,
            Appointment.scheduled_at <= slot.starts_at,
        ).count()
        queue = AppointmentQueue(appointment_id=appointment.id, token=f"A-{position:02d}", queue_position=position, estimated_wait_minutes=max(position - 1, 0) * 15)
        db.add(queue)
        db.add(AppointmentHistory(appointment_id=appointment.id, status=AppointmentStatus.CONFIRMED.value, note="Appointment confirmed after slot validation."))
        db.commit(); db.refresh(appointment)
        return cls._serialize(db, appointment)

    @classmethod
    def cancel(cls, db: Session, patient: Patient, appointment_id: int):
        appointment = db.query(Appointment).filter(Appointment.id == appointment_id, Appointment.patient_id == patient.id).first()
        if not appointment:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        if appointment.status != AppointmentStatus.CONFIRMED.value:
            raise HTTPException(status_code=400, detail="Only confirmed appointments can be cancelled.")
        appointment.status = AppointmentStatus.CANCELLED.value
        if appointment.slot:
            appointment.slot.booked_count = max(0, appointment.slot.booked_count - 1)
            appointment.slot.status = SlotStatus.AVAILABLE.value
        db.add(AppointmentHistory(appointment_id=appointment.id, status=AppointmentStatus.CANCELLED.value, note="Cancelled by patient; slot released."))
        db.commit(); db.refresh(appointment)
        return cls._serialize(db, appointment)

    @classmethod
    def reschedule(cls, db: Session, patient: Patient, appointment_id: int, slot_id: int):
        old = db.query(Appointment).filter(Appointment.id == appointment_id, Appointment.patient_id == patient.id).first()
        if not old or old.status != AppointmentStatus.CONFIRMED.value:
            raise HTTPException(status_code=404, detail="A confirmed appointment was not found.")
        new_slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id, AppointmentSlot.doctor_id == old.doctor_id).with_for_update().first()
        if not new_slot or new_slot.status != SlotStatus.AVAILABLE.value or SlotService.remaining(new_slot) < 1:
            raise HTTPException(status_code=409, detail="The requested new slot is unavailable.")
        if old.slot:
            old.slot.booked_count = max(0, old.slot.booked_count - 1); old.slot.status = SlotStatus.AVAILABLE.value
        new_slot.booked_count += 1
        if SlotService.remaining(new_slot) == 0: new_slot.status = SlotStatus.BOOKED.value
        old.slot_id = new_slot.id; old.scheduled_at = new_slot.starts_at
        db.add(AppointmentHistory(appointment_id=old.id, status=AppointmentStatus.CONFIRMED.value, note="Appointment rescheduled; old slot released."))
        db.commit(); db.refresh(old)
        return cls._serialize(db, old)
