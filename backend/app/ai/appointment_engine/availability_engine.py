from datetime import date, datetime, time, timedelta, timezone
from typing import List, Tuple, Optional
from sqlalchemy.orm import Session

from app.models.appointment import (
    DoctorAvailability, DoctorBreak, DoctorLeave, DoctorStatus
)
from app.models.doctor_portal import DoctorHoliday
from app.models.user import Doctor


class AvailabilityEngine:
    """
    Parses doctor working hours, breaks, leaves, and current status.
    Computes effective working intervals for any given date.
    """

    @staticmethod
    def get_effective_working_windows(
        db: Session,
        doctor_id: int,
        target_date: date
    ) -> Tuple[bool, List[Tuple[datetime, datetime]], str]:
        """
        Returns:
            (is_available: bool, intervals: list of (start_dt, end_dt), status_reason: str)
        """
        # 1. Check doctor existence
        doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        if not doctor:
            return False, [], "Doctor not found"
        if not doctor.active or not doctor.approved_for_booking or not doctor.user or not doctor.user.is_active:
            return False, [], "Doctor is not approved for booking"
        if not doctor.hospital or not doctor.hospital.verified_by_mednexora or doctor.hospital.verification_status != "VERIFIED" or not doctor.hospital.approved_for_listing or not doctor.hospital.active:
            return False, [], "Hospital is not eligible for MedNexora booking"

        # 2. Check scheduled leaves
        leave = db.query(DoctorLeave).filter(
            DoctorLeave.doctor_id == doctor_id,
            DoctorLeave.start_date <= target_date,
            DoctorLeave.end_date >= target_date,
            DoctorLeave.status == "APPROVED"
        ).first()
        if leave:
            return False, [], f"Doctor on leave ({leave.reason or 'Approved Leave'})"

        # 2b. Check scheduled holidays
        holiday = db.query(DoctorHoliday).filter(
            DoctorHoliday.doctor_id == doctor_id,
            DoctorHoliday.holiday_date == target_date
        ).first()
        if holiday:
            return False, [], f"Doctor unavailable ({holiday.title})"

        # 3. Check doctor availability entry for this day
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == target_date
        ).first()

        # If explicit daily record exists, honor it strictly; otherwise allow standard Mon-Sat hours
        if avail:
            if not avail.is_available or avail.status == DoctorStatus.ON_LEAVE.value:
                return False, [], "Doctor is not scheduled on this day"
            if avail.status == DoctorStatus.UNAVAILABLE.value:
                return False, [], "Doctor is currently unavailable"
            if avail.status == DoctorStatus.EMERGENCY_DUTY.value:
                return False, [], "Doctor is currently on Emergency Duty"
            raw_start = avail.start_time
            raw_end = avail.end_time
        else:
            if target_date.strftime("%A") == "Sunday":
                return False, [], "Closed on Sunday"
            raw_start = "09:00"
            raw_end = "17:00"

        # 4. Parse start and end times
        try:
            start_parts = [int(p) for p in raw_start.split(":")]
            end_parts = [int(p) for p in raw_end.split(":")]
            day_start = datetime.combine(target_date, time(start_parts[0], start_parts[1]))
            day_end = datetime.combine(target_date, time(end_parts[0], end_parts[1]))
        except Exception:
            day_start = datetime.combine(target_date, time(9, 0))
            day_end = datetime.combine(target_date, time(17, 0))

        if day_end <= day_start:
            return False, [], "Invalid schedule: End time is before or equal to start time"

        # 5. Retrieve doctor breaks
        breaks = db.query(DoctorBreak).filter(
            DoctorBreak.doctor_id == doctor_id,
            ((DoctorBreak.availability_id == avail.id) | (DoctorBreak.availability_id == None)) if avail else (DoctorBreak.availability_id == None)
        ).all()

        break_windows = []
        for b in breaks:
            try:
                b_start_p = [int(p) for p in b.start_time.split(":")]
                b_end_p = [int(p) for p in b.end_time.split(":")]
                b_start = datetime.combine(target_date, time(b_start_p[0], b_start_p[1]))
                b_end = datetime.combine(target_date, time(b_end_p[0], b_end_p[1]))
                if b_end > b_start and b_start >= day_start and b_end <= day_end:
                    break_windows.append((b_start, b_end))
            except Exception:
                continue

        break_windows.sort(key=lambda x: x[0])

        # 6. Carve out uninterrupted intervals
        intervals: List[Tuple[datetime, datetime]] = []
        current_cursor = day_start

        for b_start, b_end in break_windows:
            if b_start > current_cursor:
                intervals.append((current_cursor, b_start))
            current_cursor = max(current_cursor, b_end)

        if current_cursor < day_end:
            intervals.append((current_cursor, day_end))

        return True, intervals, "Available"
