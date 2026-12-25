"""
Shared Atomic Slot Reservation & Appointment Creation Allocator.
Single source of truth for ALL MedNexora appointment booking paths
(Patient Portal AppointmentScheduler + UnifiedAppointmentEngine for
Online, Offline, Walk-In, Urgent, and Clinical Staff bookings).

Uses an atomic conditional SQL UPDATE (`booked_count < capacity`) so both
PostgreSQL (row locks) and SQLite (serialized write locks) enforce strict
single-capacity mutual exclusion without race double-bookings.
"""
from __future__ import annotations

import logging
import random
import time as pytime
import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import and_, case, or_, text, update as sa_update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.ai.appointment_engine.availability_engine import AvailabilityEngine
from app.ai.appointment_engine.queue_manager import QueueManager
from app.ai.appointment_engine.slot_optimizer import SlotOptimizer
from app.models.appointment import (
    Appointment,
    AppointmentHistory,
    AppointmentQueue,
    AppointmentSlot,
    AppointmentStatus,
    AppointmentType,
    BookingSource,
    DoctorAvailability,
    DoctorStatus,
    Notification,
    SlotStatus,
)
from app.models.hospital import Hospital
from app.models.user import Doctor, Patient
from app.services.event_processor import QueueEventProcessor

logger = logging.getLogger(__name__)


def _claim_slot_atomically(
    db: Session,
    *,
    slot_id: int,
    patient_id: Optional[int],
    now_cmp: datetime,
) -> int:
    """
    Shared atomic SQL conditional UPDATE incrementing `booked_count` only when
    `booked_count < capacity` and slot is AVAILABLE (or HELD by same patient/expired).
    Returns number of rows updated (1 on exclusive claim, 0 on full/unavailable).
    """
    cond_stmt = (
        sa_update(AppointmentSlot)
        .where(
            AppointmentSlot.id == slot_id,
            AppointmentSlot.booked_count < AppointmentSlot.capacity,
            or_(
                AppointmentSlot.status == SlotStatus.AVAILABLE.value,
                and_(
                    AppointmentSlot.status == SlotStatus.HELD.value,
                    or_(
                        AppointmentSlot.held_by_patient_id == patient_id,
                        AppointmentSlot.held_until.is_(None),
                        AppointmentSlot.held_until <= now_cmp,
                    ),
                ),
            ),
        )
        .values(
            booked_count=AppointmentSlot.booked_count + 1,
            status=case(
                (
                    AppointmentSlot.booked_count + 1 >= AppointmentSlot.capacity,
                    SlotStatus.BOOKED.value,
                ),
                else_=SlotStatus.AVAILABLE.value,
            ),
            held_by_patient_id=None,
            held_until=None,
        )
    )
    return int(db.execute(cond_stmt).rowcount or 0)


def _release_slot_atomically(db: Session, *, slot_id: int) -> int:
    """
    Shared atomic SQL conditional UPDATE decrementing `booked_count` when > 0
    and restoring `status = AVAILABLE` when below capacity.
    """
    stmt = (
        sa_update(AppointmentSlot)
        .where(AppointmentSlot.id == slot_id)
        .values(
            booked_count=case(
                (AppointmentSlot.booked_count > 0, AppointmentSlot.booked_count - 1),
                else_=0,
            ),
            status=case(
                (
                    AppointmentSlot.status.in_([SlotStatus.BOOKED.value, SlotStatus.AVAILABLE.value]),
                    SlotStatus.AVAILABLE.value,
                ),
                else_=AppointmentSlot.status,
            ),
        )
    )
    return int(db.execute(stmt).rowcount or 0)


def _prefix_for_source(source: str) -> str:
    return {
        BookingSource.ONLINE.value: "MED",
        BookingSource.OFFLINE.value: "OFF",
        BookingSource.WALK_IN.value: "WLK",
        BookingSource.URGENT.value: "URG",
        BookingSource.CLINICAL_STAFF.value: "CLN",
    }.get(source, "MED")


def reserve_slot_and_book_atomically(
    db: Session,
    *,
    patient_id: int,
    slot_id: Optional[int] = None,
    hospital_id: Optional[int] = None,
    doctor_id: Optional[int] = None,
    appointment_type: Optional[str] = None,
    booking_source: str = BookingSource.ONLINE.value,
    symptoms: Optional[str] = None,
    requirement: Optional[str] = None,
    created_by_user_id: Optional[int] = None,
    created_by_role: str = "patient",
    priority_level: str = "NORMAL",
    urgent_reason: Optional[str] = None,
    urgent_approved_by_doctor_id: Optional[int] = None,
    auto_check_in: bool = False,
    allow_emergency_override: bool = False,
    run_queue_events: bool = True,
) -> Tuple[bool, str, int, Optional[Appointment]]:
    """
    Shared atomic booking entrypoint used by both AppointmentScheduler.confirm_booking
    and UnifiedAppointmentEngine.book_appointment.

    Returns (success, message, http_status_code, appointment_or_none).
    """
    src_norm = (booking_source or BookingSource.ONLINE.value).upper()
    is_sqlite = bool(db.bind and db.bind.dialect.name == "sqlite")

    max_attempts = 25 if is_sqlite else 3
    for attempt in range(max_attempts):
        now = datetime.now(timezone.utc)
        now_cmp = now.replace(tzinfo=None) if is_sqlite else now
        try:
            # Ensure a clean transaction state before acquiring any write lock.
            if db.in_transaction():
                db.rollback()
            if is_sqlite:
                # Acquire RESERVED write lock upfront on SQLite to avoid
                # SHARED -> RESERVED upgrade deadlocks across concurrent workers.
                db.execute(text("BEGIN IMMEDIATE"))

            selected_slot: Optional[AppointmentSlot] = None

            if slot_id is not None:
                # Step 1: Atomic conditional UPDATE enforcing booked_count < capacity
                claimed_rows = _claim_slot_atomically(
                    db,
                    slot_id=slot_id,
                    patient_id=patient_id,
                    now_cmp=now_cmp,
                )
                if claimed_rows == 0:
                    existing = db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
                    db.rollback()
                    if not existing:
                        return False, "Appointment slot not found.", 404, None
                    if existing.status == SlotStatus.HELD.value and existing.held_by_patient_id != patient_id:
                        held_u = existing.held_until
                        if held_u and (held_u.tzinfo is None and now.replace(tzinfo=None) < held_u or held_u.tzinfo is not None and now < held_u):
                            return False, "Slot is temporarily held by another user.", 409, None
                    if existing.booked_count >= existing.capacity or existing.status == SlotStatus.BOOKED.value:
                        return False, "This slot has already been booked by another patient.", 409, None
                    return False, "This slot is no longer available.", 409, None

                selected_slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
                eff_doctor_id = doctor_id if doctor_id is not None else selected_slot.doctor_id
                eff_hospital_id = hospital_id if hospital_id is not None else selected_slot.hospital_id
                if selected_slot.doctor_id != eff_doctor_id or selected_slot.hospital_id != eff_hospital_id:
                    db.rollback()
                    return False, "Slot does not belong to the chosen doctor and hospital.", 400, None

                sched_start = selected_slot.starts_at
                sched_end = sched_start + timedelta(minutes=selected_slot.duration_minutes or 20)
                slot_date = selected_slot.slot_date
            else:
                if doctor_id is None or hospital_id is None:
                    db.rollback()
                    return False, "Doctor and hospital are required when no slot is provided.", 400, None
                eff_doctor_id = doctor_id
                eff_hospital_id = hospital_id
                today = now.date()
                is_avail, windows, reason = AvailabilityEngine.get_effective_working_windows(db, eff_doctor_id, today)
                if not is_avail and not allow_emergency_override:
                    db.rollback()
                    return False, reason or "Doctor is not available today.", 409, None

                avail_day = db.query(DoctorAvailability).filter(
                    DoctorAvailability.doctor_id == eff_doctor_id,
                    DoctorAvailability.available_date == today,
                ).first()
                max_wl = (avail_day.max_workload if avail_day else None) or (avail_day.max_patients if avail_day else None) or 25
                day_start = datetime.combine(today, time.min)
                day_end = datetime.combine(today, time.max)
                active_today = db.query(Appointment).filter(
                    Appointment.doctor_id == eff_doctor_id,
                    Appointment.scheduled_at >= day_start,
                    Appointment.scheduled_at <= day_end,
                    Appointment.status.notin_([AppointmentStatus.CANCELLED.value, AppointmentStatus.REJECTED.value]),
                ).count()
                if active_today >= max_wl and not allow_emergency_override:
                    db.rollback()
                    return False, f"Doctor's authorized daily capacity ({max_wl}) is full.", 409, None

                open_slots = db.query(AppointmentSlot).filter(
                    AppointmentSlot.doctor_id == eff_doctor_id,
                    AppointmentSlot.hospital_id == eff_hospital_id,
                    AppointmentSlot.slot_date == today,
                    AppointmentSlot.booked_count < AppointmentSlot.capacity,
                    AppointmentSlot.status == SlotStatus.AVAILABLE.value,
                ).order_by(AppointmentSlot.starts_at.asc()).all()

                if not open_slots:
                    open_slots = [
                        s for s in SlotOptimizer.generate_slots_for_doctor_day(db, eff_doctor_id, eff_hospital_id, today)
                        if s.status == SlotStatus.AVAILABLE.value and s.booked_count < s.capacity
                    ]

                claimed = None
                for cand in open_slots:
                    cand_res = db.execute(
                        sa_update(AppointmentSlot)
                        .where(
                            AppointmentSlot.id == cand.id,
                            AppointmentSlot.booked_count < AppointmentSlot.capacity,
                            AppointmentSlot.status == SlotStatus.AVAILABLE.value,
                        )
                        .values(
                            booked_count=AppointmentSlot.booked_count + 1,
                            status=case(
                                (
                                    AppointmentSlot.booked_count + 1 >= AppointmentSlot.capacity,
                                    SlotStatus.BOOKED.value,
                                ),
                                else_=SlotStatus.AVAILABLE.value,
                            ),
                        )
                    )
                    if cand_res.rowcount == 1:
                        claimed = db.query(AppointmentSlot).filter(AppointmentSlot.id == cand.id).first()
                        break

                if claimed:
                    selected_slot = claimed
                    sched_start = claimed.starts_at
                    sched_end = sched_start + timedelta(minutes=claimed.duration_minutes or 20)
                    slot_date = claimed.slot_date
                elif src_norm in (BookingSource.WALK_IN.value, BookingSource.URGENT.value) and (windows or allow_emergency_override):
                    sched_start = now
                    sched_end = now + timedelta(minutes=(avail_day.consultation_minutes if avail_day else 20))
                    slot_date = today
                else:
                    db.rollback()
                    return False, "No available slots remain for this doctor today.", 409, None

            # Validate entities & eligibility inside the atomic transaction (rollback undoes slot increment)
            patient = db.query(Patient).filter(Patient.id == patient_id).first()
            doctor = db.query(Doctor).filter(Doctor.id == eff_doctor_id).first()
            hospital = db.query(Hospital).filter(Hospital.id == eff_hospital_id).first()

            if not patient or not doctor or not hospital:
                db.rollback()
                return False, "Patient, doctor, or hospital record not found.", 404, None
            if doctor.hospital_id != eff_hospital_id:
                db.rollback()
                return False, "Selected doctor does not belong to this hospital.", 400, None
            if not doctor.active or not doctor.approved_for_booking or (doctor.user and not doctor.user.is_active):
                db.rollback()
                return False, "This doctor is not currently approved for booking.", 409, None
            if not hospital.verified_by_mednexora or hospital.verification_status != "VERIFIED" or not hospital.approved_for_listing or not hospital.active:
                db.rollback()
                return False, "This hospital is not currently eligible for MedNexora booking.", 409, None

            avail = db.query(DoctorAvailability).filter(
                DoctorAvailability.doctor_id == eff_doctor_id,
                DoctorAvailability.available_date == slot_date,
            ).first()
            if avail and avail.status in (DoctorStatus.ON_LEAVE.value, DoctorStatus.UNAVAILABLE.value):
                db.rollback()
                return False, f"Doctor is {avail.status} on this date.", 409, None
            if avail and avail.status == DoctorStatus.EMERGENCY_DUTY.value and not allow_emergency_override:
                db.rollback()
                return False, "Doctor is assigned to Emergency Duty; regular slot booking is paused.", 409, None

            overlap = db.query(Appointment).filter(
                Appointment.patient_id == patient_id,
                Appointment.doctor_id == eff_doctor_id,
                Appointment.scheduled_at == sched_start,
                Appointment.status.in_([
                    AppointmentStatus.PENDING.value,
                    AppointmentStatus.CONFIRMED.value,
                    AppointmentStatus.CHECKED_IN.value,
                    AppointmentStatus.WAITING.value,
                    AppointmentStatus.IN_CONSULTATION.value,
                ]),
            ).first()
            if overlap:
                db.rollback()
                return (
                    False,
                    f"Duplicate booking prevented: patient already has active appointment {overlap.appointment_code}.",
                    409,
                    None,
                )

            prefix = _prefix_for_source(src_norm)
            apt_code = f"{prefix}-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            app_type = appointment_type or AppointmentType.GENERAL.value
            init_status = (
                AppointmentStatus.WAITING.value
                if (auto_check_in or src_norm == BookingSource.WALK_IN.value)
                else AppointmentStatus.CONFIRMED.value
            )
            eff_user_id = created_by_user_id if created_by_user_id is not None else patient.user_id

            apt = Appointment(
                appointment_code=apt_code,
                patient_id=patient_id,
                hospital_id=eff_hospital_id,
                doctor_id=eff_doctor_id,
                slot_id=selected_slot.id if selected_slot else None,
                department=doctor.specialization or "General Medicine",
                appointment_type=app_type,
                requirement=requirement or symptoms,
                symptoms=symptoms,
                status=init_status,
                scheduled_at=sched_start,
                scheduled_end=sched_end,
                actual_arrival_time=now if init_status == AppointmentStatus.WAITING.value else None,
                priority_level=(priority_level or "NORMAL").upper(),
                booking_source=src_norm,
                created_by_user_id=eff_user_id,
                created_by_role=created_by_role,
                urgent_reason=urgent_reason,
                urgent_approval_status="APPROVED" if urgent_approved_by_doctor_id else None,
                urgent_approved_by_doctor_id=urgent_approved_by_doctor_id,
                checked_in_by_user_id=eff_user_id if init_status == AppointmentStatus.WAITING.value else None,
                created_at=now,
            )
            db.add(apt)
            db.flush()

            queue_pos = db.query(AppointmentQueue).join(Appointment).filter(
                Appointment.doctor_id == eff_doctor_id,
                Appointment.status.in_([
                    AppointmentStatus.WAITING.value,
                    AppointmentStatus.CONFIRMED.value,
                    AppointmentStatus.CHECKED_IN.value,
                ]),
            ).count() + 1
            token = QueueManager.generate_token(db, eff_hospital_id, sched_start.date())
            db.add(AppointmentQueue(
                appointment_id=apt.id,
                token=token,
                queue_position=1 if (priority_level or "").upper() == "URGENT" else queue_pos,
                estimated_wait_minutes=max(0, (queue_pos - 1) * 15),
                queue_status="WAITING" if init_status == AppointmentStatus.WAITING.value else "CONFIRMED",
                checked_in_at=now,
            ))
            db.add(AppointmentHistory(
                appointment_id=apt.id,
                status=init_status,
                note=f"Created via {src_norm} booking ({created_by_role}).",
                priority_level=(priority_level or "NORMAL").upper(),
                changed_by_user_id=eff_user_id,
                changed_by_role=created_by_role,
            ))

            if patient.user_id:
                db.add(Notification(
                    user_id=patient.user_id,
                    title=f"Appointment Confirmed ({apt_code})",
                    message=(
                        f"Your {src_norm.replace('_', ' ').title()} appointment with Dr. {doctor.full_name} "
                        f"at {hospital.name} is scheduled for {sched_start.strftime('%d %b %Y at %I:%M %p')}. Token: {token}."
                    ),
                    category="APPOINTMENT_BOOKED",
                    priority="HIGH" if (priority_level or "").upper() == "URGENT" else "NORMAL",
                    related_entity_type="Appointment",
                    related_entity_id=apt.id,
                ))
            if doctor.user_id:
                db.add(Notification(
                    user_id=doctor.user_id,
                    title=f"New {src_norm.replace('_', ' ').title()} Booking ({apt_code})",
                    message=(
                        f"{patient.full_name or 'Patient'} booked ({token}) for {sched_start.strftime('%d %b %Y %I:%M %p')}."
                        + (f" Urgent note: {urgent_reason}" if urgent_reason else "")
                    ),
                    category="APPOINTMENT_REQUEST",
                    priority="HIGH" if (priority_level or "").upper() == "URGENT" else "NORMAL",
                    related_entity_type="Appointment",
                    related_entity_id=apt.id,
                ))

            db.commit()
            db.refresh(apt)

            if run_queue_events:
                try:
                    QueueEventProcessor.process_event(
                        db=db,
                        event_type="PATIENT_CHECKED_IN" if init_status == AppointmentStatus.WAITING.value else "SCHEDULE_UPDATED",
                        doctor_id=eff_doctor_id,
                        appointment_id=apt.id,
                        hospital_id=eff_hospital_id,
                        payload={"booking_source": src_norm, "priority": (priority_level or "NORMAL").upper()},
                        event_time=now,
                    )
                except Exception:
                    pass

            return True, "Appointment confirmed successfully.", 200, apt

        except OperationalError as lock_err:
            db.rollback()
            msg_low = str(lock_err).lower()
            if ("locked" in msg_low or "busy" in msg_low) and attempt < max_attempts - 1:
                pytime.sleep(random.uniform(0.005, 0.030))
                continue
            return False, f"Database lock contention during slot reservation: {lock_err}", 409, None
        except Exception as err:
            db.rollback()
            return False, f"Failed to reserve slot: {err}", 500, None

    return False, "This slot is currently being reserved by another patient.", 409, None


def cancel_slot_and_appointment_atomically(
    db: Session,
    *,
    appointment_id: int,
    next_status: str = AppointmentStatus.CANCELLED.value,
    reason: str = "Cancelled",
    patient_id: Optional[int] = None,
    doctor_id: Optional[int] = None,
    actor_user_id: Optional[int] = None,
    actor_role: str = "patient",
    allowed_current_statuses: Optional[Tuple[str, ...]] = None,
    run_queue_events: bool = True,
) -> Tuple[bool, str, int, Optional[Appointment]]:
    """
    Shared atomic cancellation/rejection entrypoint.
    Uses a conditional UPDATE on Appointment.status so concurrent cancellation
    calls never decrement `booked_count` twice, followed by `_release_slot_atomically`.
    """
    is_sqlite = bool(db.bind and db.bind.dialect.name == "sqlite")
    max_attempts = 25 if is_sqlite else 3

    for attempt in range(max_attempts):
        now = datetime.now(timezone.utc)
        try:
            if db.in_transaction():
                db.rollback()
            if is_sqlite:
                db.execute(text("BEGIN IMMEDIATE"))

            conds = [Appointment.id == appointment_id]
            if patient_id is not None:
                conds.append(Appointment.patient_id == patient_id)
            if doctor_id is not None:
                conds.append(Appointment.doctor_id == doctor_id)

            if allowed_current_statuses:
                conds.append(Appointment.status.in_(list(allowed_current_statuses)))
            else:
                conds.append(Appointment.status.notin_([
                    AppointmentStatus.COMPLETED.value,
                    AppointmentStatus.CANCELLED.value,
                    AppointmentStatus.REJECTED.value,
                ]))

            upd_vals: Dict[str, Any] = {"status": next_status}
            if next_status == AppointmentStatus.REJECTED.value:
                upd_vals["rejection_reason"] = reason
            elif next_status == AppointmentStatus.CANCELLED.value:
                upd_vals["cancellation_reason"] = reason

            apt_upd = db.execute(sa_update(Appointment).where(*conds).values(**upd_vals))
            if (apt_upd.rowcount or 0) == 0:
                existing = db.query(Appointment).filter(Appointment.id == appointment_id).first()
                db.rollback()
                if not existing or (patient_id is not None and existing.patient_id != patient_id) or (doctor_id is not None and existing.doctor_id != doctor_id):
                    return False, "Appointment not found.", 404, None
                return False, f"Cannot transition appointment with status {existing.status}.", 400, None

            apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
            if apt.slot_id is not None:
                _release_slot_atomically(db, slot_id=apt.slot_id)
            if apt.queue_entry:
                apt.queue_entry.queue_status = next_status

            db.add(AppointmentHistory(
                appointment_id=apt.id,
                status=next_status,
                note=f"{next_status} by {actor_role}: {reason}",
                changed_by_user_id=actor_user_id,
                changed_by_role=actor_role,
            ))

            if apt.patient and apt.patient.user_id and actor_role != "patient":
                db.add(Notification(
                    user_id=apt.patient.user_id,
                    title=f"Appointment {next_status.title()} ({apt.appointment_code})",
                    message=f"Reason: {reason}",
                    category="APPOINTMENT_CANCELLED",
                    priority="HIGH",
                    related_entity_type="Appointment",
                    related_entity_id=apt.id,
                ))
            if apt.doctor and apt.doctor.user_id and actor_role == "patient":
                pat_label = apt.patient.full_name if apt.patient else "Patient"
                db.add(Notification(
                    user_id=apt.doctor.user_id,
                    title=f"Appointment Cancelled ({apt.appointment_code})",
                    message=f"{pat_label} cancelled their appointment scheduled for {apt.scheduled_at.strftime('%d %b %Y %I:%M %p')}.",
                    category="APPOINTMENT_CANCELLED",
                    priority="NORMAL",
                    related_entity_type="Appointment",
                    related_entity_id=apt.id,
                ))

            db.commit()
            db.refresh(apt)

            if run_queue_events:
                try:
                    QueueEventProcessor.process_event(
                        db=db,
                        event_type="PATIENT_CANCELLED",
                        doctor_id=apt.doctor_id,
                        appointment_id=apt.id,
                        hospital_id=apt.hospital_id,
                        payload={"reason": reason},
                        event_time=now,
                    )
                except Exception:
                    pass

            return True, "Appointment cancelled successfully.", 200, apt

        except OperationalError as lock_err:
            db.rollback()
            msg_low = str(lock_err).lower()
            if ("locked" in msg_low or "busy" in msg_low) and attempt < max_attempts - 1:
                pytime.sleep(random.uniform(0.005, 0.030))
                continue
            return False, f"Database lock contention during cancellation: {lock_err}", 409, None
        except Exception as err:
            db.rollback()
            return False, f"Failed to cancel appointment: {err}", 500, None

    return False, "Appointment cancellation contention; please retry.", 409, None


def reschedule_slot_and_appointment_atomically(
    db: Session,
    *,
    appointment_id: int,
    new_slot_id: int,
    reason: Optional[str] = None,
    patient_id: Optional[int] = None,
    doctor_id: Optional[int] = None,
    hospital_id: Optional[int] = None,
    actor_user_id: Optional[int] = None,
    actor_role: str = "receptionist",
    run_queue_events: bool = True,
) -> Tuple[bool, str, int, Optional[Appointment]]:
    """
    Shared atomic rescheduling entrypoint.
    Atomically claims the destination slot (`booked_count < capacity`),
    releases the previous slot, and updates the appointment in one transaction.
    """
    is_sqlite = bool(db.bind and db.bind.dialect.name == "sqlite")
    max_attempts = 25 if is_sqlite else 3

    for attempt in range(max_attempts):
        now = datetime.now(timezone.utc)
        now_cmp = now.replace(tzinfo=None) if is_sqlite else now
        try:
            if db.in_transaction():
                db.rollback()
            if is_sqlite:
                db.execute(text("BEGIN IMMEDIATE"))

            apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
            if not apt or (patient_id is not None and apt.patient_id != patient_id) or (doctor_id is not None and apt.doctor_id != doctor_id):
                db.rollback()
                return False, "Appointment not found.", 404, None
            if apt.status in (AppointmentStatus.COMPLETED.value, AppointmentStatus.CANCELLED.value, AppointmentStatus.REJECTED.value):
                db.rollback()
                return False, f"Cannot reschedule a {apt.status} appointment.", 400, None

            old_slot_id = apt.slot_id
            if old_slot_id == new_slot_id:
                db.rollback()
                return False, "Appointment is already assigned to this slot.", 400, None

            claimed_rows = _claim_slot_atomically(
                db,
                slot_id=new_slot_id,
                patient_id=apt.patient_id,
                now_cmp=now_cmp,
            )
            if claimed_rows == 0:
                new_slot_chk = db.query(AppointmentSlot).filter(AppointmentSlot.id == new_slot_id).first()
                db.rollback()
                if not new_slot_chk:
                    return False, "Replacement slot not found.", 404, None
                return False, "Selected replacement slot is not available.", 409, None

            new_slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == new_slot_id).first()
            eff_hospital_id = hospital_id if hospital_id is not None else apt.hospital_id
            if eff_hospital_id is not None and new_slot.hospital_id != eff_hospital_id:
                db.rollback()
                return False, "Replacement slot must belong to the same hospital.", 400, None

            # Release previous slot atomically
            if old_slot_id is not None:
                _release_slot_atomically(db, slot_id=old_slot_id)

            apt.slot_id = new_slot.id
            apt.doctor_id = new_slot.doctor_id
            apt.scheduled_at = new_slot.starts_at
            apt.scheduled_end = new_slot.starts_at + timedelta(minutes=new_slot.duration_minutes or 20)
            apt.status = AppointmentStatus.CONFIRMED.value
            if apt.queue_entry:
                apt.queue_entry.queue_status = "CONFIRMED"

            eff_actor_id = actor_user_id if actor_user_id is not None else (apt.patient.user_id if apt.patient else None)
            db.add(AppointmentHistory(
                appointment_id=apt.id,
                status="RESCHEDULED",
                note=f"Rescheduled to {new_slot.starts_at.strftime('%d %b %Y %I:%M %p')}. {reason or ''}".strip(),
                changed_by_user_id=eff_actor_id,
                changed_by_role=actor_role,
            ))
            if apt.patient and apt.patient.user_id:
                db.add(Notification(
                    user_id=apt.patient.user_id,
                    title=f"Appointment Rescheduled ({apt.appointment_code})",
                    message=f"Moved to {new_slot.starts_at.strftime('%d %b %Y at %I:%M %p')}. {reason or ''}".strip(),
                    category="APPOINTMENT_RESCHEDULED",
                    priority="HIGH",
                    related_entity_type="Appointment",
                    related_entity_id=apt.id,
                ))
            if apt.doctor and apt.doctor.user_id:
                db.add(Notification(
                    user_id=apt.doctor.user_id,
                    title=f"Appointment Rescheduled ({apt.appointment_code})",
                    message=f"Rescheduled {apt.appointment_code} to {new_slot.starts_at.strftime('%d %b %Y %I:%M %p')}.",
                    category="APPOINTMENT_RESCHEDULED",
                    priority="NORMAL",
                    related_entity_type="Appointment",
                    related_entity_id=apt.id,
                ))

            db.commit()
            db.refresh(apt)

            if run_queue_events:
                try:
                    QueueEventProcessor.process_event(
                        db=db,
                        event_type="SCHEDULE_UPDATED",
                        doctor_id=apt.doctor_id,
                        appointment_id=apt.id,
                        hospital_id=apt.hospital_id,
                        event_time=now,
                    )
                except Exception:
                    pass

            return True, "Appointment rescheduled successfully.", 200, apt

        except OperationalError as lock_err:
            db.rollback()
            msg_low = str(lock_err).lower()
            if ("locked" in msg_low or "busy" in msg_low) and attempt < max_attempts - 1:
                pytime.sleep(random.uniform(0.005, 0.030))
                continue
            return False, f"Database lock contention during rescheduling: {lock_err}", 409, None
        except Exception as err:
            db.rollback()
            return False, f"Failed to reschedule appointment: {err}", 500, None

    return False, "Appointment reschedule contention; please retry.", 409, None
