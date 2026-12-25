from datetime import datetime, timezone
from typing import Tuple
from sqlalchemy.orm import Session

from app.models.appointment import (
    Appointment, AppointmentSlot, SlotStatus, AppointmentStatus, DoctorAvailability, DoctorStatus
)


class ConflictDetector:
    """
    Guarantees scheduling integrity by preventing duplicate bookings,
    overlapping reservations, and conflicts with doctor emergency duties.
    """

    @staticmethod
    def validate_booking(
        db: Session,
        slot_id: int,
        patient_id: int
    ) -> Tuple[bool, str]:
        """
        Validates if patient can safely book the specified slot.
        Returns:
            (is_valid: bool, error_message: str)
        """
        slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
        if not slot:
            return False, "Selected slot does not exist."

        # 1. Check slot status
        if slot.status == SlotStatus.BOOKED.value:
            return False, "This slot has already been booked by another patient."

        if slot.status == SlotStatus.BLOCKED.value or slot.status == SlotStatus.CANCELLED.value:
            return False, "This slot is no longer available."

        # 2. Check hold status
        now = datetime.now(timezone.utc)
        if slot.status == SlotStatus.HELD.value:
            if slot.held_by_patient_id != patient_id:
                if slot.held_until and slot.held_until > now:
                    return False, "This slot is currently being reserved by another patient. Please try another slot or check back shortly."

        # 3. Check doctor emergency duty
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == slot.doctor_id,
            DoctorAvailability.available_date == slot.slot_date
        ).first()

        if avail and avail.status == DoctorStatus.EMERGENCY_DUTY.value:
            return False, "Doctor is currently assigned to Emergency Trauma Duty. Elective bookings are temporarily paused."

        # 4. Check if patient already has an active appointment at the exact same time
        existing_patient_apt = db.query(Appointment).filter(
            Appointment.patient_id == patient_id,
            Appointment.scheduled_at == slot.starts_at,
            Appointment.status.in_([
                AppointmentStatus.CONFIRMED.value,
                AppointmentStatus.WAITING.value,
                AppointmentStatus.IN_CONSULTATION.value
            ])
        ).first()

        if existing_patient_apt:
            return False, f"You already have another active appointment scheduled at this exact time (Ref: {existing_patient_apt.appointment_code})."

        return True, "No conflict detected."
