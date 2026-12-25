from datetime import date, datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.appointment import (
    AppointmentSlot, SlotStatus, AppointmentType, DoctorAvailability
)
from app.ai.appointment_engine.availability_engine import AvailabilityEngine


class SlotOptimizer:
    """
    Dynamically generates and optimizes slots based on working windows,
    consultation durations, and appointment types.
    Also handles real-time slot lock expirations.
    """

    DURATION_MAP = {
        AppointmentType.GENERAL.value: 20,
        AppointmentType.FOLLOW_UP.value: 15,
        AppointmentType.SPECIALIST.value: 25,
        AppointmentType.DETAILED.value: 30,
    }

    @classmethod
    def get_duration_for_type(cls, appointment_type: Optional[str], default_minutes: int = 20) -> int:
        if not appointment_type:
            return default_minutes
        return cls.DURATION_MAP.get(appointment_type, default_minutes)

    @classmethod
    def release_expired_holds(cls, db: Session) -> int:
        """
        Reverts held slots whose lock has timed out (HELD -> AVAILABLE).
        """
        now = datetime.now(timezone.utc)
        expired = db.query(AppointmentSlot).filter(
            AppointmentSlot.status == SlotStatus.HELD.value,
            AppointmentSlot.held_until != None,
            AppointmentSlot.held_until < now
        ).all()

        released_count = len(expired)
        for slot in expired:
            slot.status = SlotStatus.AVAILABLE.value
            slot.held_by_patient_id = None
            slot.held_until = None
        if released_count > 0:
            db.commit()
        return released_count

    @classmethod
    def generate_slots_for_doctor_day(
        cls,
        db: Session,
        doctor_id: int,
        hospital_id: int,
        target_date: date,
        consultation_duration: Optional[int] = None
    ) -> List[AppointmentSlot]:
        """
        Generates realistic, dynamic slots for a doctor on a specific date.
        Never hardcodes counts. Uses availability intervals and breaks.
        """
        # First release any expired locks
        cls.release_expired_holds(db)

        # 1. Check existing slots in DB
        existing_slots = db.query(AppointmentSlot).filter(
            AppointmentSlot.doctor_id == doctor_id,
            AppointmentSlot.slot_date == target_date
        ).order_by(AppointmentSlot.starts_at.asc()).all()

        if existing_slots:
            return existing_slots

        # 2. Get uninterrupted working windows
        is_avail, windows, _reason = AvailabilityEngine.get_effective_working_windows(
            db, doctor_id, target_date
        )
        if not is_avail or not windows:
            return []

        # 3. Determine consultation duration
        avail_record = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == target_date
        ).first()

        duration = consultation_duration or (
            avail_record.consultation_minutes if avail_record else 20
        )
        duration = max(10, min(60, duration))

        created_slots: List[AppointmentSlot] = []

        # 4. Generate consecutive slots inside each window
        for win_start, win_end in windows:
            cursor = win_start
            while cursor + timedelta(minutes=duration) <= win_end:
                slot_end = cursor + timedelta(minutes=duration)
                new_slot = AppointmentSlot(
                    doctor_id=doctor_id,
                    hospital_id=hospital_id,
                    availability_id=avail_record.id if avail_record else None,
                    slot_date=target_date,
                    start_time=cursor.strftime("%H:%M"),
                    end_time=slot_end.strftime("%H:%M"),
                    duration_minutes=duration,
                    starts_at=cursor,
                    capacity=1,
                    booked_count=0,
                    status=SlotStatus.AVAILABLE.value
                )
                db.add(new_slot)
                created_slots.append(new_slot)
                cursor = slot_end

        db.commit()
        for s in created_slots:
            db.refresh(s)

        return created_slots
