"""
MedNexora Unified Appointment Management Engine.
Single source of truth across Patient Portal (ONLINE), Receptionist Portal
(OFFLINE, WALK_IN, URGENT), Doctor Portal, and Admin Portal.
Preserves atomic slot reservation, duplicate prevention, existing AI waiting-time
prediction pipeline, and cross-portal notifications.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.ai.appointment_engine.availability_engine import AvailabilityEngine
from app.ai.appointment_engine.conflict_detector import ConflictDetector
from app.ai.appointment_engine.queue_manager import QueueManager
from app.ai.appointment_engine.slot_optimizer import SlotOptimizer
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine
from app.core.security import hash_password
from app.models.appointment import (
    Appointment,
    AppointmentHistory,
    AppointmentQueue,
    AppointmentSlot,
    AppointmentStatus,
    BookingSource,
    DoctorAvailability,
    DoctorStatus,
    Notification,
    SlotStatus,
)
from app.models.hospital import Hospital
from app.models.receptionist_emergency import ReceptionistSessionLog, UrgentAppointmentRequest
from app.models.user import Doctor, Patient, Receptionist, User, UserRole
from app.services.event_processor import QueueEventProcessor


LIFE_THREATENING_KEYWORDS = (
    "chest pain",
    "heart attack",
    "stroke",
    "unconscious",
    "not breathing",
    "severe bleeding",
    "seizure",
    "anaphylaxis",
    "poison",
    "severe burn",
    "suicidal",
)


def _contains_life_threatening_keywords(text: Optional[str]) -> bool:
    low = (text or "").lower()
    return any(kw in low for kw in LIFE_THREATENING_KEYWORDS)


class UnifiedAppointmentEngine:
    """Shared transactional appointment & queue orchestration engine."""

    @staticmethod
    def search_or_register_patient(
        db: Session,
        *,
        full_name: str,
        mobile_number: str,
        date_of_birth: Optional[str] = None,
        age: Optional[int] = None,
        gender: Optional[str] = None,
        email: Optional[str] = None,
        address: Optional[str] = None,
        blood_group: Optional[str] = None,
        emergency_contact: Optional[str] = None,
    ) -> Tuple[Patient, bool]:
        """
        Prevents duplicate patient registrations by matching mobile number first.
        Returns (patient, created_new).
        """
        clean_mobile = "".join(ch for ch in (mobile_number or "") if ch.isdigit())
        if len(clean_mobile) > 10:
            clean_mobile = clean_mobile[-10:]
        if len(clean_mobile) < 10:
            raise HTTPException(status_code=422, detail="Valid 10-digit mobile number is required.")

        existing_user = db.query(User).filter(User.mobile_number.ilike(f"%{clean_mobile}")).first()
        if existing_user and existing_user.patient_profile:
            pat = existing_user.patient_profile
            if not pat.full_name and full_name:
                pat.full_name = full_name.strip()
            db.commit()
            return pat, False

        if existing_user and not existing_user.patient_profile:
            pat = Patient(
                user_id=existing_user.id,
                full_name=full_name.strip(),
                age=age,
                date_of_birth=date_of_birth,
                gender=gender,
                location=address,
                area=emergency_contact,
                blood_group=blood_group,
            )
            db.add(pat)
            db.commit()
            db.refresh(pat)
            return pat, True

        username_base = f"pat_{clean_mobile[-6:]}_{uuid.uuid4().hex[:4]}"
        user = User(
            username=username_base,
            password_hash=hash_password(f"Pat@{clean_mobile}"),
            role=UserRole.PATIENT.value,
            mobile_number=clean_mobile,
            is_active=True,
        )
        db.add(user)
        db.flush()

        pat = Patient(
            user_id=user.id,
            full_name=full_name.strip(),
            age=age,
            date_of_birth=date_of_birth,
            gender=gender,
            location=address or "Walk-In / Front Desk Registered",
            area=emergency_contact or email,
            blood_group=blood_group,
        )
        db.add(pat)
        db.commit()
        db.refresh(pat)
        return pat, True

    @staticmethod
    def _prefix_for_source(source: str) -> str:
        return {
            BookingSource.ONLINE.value: "MED",
            BookingSource.OFFLINE.value: "OFF",
            BookingSource.WALK_IN.value: "WLK",
            BookingSource.URGENT.value: "URG",
            BookingSource.CLINICAL_STAFF.value: "CLN",
        }.get(source, "MED")

    @classmethod
    def book_appointment(
        cls,
        db: Session,
        *,
        patient_id: int,
        hospital_id: int,
        doctor_id: int,
        slot_id: Optional[int] = None,
        appointment_type: str = "General Consultation",
        booking_source: str = BookingSource.OFFLINE.value,
        symptoms: Optional[str] = None,
        requirement: Optional[str] = None,
        created_by_user_id: Optional[int] = None,
        created_by_role: str = "receptionist",
        priority_level: str = "NORMAL",
        urgent_reason: Optional[str] = None,
        urgent_approved_by_doctor_id: Optional[int] = None,
        auto_check_in: bool = False,
        allow_emergency_override: bool = False,
    ) -> Appointment:
        """
        Atomic transaction booking shared across all appointment sources.
        Enforces hospital-doctor consistency, slot locks, duplicate prevention,
        queue token assignment, and waiting-time estimation.
        """
        SlotOptimizer.release_expired_holds(db)
        now = datetime.now(timezone.utc)

        patient = db.query(Patient).filter(Patient.id == patient_id).first()
        doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        hospital = db.query(Hospital).filter(Hospital.id == hospital_id).first()
        if not patient or not doctor or not hospital:
            raise HTTPException(status_code=404, detail="Patient, doctor, or hospital record not found.")
        if doctor.hospital_id != hospital_id:
            raise HTTPException(status_code=400, detail="Selected doctor does not belong to this hospital.")
        if not doctor.active or not doctor.approved_for_booking or (doctor.user and not doctor.user.is_active):
            raise HTTPException(status_code=409, detail="Selected doctor is currently inactive or unavailable for booking.")
        if not hospital.active or not hospital.approved_for_listing or hospital.verification_status != "VERIFIED":
            raise HTTPException(status_code=409, detail="Hospital is not active/verified for MedNexora bookings.")

        selected_slot: Optional[AppointmentSlot] = None
        if slot_id is not None:
            selected_slot = (
                db.query(AppointmentSlot)
                .filter(AppointmentSlot.id == slot_id)
                .with_for_update()
                .first()
            )
            if not selected_slot:
                raise HTTPException(status_code=404, detail="Appointment slot not found.")
            if selected_slot.doctor_id != doctor_id or selected_slot.hospital_id != hospital_id:
                raise HTTPException(status_code=400, detail="Slot does not belong to the chosen doctor and hospital.")
            if selected_slot.status in (SlotStatus.BOOKED.value, SlotStatus.BLOCKED.value, SlotStatus.CANCELLED.value):
                raise HTTPException(status_code=409, detail="This slot is no longer available.")
            if selected_slot.booked_count >= selected_slot.capacity:
                raise HTTPException(status_code=409, detail="Selected slot capacity is already full.")
            if selected_slot.status == SlotStatus.HELD.value and selected_slot.held_by_patient_id != patient_id:
                if selected_slot.held_until and selected_slot.held_until > now:
                    raise HTTPException(status_code=409, detail="Slot is temporarily held by another user.")

            avail = db.query(DoctorAvailability).filter(
                DoctorAvailability.doctor_id == doctor_id,
                DoctorAvailability.available_date == selected_slot.slot_date,
            ).first()
            if avail and avail.status in (DoctorStatus.ON_LEAVE.value, DoctorStatus.UNAVAILABLE.value):
                raise HTTPException(status_code=409, detail=f"Doctor is {avail.status} on this date.")
            if avail and avail.status == DoctorStatus.EMERGENCY_DUTY.value and not allow_emergency_override:
                raise HTTPException(status_code=409, detail="Doctor is assigned to Emergency Duty; regular slot booking is paused.")

            sched_start = selected_slot.starts_at
            sched_end = sched_start + timedelta(minutes=selected_slot.duration_minutes or 20)
        else:
            # Walk-in or approved urgent booking on today's schedule
            today = now.date()
            is_avail, windows, reason = AvailabilityEngine.get_effective_working_windows(db, doctor_id, today)
            if not is_avail and not allow_emergency_override:
                raise HTTPException(status_code=409, detail=reason or "Doctor is not available today.")

            avail = db.query(DoctorAvailability).filter(
                DoctorAvailability.doctor_id == doctor_id,
                DoctorAvailability.available_date == today,
            ).first()
            max_wl = (avail.max_workload if avail else None) or (avail.max_patients if avail else None) or 25
            day_start = datetime.combine(today, time.min)
            day_end = datetime.combine(today, time.max)
            active_today = db.query(Appointment).filter(
                Appointment.doctor_id == doctor_id,
                Appointment.scheduled_at >= day_start,
                Appointment.scheduled_at <= day_end,
                Appointment.status.notin_([AppointmentStatus.CANCELLED.value, AppointmentStatus.REJECTED.value]),
            ).count()
            if active_today >= max_wl and not allow_emergency_override:
                raise HTTPException(status_code=409, detail=f"Doctor's authorized daily capacity ({max_wl}) is full.")

            # Try matching earliest unbooked slot today first
            slots = db.query(AppointmentSlot).filter(
                AppointmentSlot.doctor_id == doctor_id,
                AppointmentSlot.slot_date == today,
                AppointmentSlot.status == SlotStatus.AVAILABLE.value,
            ).order_by(AppointmentSlot.starts_at.asc()).all()
            if not slots:
                slots = [
                    s for s in SlotOptimizer.generate_slots_for_doctor_day(db, doctor_id, hospital_id, today)
                    if s.status == SlotStatus.AVAILABLE.value
                ]
            open_slot = next((s for s in slots if s.booked_count < s.capacity), None)
            if open_slot:
                selected_slot = open_slot
                sched_start = open_slot.starts_at
                sched_end = sched_start + timedelta(minutes=open_slot.duration_minutes or 20)
            elif booking_source in (BookingSource.WALK_IN.value, BookingSource.URGENT.value) and (windows or allow_emergency_override):
                sched_start = now
                sched_end = now + timedelta(minutes=(avail.consultation_minutes if avail else 20))
            else:
                raise HTTPException(status_code=409, detail="No available slots remain for this doctor today.")

        # Duplicate check for patient with same doctor at same time or already queued active today
        overlap = db.query(Appointment).filter(
            Appointment.patient_id == patient_id,
            Appointment.doctor_id == doctor_id,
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
            raise HTTPException(
                status_code=409,
                detail=f"Duplicate booking prevented: patient already has active appointment {overlap.appointment_code}.",
            )

        if selected_slot:
            selected_slot.booked_count += 1
            if selected_slot.booked_count >= selected_slot.capacity:
                selected_slot.status = SlotStatus.BOOKED.value
            selected_slot.held_by_patient_id = None
            selected_slot.held_until = None

        src_norm = (booking_source or BookingSource.OFFLINE.value).upper()
        prefix = cls._prefix_for_source(src_norm)
        apt_code = f"{prefix}-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

        init_status = (
            AppointmentStatus.WAITING.value
            if (auto_check_in or src_norm == BookingSource.WALK_IN.value)
            else AppointmentStatus.CONFIRMED.value
        )

        apt = Appointment(
            appointment_code=apt_code,
            patient_id=patient_id,
            hospital_id=hospital_id,
            doctor_id=doctor_id,
            slot_id=selected_slot.id if selected_slot else None,
            department=doctor.specialization or "General Medicine",
            appointment_type=appointment_type or "General Consultation",
            requirement=requirement or symptoms,
            symptoms=symptoms,
            status=init_status,
            scheduled_at=sched_start,
            scheduled_end=sched_end,
            actual_arrival_time=now if init_status == AppointmentStatus.WAITING.value else None,
            priority_level=priority_level.upper(),
            booking_source=src_norm,
            created_by_user_id=created_by_user_id,
            created_by_role=created_by_role,
            urgent_reason=urgent_reason,
            urgent_approval_status="APPROVED" if urgent_approved_by_doctor_id else None,
            urgent_approved_by_doctor_id=urgent_approved_by_doctor_id,
            checked_in_by_user_id=created_by_user_id if init_status == AppointmentStatus.WAITING.value else None,
            created_at=now,
        )
        db.add(apt)
        db.flush()

        # Assign sequential token & initial queue entry
        queue_pos = db.query(AppointmentQueue).join(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_([AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value, AppointmentStatus.CHECKED_IN.value]),
        ).count() + 1
        token = QueueManager.generate_token(db, hospital_id, sched_start.date())
        db.add(AppointmentQueue(
            appointment_id=apt.id,
            token=token,
            queue_position=1 if priority_level.upper() == "URGENT" else queue_pos,
            estimated_wait_minutes=max(0, (queue_pos - 1) * 15),
            queue_status="WAITING" if init_status == AppointmentStatus.WAITING.value else "CONFIRMED",
            checked_in_at=now,
        ))
        db.add(AppointmentHistory(
            appointment_id=apt.id,
            status=init_status,
            note=f"Created via {src_norm} booking ({created_by_role}).",
            priority_level=priority_level.upper(),
            changed_by_user_id=created_by_user_id,
            changed_by_role=created_by_role,
        ))

        # Cross-portal notifications (Patient + Doctor)
        if patient.user_id:
            db.add(Notification(
                user_id=patient.user_id,
                title=f"Appointment Confirmed ({apt_code})",
                message=(
                    f"Your {src_norm.replace('_', ' ').title()} appointment with Dr. {doctor.full_name} "
                    f"at {hospital.name} is scheduled for {sched_start.strftime('%d %b %Y at %I:%M %p')}. Token: {token}."
                ),
                category="APPOINTMENT_BOOKED",
                priority="HIGH" if priority_level.upper() == "URGENT" else "NORMAL",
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
                priority="HIGH" if priority_level.upper() == "URGENT" else "NORMAL",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        db.commit()
        db.refresh(apt)

        try:
            QueueEventProcessor.process_event(
                db=db,
                event_type="PATIENT_CHECKED_IN" if init_status == AppointmentStatus.WAITING.value else "SCHEDULE_UPDATED",
                doctor_id=doctor_id,
                appointment_id=apt.id,
                hospital_id=hospital_id,
                payload={"booking_source": src_norm, "priority": priority_level},
                event_time=now,
            )
        except Exception:
            pass
        return apt

    @classmethod
    def check_in_patient(
        cls,
        db: Session,
        *,
        appointment_id: int,
        actor_user_id: int,
        actor_role: str = "receptionist",
    ) -> Appointment:
        now = datetime.now(timezone.utc)
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not apt:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        if apt.status in (AppointmentStatus.COMPLETED.value, AppointmentStatus.CANCELLED.value, AppointmentStatus.REJECTED.value):
            raise HTTPException(status_code=400, detail=f"Cannot check in appointment with status {apt.status}.")

        apt.status = AppointmentStatus.WAITING.value
        apt.actual_arrival_time = apt.actual_arrival_time or now
        apt.checked_in_by_user_id = actor_user_id
        if apt.queue_entry:
            apt.queue_entry.queue_status = "WAITING"
            apt.queue_entry.checked_in_at = now
        else:
            QueueManager.assign_queue_position(db, apt)

        db.add(AppointmentHistory(
            appointment_id=apt.id,
            status="CHECKED_IN",
            note=f"Checked in at reception desk ({actor_role}).",
            changed_by_user_id=actor_user_id,
            changed_by_role=actor_role,
        ))
        if apt.doctor and apt.doctor.user_id:
            pat_name = apt.patient.full_name if apt.patient else "Patient"
            tok = apt.queue_entry.token if apt.queue_entry else apt.appointment_code
            db.add(Notification(
                user_id=apt.doctor.user_id,
                title=f"Patient Arrived at Desk ({tok})",
                message=f"{pat_name} has checked in for {apt.appointment_code} and is waiting in queue.",
                category="PATIENT_ARRIVAL",
                priority="HIGH",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        if apt.patient and apt.patient.user_id:
            tok = apt.queue_entry.token if apt.queue_entry else apt.appointment_code
            db.add(Notification(
                user_id=apt.patient.user_id,
                title=f"Checked In · Token {tok}",
                message=f"You are checked in at {apt.hospital.name if apt.hospital else 'hospital'}. Live waiting time is tracking on your dashboard.",
                category="PATIENT_CHECKIN",
                priority="NORMAL",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        db.commit()

        QueueEventProcessor.process_event(
            db=db,
            event_type="PATIENT_CHECKED_IN",
            doctor_id=apt.doctor_id,
            appointment_id=apt.id,
            hospital_id=apt.hospital_id,
            event_time=now,
        )
        db.refresh(apt)
        return apt

    @classmethod
    def reschedule_appointment(
        cls,
        db: Session,
        *,
        appointment_id: int,
        new_slot_id: int,
        reason: Optional[str],
        actor_user_id: int,
        actor_role: str = "receptionist",
    ) -> Appointment:
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not apt:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        if apt.status in (AppointmentStatus.COMPLETED.value, AppointmentStatus.CANCELLED.value):
            raise HTTPException(status_code=400, detail=f"Cannot reschedule a {apt.status} appointment.")

        new_slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == new_slot_id).with_for_update().first()
        if not new_slot:
            raise HTTPException(status_code=404, detail="Replacement slot not found.")
        if new_slot.hospital_id != apt.hospital_id:
            raise HTTPException(status_code=400, detail="Replacement slot must belong to the same hospital.")
        if new_slot.status != SlotStatus.AVAILABLE.value or new_slot.booked_count >= new_slot.capacity:
            raise HTTPException(status_code=409, detail="Selected replacement slot is not available.")

        # Release old slot
        if apt.slot:
            apt.slot.booked_count = max(0, apt.slot.booked_count - 1)
            apt.slot.status = SlotStatus.AVAILABLE.value

        new_slot.booked_count += 1
        if new_slot.booked_count >= new_slot.capacity:
            new_slot.status = SlotStatus.BOOKED.value

        apt.slot_id = new_slot.id
        apt.doctor_id = new_slot.doctor_id
        apt.scheduled_at = new_slot.starts_at
        apt.scheduled_end = new_slot.starts_at + timedelta(minutes=new_slot.duration_minutes or 20)
        apt.status = AppointmentStatus.CONFIRMED.value
        if apt.queue_entry:
            apt.queue_entry.queue_status = "CONFIRMED"

        db.add(AppointmentHistory(
            appointment_id=apt.id,
            status="RESCHEDULED",
            note=f"Rescheduled to {new_slot.starts_at.strftime('%d %b %Y %I:%M %p')}. {reason or ''}".strip(),
            changed_by_user_id=actor_user_id,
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
                message=f"Front desk rescheduled {apt.appointment_code} to {new_slot.starts_at.strftime('%d %b %Y %I:%M %p')}.",
                category="APPOINTMENT_RESCHEDULED",
                priority="NORMAL",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        db.commit()

        QueueEventProcessor.process_event(
            db=db,
            event_type="SCHEDULE_UPDATED",
            doctor_id=apt.doctor_id,
            appointment_id=apt.id,
            hospital_id=apt.hospital_id,
        )
        db.refresh(apt)
        return apt

    @classmethod
    def cancel_or_reject_appointment(
        cls,
        db: Session,
        *,
        appointment_id: int,
        next_status: str,  # CANCELLED, REJECTED, NO_SHOW
        reason: str,
        actor_user_id: int,
        actor_role: str = "receptionist",
    ) -> Appointment:
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not apt:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        if apt.status == AppointmentStatus.COMPLETED.value:
            raise HTTPException(status_code=400, detail="Cannot cancel or reject a completed consultation.")

        apt.status = next_status
        if next_status == AppointmentStatus.REJECTED.value:
            apt.rejection_reason = reason
        elif next_status == AppointmentStatus.CANCELLED.value:
            apt.cancellation_reason = reason

        if apt.slot:
            apt.slot.booked_count = max(0, apt.slot.booked_count - 1)
            apt.slot.status = SlotStatus.AVAILABLE.value
        if apt.queue_entry:
            apt.queue_entry.queue_status = next_status

        db.add(AppointmentHistory(
            appointment_id=apt.id,
            status=next_status,
            note=f"{next_status} by {actor_role}: {reason}",
            changed_by_user_id=actor_user_id,
            changed_by_role=actor_role,
        ))
        if apt.patient and apt.patient.user_id:
            db.add(Notification(
                user_id=apt.patient.user_id,
                title=f"Appointment {next_status.title()} ({apt.appointment_code})",
                message=f"Reason: {reason}",
                category=f"APPOINTMENT_{next_status}",
                priority="HIGH",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        if apt.doctor and apt.doctor.user_id:
            db.add(Notification(
                user_id=apt.doctor.user_id,
                title=f"Appointment {next_status.title()} ({apt.appointment_code})",
                message=f"{actor_role.title()} marked {apt.appointment_code} as {next_status}: {reason}",
                category=f"APPOINTMENT_{next_status}",
                priority="NORMAL",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        db.commit()

        try:
            QueueEventProcessor.process_event(
                db=db,
                event_type="PATIENT_NO_SHOW" if next_status == AppointmentStatus.NO_SHOW.value else "PATIENT_CANCELLED",
                doctor_id=apt.doctor_id,
                appointment_id=apt.id,
                hospital_id=apt.hospital_id,
                payload={"reason": reason},
            )
        except Exception:
            pass
        db.refresh(apt)
        return apt
