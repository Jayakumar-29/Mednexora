from datetime import date, datetime, timedelta, timezone
import json
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.appointment import (
    AppointmentSlot, SlotStatus, AppointmentType, DoctorAvailability
)
from app.ai.appointment_engine.availability_engine import AvailabilityEngine


class SlotOptimizer:
    """
    Dynamically generates and optimizes slots strictly based on doctor-submitted
    working/free windows, breaks, and consultation durations:
    - Consultation / General Consultation: 10 min
    - Follow-up Visit: 5 min
    - Detailed Specialist Review: 15 min
    """

    DURATION_MAP = {
        AppointmentType.GENERAL.value: 10,
        "Consultation": 10,
        "General Consultation": 10,
        AppointmentType.FOLLOW_UP.value: 5,
        "Follow-up": 5,
        "Follow-up Visit": 5,
        AppointmentType.SPECIALIST.value: 15,
        AppointmentType.DETAILED.value: 15,
        "Detailed Consultation": 15,
        "Detailed Specialist Review": 15,
    }

    @classmethod
    def get_duration_for_type(
        cls,
        appointment_type: Optional[str],
        default_minutes: int = 10,
        doctor_durations: Optional[Dict[str, int]] = None,
    ) -> int:
        if not appointment_type:
            return default_minutes
        if doctor_durations:
            if appointment_type in doctor_durations and doctor_durations[appointment_type]:
                return max(5, min(90, int(doctor_durations[appointment_type])))
            low = appointment_type.strip().lower()
            for k, v in doctor_durations.items():
                if v and (k.strip().lower() == low or ("follow" in low and "follow" in k.lower()) or ("detail" in low and "detail" in k.lower()) or ("general" in low and "general" in k.lower())):
                    return max(5, min(90, int(v)))
        if appointment_type in cls.DURATION_MAP:
            return cls.DURATION_MAP[appointment_type]
        low = appointment_type.strip().lower()
        if "follow" in low:
            return 5
        if "detail" in low or "specialist" in low:
            return 15
        if "general" in low or "consult" in low:
            return 10
        return default_minutes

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
        consultation_duration: Optional[int] = None,
        appointment_type: Optional[str] = None,
        regenerate_unbooked: bool = False,
    ) -> List[AppointmentSlot]:
        """
        Generates exact slots strictly inside the doctor's published free windows
        using their configured consultation duration (10 min / 5 min / 15 min or custom).
        """
        cls.release_expired_holds(db)

        avail_record = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == target_date
        ).first()

        is_avail, windows, _reason = AvailabilityEngine.get_effective_working_windows(
            db, doctor_id, target_date
        )

        # Parse doctor-configured visit type durations if set
        doc_durations: Optional[Dict[str, int]] = None
        if avail_record and getattr(avail_record, "consultation_durations_json", None):
            try:
                parsed = json.loads(avail_record.consultation_durations_json)
                if isinstance(parsed, dict):
                    doc_durations = parsed
            except Exception:
                doc_durations = None

        if consultation_duration is not None:
            duration = consultation_duration
        elif appointment_type:
            base_default = avail_record.consultation_minutes if avail_record else 10
            duration = cls.get_duration_for_type(appointment_type, default_minutes=base_default, doctor_durations=doc_durations)
        else:
            duration = avail_record.consultation_minutes if avail_record else 10
        duration = max(5, min(90, int(duration)))

        existing_slots = db.query(AppointmentSlot).filter(
            AppointmentSlot.doctor_id == doctor_id,
            AppointmentSlot.slot_date == target_date
        ).order_by(AppointmentSlot.starts_at.asc()).all()

        # If doctor is not available/published and has no booked/held slots, return existing (empty)
        if not is_avail or not windows:
            return existing_slots

        unbooked_avail = [
            s for s in existing_slots
            if s.status == SlotStatus.AVAILABLE.value and int(s.booked_count or 0) == 0
        ]
        # Reuse existing unbooked slots if they already match the requested consultation duration
        if existing_slots and not regenerate_unbooked:
            if not appointment_type or (unbooked_avail and all(int(s.duration_minutes or 0) == duration for s in unbooked_avail)):
                return existing_slots

        # Preserve any occupied/booked/held slots and carve fresh unbooked slots around them
        occupied_slots = [
            s for s in existing_slots
            if not (s.status == SlotStatus.AVAILABLE.value and int(s.booked_count or 0) == 0)
        ]
        if unbooked_avail:
            unbooked_ids = [s.id for s in unbooked_avail]
            db.query(AppointmentSlot).filter(
                AppointmentSlot.id.in_(unbooked_ids),
                AppointmentSlot.booked_count == 0,
                AppointmentSlot.status == SlotStatus.AVAILABLE.value,
            ).delete(synchronize_session=False)
            db.flush()

        def _overlaps_occupied(cand_start: datetime, cand_end: datetime) -> bool:
            c_s = cand_start.replace(tzinfo=None)
            c_e = cand_end.replace(tzinfo=None)
            for occ in occupied_slots:
                if not occ.starts_at:
                    continue
                o_s = occ.starts_at.replace(tzinfo=None)
                o_e = o_s + timedelta(minutes=int(occ.duration_minutes or 10))
                if c_s < o_e and c_e > o_s:
                    return True
            return False

        created_slots: List[AppointmentSlot] = []
        for win_start, win_end in windows:
            cursor = win_start
            while cursor + timedelta(minutes=duration) <= win_end:
                slot_end = cursor + timedelta(minutes=duration)
                if not _overlaps_occupied(cursor, slot_end):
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
                        status=SlotStatus.AVAILABLE.value,
                    )
                    db.add(new_slot)
                    created_slots.append(new_slot)
                cursor = slot_end

        db.commit()
        all_slots = db.query(AppointmentSlot).filter(
            AppointmentSlot.doctor_id == doctor_id,
            AppointmentSlot.slot_date == target_date
        ).order_by(AppointmentSlot.starts_at.asc()).all()
        return all_slots
