from datetime import date
from sqlalchemy.orm import Session
from app.models.appointment import AppointmentSlot, DoctorAvailability, SlotStatus


class SlotService:
    @staticmethod
    def slots_for_doctor(db: Session, doctor_id: int, selected_date: date | None = None):
        query = db.query(AppointmentSlot).filter(AppointmentSlot.doctor_id == doctor_id)
        if selected_date:
            query = query.join(DoctorAvailability).filter(DoctorAvailability.available_date == selected_date)
        return query.order_by(AppointmentSlot.starts_at).all()

    @staticmethod
    def remaining(slot: AppointmentSlot) -> int:
        return max(0, slot.capacity - slot.booked_count)

    @classmethod
    def serialize(cls, slot: AppointmentSlot):
        status = slot.status
        if cls.remaining(slot) == 0 and status == SlotStatus.AVAILABLE.value:
            status = SlotStatus.BOOKED.value
        return {
            "id": slot.id, "starts_at": slot.starts_at, "capacity": slot.capacity,
            "booked_count": slot.booked_count, "remaining_capacity": cls.remaining(slot), "status": status,
        }
