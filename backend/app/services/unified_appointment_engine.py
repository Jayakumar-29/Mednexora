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
from app.ai.appointment_engine.slot_allocator import (
    cancel_slot_and_appointment_atomically,
    reschedule_slot_and_appointment_atomically,
    reserve_slot_and_book_atomically,
)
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
        Atomic transaction booking shared across all appointment sources via
        reserve_slot_and_book_atomically (atomic conditional UPDATE booked_count < capacity).
        """
        ok, msg, code, apt = reserve_slot_and_book_atomically(
            db,
            patient_id=patient_id,
            slot_id=slot_id,
            hospital_id=hospital_id,
            doctor_id=doctor_id,
            appointment_type=appointment_type,
            booking_source=booking_source,
            symptoms=symptoms,
            requirement=requirement,
            created_by_user_id=created_by_user_id,
            created_by_role=created_by_role,
            priority_level=priority_level,
            urgent_reason=urgent_reason,
            urgent_approved_by_doctor_id=urgent_approved_by_doctor_id,
            auto_check_in=auto_check_in,
            allow_emergency_override=allow_emergency_override,
            run_queue_events=True,
        )
        if not ok or apt is None:
            raise HTTPException(status_code=code if code >= 400 else 409, detail=msg)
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
        ok, msg, code, apt = reschedule_slot_and_appointment_atomically(
            db,
            appointment_id=appointment_id,
            new_slot_id=new_slot_id,
            reason=reason,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            run_queue_events=True,
        )
        if not ok or apt is None:
            raise HTTPException(status_code=code if code >= 400 else 409, detail=msg)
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
        ok, msg, code, apt = cancel_slot_and_appointment_atomically(
            db,
            appointment_id=appointment_id,
            next_status=next_status,
            reason=reason,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            run_queue_events=True,
        )
        if not ok or apt is None:
            raise HTTPException(status_code=code if code >= 400 else 400, detail=msg)
        return apt
