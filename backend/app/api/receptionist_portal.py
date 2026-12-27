"""
MedNexora Receptionist Portal API Router (/api/receptionist/*).
Isolated per-hospital front-desk operations covering patient registration,
online/offline/walk-in/urgent appointments, doctor availability & slots,
live AI waiting-time queue, rescheduling/cancellations, emergency arrival
coordination, patient notifications, fee slips, reports, and staff settings.
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.ai.appointment_engine.slot_optimizer import SlotOptimizer
from app.ai.waiting_time.features import FeatureEngineeringService
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine
from app.api.deps import get_current_receptionist
from app.core.security import hash_password, verify_password
from app.database.session import get_db
from app.models.appointment import (
    Appointment,
    AppointmentHistory,
    AppointmentQueue,
    AppointmentSlot,
    AppointmentStatus,
    BookingSource,
    DoctorAvailability,
    DoctorBreak,
    DoctorLeave,
    DoctorStatus,
    EmergencyCase,
    Notification,
    SlotStatus,
)
from app.models.receptionist_emergency import (
    EmergencyNotificationLog,
    ReceptionistSessionLog,
    UrgentAppointmentRequest,
)
from app.models.user import Doctor, Patient, Receptionist, User
from app.services.emergency_service import EmergencyService, normalize_emergency_status
from app.services.unified_appointment_engine import (
    LIFE_THREATENING_KEYWORDS,
    UnifiedAppointmentEngine,
    _contains_life_threatening_keywords,
)

router = APIRouter(prefix="/receptionist", tags=["Receptionist Portal"])


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def _log_rec_action(
    db: Session,
    rec: Receptionist,
    action: str,
    entity_type: Optional[str],
    entity_id: Any,
    detail: str,
) -> None:
    db.add(
        ReceptionistSessionLog(
            receptionist_id=rec.id,
            user_id=rec.user_id,
            hospital_id=rec.hospital_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            detail=detail,
            created_at=datetime.now(timezone.utc),
        )
    )


def _serialize_receptionist_appointment(apt: Appointment, db: Session) -> Dict[str, Any]:
    wait_mins = float(apt.queue_entry.estimated_wait_minutes) if apt.queue_entry else 15.0
    if apt.status in (
        AppointmentStatus.CONFIRMED.value,
        AppointmentStatus.CHECKED_IN.value,
        AppointmentStatus.WAITING.value,
        AppointmentStatus.IN_CONSULTATION.value,
    ):
        try:
            pred = HybridWaitingTimeEngine.predict(db, apt.id, persist_prediction=False)
            wait_mins = float(pred.get("waiting_time", wait_mins))
        except Exception:
            pass

    q_status = apt.queue_entry.queue_status if apt.queue_entry else apt.status
    if apt.status == AppointmentStatus.CONFIRMED.value and q_status == "CONFIRMED":
        queue_stage = "BOOKED"
    elif apt.status == AppointmentStatus.WAITING.value:
        queue_stage = "CALLED" if q_status == "CALLED" else ("CHECKED_IN" if apt.actual_arrival_time and q_status == "CHECKED_IN" else "WAITING")
    else:
        queue_stage = apt.status

    return {
        "id": apt.id,
        "appointment_code": apt.appointment_code,
        "patient_id": apt.patient_id,
        "patient_code": f"PAT-{apt.patient_id:04d}",
        "patient_name": apt.patient.full_name if apt.patient else "Patient",
        "patient_mobile": apt.patient.user.mobile_number if apt.patient and apt.patient.user else None,
        "hospital_id": apt.hospital_id,
        "hospital_name": apt.hospital.name if apt.hospital else "Hospital",
        "doctor_id": apt.doctor_id,
        "doctor_name": apt.doctor.full_name if apt.doctor else "On-Duty Specialist",
        "department": apt.department,
        "appointment_type": apt.appointment_type,
        "booking_source": getattr(apt, "booking_source", None) or "ONLINE",
        "created_by_role": getattr(apt, "created_by_role", None) or "patient",
        "priority_level": getattr(apt, "priority_level", None) or "NORMAL",
        "status": apt.status,
        "queue_stage": queue_stage,
        "token": apt.queue_entry.token if apt.queue_entry else f"T-{apt.id + 100}",
        "queue_position": apt.queue_entry.queue_position if apt.queue_entry else 1,
        "estimated_wait_minutes": round(wait_mins, 1),
        "scheduled_at": apt.scheduled_at.isoformat() if apt.scheduled_at else None,
        "scheduled_label": apt.scheduled_at.strftime("%d %b %Y, %I:%M %p") if apt.scheduled_at else "",
        "arrival_time": apt.actual_arrival_time.strftime("%I:%M %p") if apt.actual_arrival_time else None,
        "symptoms": apt.symptoms or apt.requirement,
        "urgent_reason": getattr(apt, "urgent_reason", None),
        "urgent_approval_status": getattr(apt, "urgent_approval_status", None),
        "rejection_reason": getattr(apt, "rejection_reason", None),
        "cancellation_reason": getattr(apt, "cancellation_reason", None),
        "consultation_fee": apt.doctor.consultation_fee if apt.doctor and apt.doctor.consultation_fee else 500.0,
        "created_at": apt.created_at.isoformat() if apt.created_at else None,
    }


# ==============================================================================
# DASHBOARD
# ==============================================================================


@router.get("/dashboard")
def get_receptionist_dashboard(
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    today = now.date()
    today_start = datetime.combine(today, time.min)
    today_end = datetime.combine(today, time.max)

    apts = (
        db.query(Appointment)
        .options(
            joinedload(Appointment.patient).joinedload(Patient.user),
            joinedload(Appointment.doctor),
            joinedload(Appointment.hospital),
            joinedload(Appointment.queue_entry),
        )
        .filter(Appointment.hospital_id == current_rec.hospital_id)
        .order_by(Appointment.scheduled_at.asc())
        .all()
    )

    todays_apts = [a for a in apts if a.scheduled_at and today_start <= _naive(a.scheduled_at) <= today_end]
    upcoming_apts = [
        a for a in apts
        if a.scheduled_at and _naive(a.scheduled_at) >= now.replace(tzinfo=None)
        and a.status in (AppointmentStatus.PENDING.value, AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value)
    ]

    doctors = db.query(Doctor).filter(Doctor.hospital_id == current_rec.hospital_id, Doctor.active.is_(True)).all()
    avail_rows = db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id.in_([d.id for d in doctors] or [-1]),
        DoctorAvailability.available_date == today,
    ).all()
    avail_by_doc = {a.doctor_id: a for a in avail_rows}

    doc_cards = []
    docs_available = 0
    docs_consulting = 0
    docs_unavailable = 0
    for d in doctors:
        av = avail_by_doc.get(d.id)
        st = av.status if av else DoctorStatus.AVAILABLE.value
        if any(a.doctor_id == d.id and a.status == AppointmentStatus.IN_CONSULTATION.value for a in todays_apts):
            st = DoctorStatus.IN_CONSULTATION.value
        if st == DoctorStatus.IN_CONSULTATION.value:
            docs_consulting += 1
        elif st in (DoctorStatus.UNAVAILABLE.value, DoctorStatus.ON_LEAVE.value):
            docs_unavailable += 1
        else:
            docs_available += 1
        doc_cards.append({
            "doctor_id": d.id,
            "doctor_code": d.doctor_id,
            "full_name": d.full_name,
            "specialization": d.specialization,
            "status": st,
            "start_time": av.start_time if av else "09:00",
            "end_time": av.end_time if av else "17:00",
            "waiting_count": sum(1 for a in todays_apts if a.doctor_id == d.id and a.status in (AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value)),
        })

    emgs = db.query(EmergencyCase).filter(EmergencyCase.hospital_id == current_rec.hospital_id).all()
    active_emgs = [e for e in emgs if normalize_emergency_status(e.arrival_status) not in ("COMPLETED", "CANCELLED", "TRANSFERRED")]

    urgent_pending = (
        db.query(UrgentAppointmentRequest)
        .filter(
            UrgentAppointmentRequest.hospital_id == current_rec.hospital_id,
            UrgentAppointmentRequest.approval_status == "PENDING_APPROVAL",
        )
        .count()
    )

    recent_logs = (
        db.query(ReceptionistSessionLog)
        .filter(ReceptionistSessionLog.hospital_id == current_rec.hospital_id)
        .order_by(ReceptionistSessionLog.created_at.desc())
        .limit(12)
        .all()
    )
    notifs = (
        db.query(Notification)
        .filter(Notification.user_id == current_rec.user_id)
        .order_by(Notification.created_at.desc())
        .limit(15)
        .all()
    )

    live_queue = [
        _serialize_receptionist_appointment(a, db)
        for a in todays_apts
        if a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.CHECKED_IN.value, AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value)
    ]

    return {
        "receptionist": {
            "id": current_rec.id,
            "receptionist_id": current_rec.receptionist_id,
            "full_name": current_rec.full_name,
            "hospital_id": current_rec.hospital_id,
            "hospital_name": current_rec.hospital.name if current_rec.hospital else "Hospital",
            "department": current_rec.department,
            "shift": current_rec.shift,
            "counter_number": current_rec.counter_number,
        },
        "kpis": {
            "total_appointments_today": len(todays_apts),
            "online_appointments": sum(1 for a in apts if (getattr(a, "booking_source", "ONLINE") or "ONLINE") == "ONLINE"),
            "offline_appointments": sum(1 for a in apts if getattr(a, "booking_source", None) == "OFFLINE"),
            "walk_in_patients": sum(1 for a in apts if getattr(a, "booking_source", None) == "WALK_IN"),
            "urgent_appointments": sum(1 for a in apts if getattr(a, "booking_source", None) == "URGENT" or (a.priority_level or "").upper() == "URGENT"),
            "pending_urgent_approvals": urgent_pending,
            "pending_appointments": sum(1 for a in apts if a.status == AppointmentStatus.PENDING.value),
            "confirmed_appointments": sum(1 for a in apts if a.status == AppointmentStatus.CONFIRMED.value),
            "cancelled_appointments": sum(1 for a in apts if a.status == AppointmentStatus.CANCELLED.value),
            "completed_appointments": sum(1 for a in apts if a.status == AppointmentStatus.COMPLETED.value),
            "patients_waiting": sum(1 for a in todays_apts if a.status in (AppointmentStatus.WAITING.value, AppointmentStatus.CHECKED_IN.value)),
            "doctors_available": docs_available,
            "doctors_consulting": docs_consulting,
            "doctors_unavailable": docs_unavailable,
            "active_emergencies": len(active_emgs),
        },
        "todays_appointments": [_serialize_receptionist_appointment(a, db) for a in todays_apts[:25]],
        "upcoming_appointments": [_serialize_receptionist_appointment(a, db) for a in upcoming_apts[:15]],
        "live_queue": live_queue[:20],
        "doctor_availability": doc_cards,
        "recent_activities": [
            {
                "id": l.id,
                "action": l.action,
                "detail": l.detail,
                "created_at": l.created_at.strftime("%d %b, %I:%M %p") if l.created_at else "",
            }
            for l in recent_logs
        ],
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "priority": getattr(n, "priority", "NORMAL"),
                "is_read": bool(n.is_read),
                "created_at": n.created_at.strftime("%d %b, %I:%M %p") if n.created_at else "",
            }
            for n in notifs
        ],
    }


# ==============================================================================
# PATIENT REGISTRATION & SEARCH
# ==============================================================================


class ReceptionistPatientRegister(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    mobile_number: str = Field(..., min_length=10, max_length=20)
    date_of_birth: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    blood_group: Optional[str] = None
    emergency_contact: Optional[str] = None


class ReceptionistPatientUpdate(BaseModel):
    full_name: Optional[str] = None
    mobile_number: Optional[str] = None
    date_of_birth: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    address: Optional[str] = None
    blood_group: Optional[str] = None
    emergency_contact: Optional[str] = None


@router.get("/patients")
def search_receptionist_patients(
    q: Optional[str] = Query(None),
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    query = db.query(Patient).options(joinedload(Patient.user))
    if q and q.strip():
        ql = q.strip()
        num_id = None
        if ql.upper().startswith("PAT-") and ql[4:].isdigit():
            num_id = int(ql[4:])
        elif ql.isdigit() and len(ql) < 7:
            num_id = int(ql)
        if num_id is not None:
            query = query.filter(Patient.id == num_id)
        else:
            query = query.join(User).filter(
                (Patient.full_name.ilike(f"%{ql}%"))
                | (User.mobile_number.ilike(f"%{ql}%"))
                | (User.username.ilike(f"%{ql}%"))
            )
        patients = query.order_by(Patient.id.desc()).limit(40).all()
    else:
        hosp_pat_ids = [
            row[0] for row in db.query(Appointment.patient_id).filter(Appointment.hospital_id == current_rec.hospital_id).distinct().all()
        ]
        patients = (
            db.query(Patient).options(joinedload(Patient.user))
            .order_by(Patient.id.desc())
            .limit(40)
            .all()
            if not hosp_pat_ids
            else db.query(Patient).options(joinedload(Patient.user)).filter(Patient.id.in_(hosp_pat_ids)).order_by(Patient.id.desc()).limit(40).all()
        )

    out = []
    for p in patients:
        hosp_apts = db.query(Appointment).filter(
            Appointment.patient_id == p.id,
            Appointment.hospital_id == current_rec.hospital_id,
        ).all()
        out.append({
            "id": p.id,
            "patient_code": f"PAT-{p.id:04d}",
            "full_name": p.full_name or (p.user.username if p.user else "Patient"),
            "mobile_number": p.user.mobile_number if p.user else None,
            "age": p.age,
            "date_of_birth": p.date_of_birth,
            "gender": p.gender,
            "address": p.location,
            "emergency_contact": p.area,
            "blood_group": p.blood_group,
            "hospital_visits_count": len(hosp_apts),
            "checkins_count": sum(1 for a in hosp_apts if a.actual_arrival_time is not None),
        })
    return {"total": len(out), "patients": out}


@router.post("/patients")
def register_or_find_patient(
    payload: ReceptionistPatientRegister,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    pat, created_new = UnifiedAppointmentEngine.search_or_register_patient(
        db=db,
        full_name=payload.full_name,
        mobile_number=payload.mobile_number,
        date_of_birth=payload.date_of_birth,
        age=payload.age,
        gender=payload.gender,
        email=payload.email,
        address=payload.address,
        blood_group=payload.blood_group,
        emergency_contact=payload.emergency_contact,
    )
    _log_rec_action(
        db,
        current_rec,
        "REGISTER_PATIENT" if created_new else "REUSE_EXISTING_PATIENT",
        "Patient",
        pat.id,
        f"{'Registered' if created_new else 'Matched existing'} patient PAT-{pat.id:04d} ({pat.full_name})",
    )
    db.commit()
    return {
        "created_new": created_new,
        "message": (
            f"New patient registered (ID: PAT-{pat.id:04d})."
            if created_new
            else f"Existing patient record found and linked (ID: PAT-{pat.id:04d}). Duplicate avoided."
        ),
        "patient": {
            "id": pat.id,
            "patient_code": f"PAT-{pat.id:04d}",
            "full_name": pat.full_name,
            "mobile_number": pat.user.mobile_number if pat.user else payload.mobile_number,
            "age": pat.age,
            "date_of_birth": pat.date_of_birth,
            "gender": pat.gender,
            "address": pat.location,
            "blood_group": pat.blood_group,
            "emergency_contact": pat.area,
        },
    }


@router.put("/patients/{patient_id}")
def update_receptionist_patient(
    patient_id: int,
    payload: ReceptionistPatientUpdate,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    pat = db.query(Patient).options(joinedload(Patient.user)).filter(Patient.id == patient_id).first()
    if not pat:
        raise HTTPException(status_code=404, detail="Patient not found.")
    if payload.full_name is not None:
        pat.full_name = payload.full_name.strip()
    if payload.age is not None:
        pat.age = payload.age
    if payload.date_of_birth is not None:
        pat.date_of_birth = payload.date_of_birth
    if payload.gender is not None:
        pat.gender = payload.gender
    if payload.address is not None:
        pat.location = payload.address
    if payload.blood_group is not None:
        pat.blood_group = payload.blood_group
    if payload.emergency_contact is not None:
        pat.area = payload.emergency_contact
    if payload.mobile_number is not None and pat.user:
        dup = db.query(User).filter(User.mobile_number == payload.mobile_number.strip(), User.id != pat.user.id).first()
        if dup:
            raise HTTPException(status_code=409, detail="Another account already uses this mobile number.")
        pat.user.mobile_number = payload.mobile_number.strip()

    _log_rec_action(db, current_rec, "UPDATE_PATIENT", "Patient", pat.id, f"Updated demographics for PAT-{pat.id:04d}")
    db.commit()
    return {"success": True, "patient_code": f"PAT-{pat.id:04d}"}


@router.get("/patients/{patient_id}/history")
def get_receptionist_patient_history(
    patient_id: int,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    pat = db.query(Patient).options(joinedload(Patient.user)).filter(Patient.id == patient_id).first()
    if not pat:
        raise HTTPException(status_code=404, detail="Patient not found.")
    apts = (
        db.query(Appointment)
        .options(joinedload(Appointment.doctor), joinedload(Appointment.queue_entry))
        .filter(Appointment.patient_id == patient_id, Appointment.hospital_id == current_rec.hospital_id)
        .order_by(Appointment.scheduled_at.desc())
        .all()
    )
    return {
        "patient_code": f"PAT-{pat.id:04d}",
        "full_name": pat.full_name,
        "mobile_number": pat.user.mobile_number if pat.user else None,
        "appointments": [_serialize_receptionist_appointment(a, db) for a in apts],
        "check_ins": [
            {
                "appointment_code": a.appointment_code,
                "token": a.queue_entry.token if a.queue_entry else None,
                "checked_in_at": a.actual_arrival_time.isoformat() if a.actual_arrival_time else None,
                "status": a.status,
            }
            for a in apts
            if a.actual_arrival_time is not None
        ],
    }


# ==============================================================================
# UNIFIED APPOINTMENTS (ONLINE, OFFLINE, WALK-IN, URGENT, RESCHEDULE, CANCEL)
# ==============================================================================


class ReceptionistAppointmentAction(BaseModel):
    action: str = Field(..., pattern="^(VERIFY|CONFIRM|REJECT|CANCEL|MARK_ARRIVED|MARK_NO_SHOW|SEND_CONFIRMATION)$")
    reason: Optional[str] = None


class ReceptionistRescheduleRequest(BaseModel):
    new_slot_id: int
    reason: Optional[str] = "Rescheduled at reception desk"


class OfflineBookRequest(BaseModel):
    patient_id: int
    doctor_id: int
    slot_id: int
    appointment_type: Optional[str] = "General Consultation"
    symptoms: Optional[str] = None
    auto_check_in: bool = False


class WalkInBookRequest(BaseModel):
    patient_id: int
    doctor_id: int
    slot_id: Optional[int] = None
    appointment_type: Optional[str] = "General Consultation"
    symptoms: Optional[str] = None


class UrgentRequestCreate(BaseModel):
    patient_id: int
    doctor_id: int
    department: Optional[str] = None
    reason: str = Field(..., min_length=4, max_length=1500)
    requested_slot_id: Optional[int] = None


@router.get("/appointments")
def list_receptionist_appointments(
    source: str = Query("ALL"),
    status_filter: str = Query("ALL"),
    doctor_id: Optional[int] = None,
    target_date: Optional[date] = None,
    q: Optional[str] = None,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Appointment)
        .options(
            joinedload(Appointment.patient).joinedload(Patient.user),
            joinedload(Appointment.doctor),
            joinedload(Appointment.hospital),
            joinedload(Appointment.queue_entry),
        )
        .filter(Appointment.hospital_id == current_rec.hospital_id)
    )
    if doctor_id:
        query = query.filter(Appointment.doctor_id == doctor_id)
    apts = query.order_by(Appointment.scheduled_at.desc()).limit(250).all()

    out = []
    for a in apts:
        src = (getattr(a, "booking_source", None) or "ONLINE").upper()
        if source != "ALL" and src != source.upper():
            continue
        if status_filter != "ALL" and a.status.upper() != status_filter.upper():
            continue
        if target_date and a.scheduled_at and a.scheduled_at.date() != target_date:
            continue
        row = _serialize_receptionist_appointment(a, db)
        if q and q.strip():
            ql = q.strip().lower()
            hay = f"{row['appointment_code']} {row['patient_name']} {row['patient_code']} {row['patient_mobile'] or ''} {row['doctor_name']} {row['token']}".lower()
            if ql not in hay:
                continue
        out.append(row)
    return {"total": len(out), "appointments": out}


@router.post("/appointments/{appointment_id}/action")
def receptionist_appointment_action(
    appointment_id: int,
    payload: ReceptionistAppointmentAction,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    apt = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.hospital_id == current_rec.hospital_id,
    ).first()
    if not apt:
        raise HTTPException(status_code=404, detail="Appointment not found in your hospital.")

    act = payload.action.upper()
    reason = (payload.reason or f"{act} performed by reception").strip()

    if act in ("VERIFY", "CONFIRM", "SEND_CONFIRMATION"):
        if apt.status == AppointmentStatus.PENDING.value:
            apt.status = AppointmentStatus.CONFIRMED.value
        db.add(AppointmentHistory(
            appointment_id=apt.id,
            status=apt.status,
            note=f"Receptionist ({current_rec.receptionist_id}): {act} - {reason}",
            changed_by_user_id=current_rec.user_id,
            changed_by_role="receptionist",
        ))
        if apt.patient and apt.patient.user_id:
            tok = apt.queue_entry.token if apt.queue_entry else apt.appointment_code
            db.add(Notification(
                user_id=apt.patient.user_id,
                title=f"Appointment Confirmation ({apt.appointment_code})",
                message=f"Confirmed by {current_rec.hospital.name if apt.hospital is None else apt.hospital.name} front desk. Token: {tok}.",
                category="APPOINTMENT_CONFIRMED",
                priority="HIGH",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        _log_rec_action(db, current_rec, f"APPOINTMENT_{act}", "Appointment", apt.id, f"{act} on {apt.appointment_code}")
        db.commit()
        return {"success": True, "appointment": _serialize_receptionist_appointment(apt, db)}

    if act == "MARK_ARRIVED":
        updated = UnifiedAppointmentEngine.check_in_patient(
            db=db, appointment_id=apt.id, actor_user_id=current_rec.user_id, actor_role="receptionist"
        )
        _log_rec_action(db, current_rec, "CHECK_IN_PATIENT", "Appointment", apt.id, f"Checked in {apt.appointment_code}")
        db.commit()
        return {"success": True, "appointment": _serialize_receptionist_appointment(updated, db)}

    if act in ("REJECT", "CANCEL", "MARK_NO_SHOW"):
        next_st = (
            AppointmentStatus.REJECTED.value
            if act == "REJECT"
            else (AppointmentStatus.NO_SHOW.value if act == "MARK_NO_SHOW" else AppointmentStatus.CANCELLED.value)
        )
        updated = UnifiedAppointmentEngine.cancel_or_reject_appointment(
            db=db,
            appointment_id=apt.id,
            next_status=next_st,
            reason=reason,
            actor_user_id=current_rec.user_id,
            actor_role="receptionist",
        )
        _log_rec_action(db, current_rec, f"APPOINTMENT_{next_st}", "Appointment", apt.id, f"{next_st} {apt.appointment_code}: {reason}")
        db.commit()
        return {"success": True, "appointment": _serialize_receptionist_appointment(updated, db)}

    raise HTTPException(status_code=400, detail="Unsupported action.")


@router.put("/appointments/{appointment_id}/reschedule")
def receptionist_reschedule(
    appointment_id: int,
    payload: ReceptionistRescheduleRequest,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    apt = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.hospital_id == current_rec.hospital_id,
    ).first()
    if not apt:
        raise HTTPException(status_code=404, detail="Appointment not found in your hospital.")
    updated = UnifiedAppointmentEngine.reschedule_appointment(
        db=db,
        appointment_id=apt.id,
        new_slot_id=payload.new_slot_id,
        reason=payload.reason,
        actor_user_id=current_rec.user_id,
        actor_role="receptionist",
    )
    _log_rec_action(db, current_rec, "RESCHEDULE_APPOINTMENT", "Appointment", apt.id, f"Rescheduled {apt.appointment_code} to slot #{payload.new_slot_id}")
    db.commit()
    return {"success": True, "appointment": _serialize_receptionist_appointment(updated, db)}


@router.post("/appointments/offline")
def book_offline_appointment(
    payload: OfflineBookRequest,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    apt = UnifiedAppointmentEngine.book_appointment(
        db=db,
        patient_id=payload.patient_id,
        hospital_id=current_rec.hospital_id,
        doctor_id=payload.doctor_id,
        slot_id=payload.slot_id,
        appointment_type=payload.appointment_type or "General Consultation",
        booking_source=BookingSource.OFFLINE.value,
        symptoms=payload.symptoms,
        requirement=payload.symptoms,
        created_by_user_id=current_rec.user_id,
        created_by_role="receptionist",
        auto_check_in=payload.auto_check_in,
    )
    _log_rec_action(db, current_rec, "BOOK_OFFLINE", "Appointment", apt.id, f"Booked offline {apt.appointment_code}")
    db.commit()
    return {"success": True, "appointment": _serialize_receptionist_appointment(apt, db)}


@router.post("/appointments/walk-in")
def book_walkin_appointment(
    payload: WalkInBookRequest,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    apt = UnifiedAppointmentEngine.book_appointment(
        db=db,
        patient_id=payload.patient_id,
        hospital_id=current_rec.hospital_id,
        doctor_id=payload.doctor_id,
        slot_id=payload.slot_id,
        appointment_type=payload.appointment_type or "General Consultation",
        booking_source=BookingSource.WALK_IN.value,
        symptoms=payload.symptoms,
        requirement=payload.symptoms,
        created_by_user_id=current_rec.user_id,
        created_by_role="receptionist",
        auto_check_in=True,
    )
    _log_rec_action(db, current_rec, "BOOK_WALK_IN", "Appointment", apt.id, f"Walk-in booked {apt.appointment_code}")
    db.commit()
    return {"success": True, "appointment": _serialize_receptionist_appointment(apt, db)}


@router.get("/urgent-requests")
def list_urgent_requests(
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(UrgentAppointmentRequest)
        .options(
            joinedload(UrgentAppointmentRequest.patient).joinedload(Patient.user),
            joinedload(UrgentAppointmentRequest.doctor),
            joinedload(UrgentAppointmentRequest.reviewed_by_doctor),
            joinedload(UrgentAppointmentRequest.assigned_appointment),
        )
        .filter(UrgentAppointmentRequest.hospital_id == current_rec.hospital_id)
        .order_by(UrgentAppointmentRequest.created_at.desc())
        .all()
    )
    return {
        "total": len(rows),
        "requests": [
            {
                "id": r.id,
                "request_code": r.request_code,
                "patient_id": r.patient_id,
                "patient_name": r.patient.full_name if r.patient else "Patient",
                "patient_mobile": r.patient.user.mobile_number if r.patient and r.patient.user else None,
                "doctor_id": r.doctor_id,
                "doctor_name": r.doctor.full_name if r.doctor else "Specialist",
                "department": r.department,
                "reason": r.reason,
                "approval_status": r.approval_status,
                "review_note": r.review_note,
                "reviewed_by_doctor": r.reviewed_by_doctor.full_name if r.reviewed_by_doctor else None,
                "assigned_appointment_code": r.assigned_appointment.appointment_code if r.assigned_appointment else None,
                "created_at": r.created_at.strftime("%d %b %Y, %I:%M %p") if r.created_at else "",
            }
            for r in rows
        ],
    }


@router.post("/urgent-requests")
def submit_urgent_appointment_request(
    payload: UrgentRequestCreate,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    doc = db.query(Doctor).filter(
        Doctor.id == payload.doctor_id,
        Doctor.hospital_id == current_rec.hospital_id,
        Doctor.active.is_(True),
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Selected doctor not found at your hospital.")
    pat = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not pat:
        raise HTTPException(status_code=404, detail="Patient not found.")

    red_flag = _contains_life_threatening_keywords(payload.reason)
    req_code = f"URQ-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    req_row = UrgentAppointmentRequest(
        request_code=req_code,
        patient_id=pat.id,
        hospital_id=current_rec.hospital_id,
        doctor_id=doc.id,
        department=payload.department or doc.specialization or "General Medicine",
        reason=payload.reason.strip(),
        approval_status="PENDING_APPROVAL",
        requested_slot_id=payload.requested_slot_id,
        requested_by_receptionist_id=current_rec.id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(req_row)
    db.flush()

    if doc.user_id:
        db.add(Notification(
            user_id=doc.user_id,
            title=f"Urgent Appointment Approval Needed ({req_code})",
            message=(
                f"Reception ({current_rec.receptionist_id}) requested clinician review for urgent slot: "
                f"{pat.full_name or 'Patient'} — Stated reason: {payload.reason[:140]}"
            ),
            category="URGENT_APPOINTMENT_REQUEST",
            priority="CRITICAL" if red_flag else "HIGH",
            related_entity_type="UrgentAppointmentRequest",
            related_entity_id=req_row.id,
        ))
    _log_rec_action(db, current_rec, "REQUEST_URGENT", "UrgentAppointmentRequest", req_row.id, f"Submitted {req_code} for clinical review")
    db.commit()

    return {
        "success": True,
        "request_code": req_code,
        "approval_status": req_row.approval_status,
        "life_threatening_warning": red_flag,
        "message": (
            "WARNING: Stated reason mentions critical emergency symptoms. Direct the patient to Emergency Services / 112 immediately! "
            if red_flag
            else f"Urgent request {req_code} forwarded to Dr. {doc.full_name} for authorized clinical approval."
        ),
    }


# ==============================================================================
# DOCTOR AVAILABILITY & SLOT CAPACITY
# ==============================================================================


@router.get("/doctors/availability")
def get_hospital_doctor_availability(
    target_date: Optional[date] = None,
    department: Optional[str] = None,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    lookup_date = target_date or datetime.now(timezone.utc).date()
    SlotOptimizer.release_expired_holds(db)

    query = db.query(Doctor).filter(Doctor.hospital_id == current_rec.hospital_id, Doctor.active.is_(True))
    if department and department != "ALL":
        query = query.filter(Doctor.specialization.ilike(f"%{department.strip()}%"))
    doctors = query.order_by(Doctor.full_name.asc()).all()

    out = []
    for doc in doctors:
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doc.id,
            DoctorAvailability.available_date == lookup_date,
        ).first()
        leaves = db.query(DoctorLeave).filter(
            DoctorLeave.doctor_id == doc.id,
            DoctorLeave.start_date <= lookup_date,
            DoctorLeave.end_date >= lookup_date,
            DoctorLeave.status == "APPROVED",
        ).first()
        breaks = db.query(DoctorBreak).filter(DoctorBreak.doctor_id == doc.id).all()
        unique_breaks = list({(b.start_time, b.end_time, b.label): {"start_time": b.start_time, "end_time": b.end_time, "label": b.label} for b in breaks}.values())

        slots = db.query(AppointmentSlot).filter(
            AppointmentSlot.doctor_id == doc.id,
            AppointmentSlot.slot_date == lookup_date,
        ).order_by(AppointmentSlot.starts_at.asc()).all()
        if not slots and not leaves and doc.approved_for_booking:
            slots = SlotOptimizer.generate_slots_for_doctor_day(db, doc.id, current_rec.hospital_id, lookup_date)

        max_cap = (avail.max_workload if avail else None) or (avail.max_patients if avail else None) or 25
        booked_count = sum(1 for s in slots if s.status == SlotStatus.BOOKED.value)
        available_count = sum(1 for s in slots if s.status == SlotStatus.AVAILABLE.value)
        blocked_count = sum(1 for s in slots if s.status == SlotStatus.BLOCKED.value)

        out.append({
            "doctor_id": doc.id,
            "doctor_code": doc.doctor_id,
            "full_name": doc.full_name,
            "department": doc.department or doc.specialization,
            "specialization": doc.specialization,
            "consultation_fee": doc.consultation_fee or 500.0,
            "status": "ON_LEAVE" if leaves else (avail.status if avail else DoctorStatus.AVAILABLE.value),
            "leave_reason": leaves.reason if leaves else None,
            "working_hours": f"{avail.start_time if avail else '09:00'} - {avail.end_time if avail else '17:00'}",
            "breaks": unique_breaks,
            "remaining_capacity": max(0, max_cap - booked_count),
            "available_slots_count": available_count,
            "booked_slots_count": booked_count,
            "blocked_slots_count": blocked_count,
            "slots": [
                {
                    "id": s.id,
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                    "duration_minutes": s.duration_minutes,
                    "status": s.status,
                    "capacity": s.capacity,
                    "booked_count": s.booked_count,
                }
                for s in slots
            ],
        })
    return {"date": lookup_date.isoformat(), "hospital_id": current_rec.hospital_id, "doctors": out}


# ==============================================================================
# LIVE PATIENT QUEUE & CHECK-IN
# ==============================================================================


class QueueUpdatePayload(BaseModel):
    action: str = Field(..., pattern="^(CHECK_IN|CALL_PATIENT|MARK_NO_SHOW|COORDINATE_DELAY|NOTIFY_READY)$")
    note: Optional[str] = None


@router.get("/queue")
def get_receptionist_live_queue(
    doctor_id: Optional[int] = None,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    today = datetime.now(timezone.utc).date()
    day_start = datetime.combine(today, time.min)
    day_end = datetime.combine(today, time.max)

    query = (
        db.query(Appointment)
        .options(
            joinedload(Appointment.patient).joinedload(Patient.user),
            joinedload(Appointment.doctor),
            joinedload(Appointment.queue_entry),
        )
        .filter(
            Appointment.hospital_id == current_rec.hospital_id,
            Appointment.scheduled_at >= day_start,
            Appointment.scheduled_at <= day_end,
        )
    )
    if doctor_id:
        query = query.filter(Appointment.doctor_id == doctor_id)
    apts = query.order_by(Appointment.scheduled_at.asc()).all()

    return {
        "date": today.isoformat(),
        "total": len(apts),
        "queue": [_serialize_receptionist_appointment(a, db) for a in apts],
    }


@router.post("/queue/{appointment_id}/status")
def update_receptionist_queue_status(
    appointment_id: int,
    payload: QueueUpdatePayload,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    apt = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.hospital_id == current_rec.hospital_id,
    ).first()
    if not apt:
        raise HTTPException(status_code=404, detail="Queued appointment not found in your hospital.")

    act = payload.action.upper()
    if act == "CHECK_IN":
        updated = UnifiedAppointmentEngine.check_in_patient(
            db=db, appointment_id=apt.id, actor_user_id=current_rec.user_id, actor_role="receptionist"
        )
        if updated.queue_entry:
            updated.queue_entry.physical_arrival_verified = True
            updated.queue_entry.physical_verified_by_user_id = current_rec.user_id
            updated.queue_entry.physical_verified_at = datetime.now(timezone.utc)
        _log_rec_action(db, current_rec, "QUEUE_CHECK_IN", "Appointment", apt.id, f"Physical arrival verified & checked in {apt.appointment_code}")
        db.commit()
        return {"success": True, "appointment": _serialize_receptionist_appointment(updated, db)}

    if act == "MARK_NO_SHOW":
        updated = UnifiedAppointmentEngine.cancel_or_reject_appointment(
            db=db,
            appointment_id=apt.id,
            next_status=AppointmentStatus.NO_SHOW.value,
            reason=payload.note or "Missed appointment marked at reception",
            actor_user_id=current_rec.user_id,
            actor_role="receptionist",
        )
        _log_rec_action(db, current_rec, "QUEUE_NO_SHOW", "Appointment", apt.id, f"No-show {apt.appointment_code}")
        db.commit()
        return {"success": True, "appointment": _serialize_receptionist_appointment(updated, db)}

    if act in ("CALL_PATIENT", "NOTIFY_READY", "COORDINATE_DELAY"):
        if apt.queue_entry and act == "CALL_PATIENT":
            apt.queue_entry.queue_status = "CALLED"
        if apt.patient and apt.patient.user_id:
            tok = apt.queue_entry.token if apt.queue_entry else apt.appointment_code
            title = (
                f"Turn Approaching · Token {tok}"
                if act in ("CALL_PATIENT", "NOTIFY_READY")
                else f"Schedule Delay Notice ({apt.appointment_code})"
            )
            msg = payload.note or (
                f"Dr. {apt.doctor.full_name if apt.doctor else 'Doctor'} is ready for Token {tok}. Please proceed to the consultation room."
                if act in ("CALL_PATIENT", "NOTIFY_READY")
                else "Your doctor's session has a temporary clinical delay. Please check updated wait prediction on your dashboard."
            )
            db.add(Notification(
                user_id=apt.patient.user_id,
                title=title,
                message=msg,
                category="QUEUE_CALL" if act != "COORDINATE_DELAY" else "DOCTOR_DELAY",
                priority="HIGH",
                related_entity_type="Appointment",
                related_entity_id=apt.id,
            ))
        _log_rec_action(db, current_rec, f"QUEUE_{act}", "Appointment", apt.id, f"{act} for {apt.appointment_code}")
        db.commit()
        return {"success": True, "appointment": _serialize_receptionist_appointment(apt, db)}

    raise HTTPException(status_code=400, detail="Unsupported queue action.")


# ==============================================================================
# EMERGENCY COORDINATION (STRICTLY NON-CLINICAL)
# ==============================================================================


class ReceptionistEmergencyNotifyPayload(BaseModel):
    note: str = "Front desk notified emergency team of patient arrival coordination."


class ReceptionistEmergencyNotePayload(BaseModel):
    reception_notes: str = Field(..., min_length=2, max_length=1000)


@router.get("/emergencies")
def get_receptionist_emergencies(
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    cases = (
        db.query(EmergencyCase)
        .options(joinedload(EmergencyCase.hospital), joinedload(EmergencyCase.assigned_doctor))
        .filter(EmergencyCase.hospital_id == current_rec.hospital_id)
        .order_by(EmergencyCase.created_at.desc())
        .limit(60)
        .all()
    )
    return {
        "total": len(cases),
        "safety_notice": "Receptionists coordinate arrival and alert staff, but cannot independently triage, diagnose, or mark an emergency clinically accepted.",
        "emergencies": [EmergencyService.serialize_emergency(db, ec, include_clinical=False) for ec in cases],
    }


@router.post("/emergencies/{emergency_id}/notify-staff")
def notify_emergency_response_staff(
    emergency_id: int,
    payload: ReceptionistEmergencyNotifyPayload,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    ec = db.query(EmergencyCase).filter(
        EmergencyCase.id == emergency_id,
        EmergencyCase.hospital_id == current_rec.hospital_id,
    ).first()
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency request not found at your hospital.")

    docs = db.query(Doctor).filter(Doctor.hospital_id == current_rec.hospital_id, Doctor.active.is_(True)).all()
    notified = 0
    for d in docs[:6]:
        if d.user_id:
            db.add(Notification(
                user_id=d.user_id,
                title=f"Reception ER Dispatch Alert ({ec.case_id})",
                message=f"{current_rec.full_name} ({current_rec.counter_number}): {payload.note}",
                category="EMERGENCY_ALERT",
                priority="CRITICAL",
                related_entity_type="EmergencyCase",
                related_entity_id=ec.id,
            ))
            db.add(EmergencyNotificationLog(
                emergency_case_id=ec.id,
                recipient_user_id=d.user_id,
                recipient_role="doctor",
                status="SENT",
                detail=f"Front desk alert by {current_rec.receptionist_id}",
            ))
            notified += 1
    _log_rec_action(db, current_rec, "EMERGENCY_NOTIFY_STAFF", "EmergencyCase", ec.id, f"Alerted {notified} doctors for {ec.case_id}")
    db.commit()
    return {"success": True, "notified": notified}


@router.put("/emergencies/{emergency_id}/coordinate")
def update_emergency_coordination_notes(
    emergency_id: int,
    payload: ReceptionistEmergencyNotePayload,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    ec = db.query(EmergencyCase).filter(
        EmergencyCase.id == emergency_id,
        EmergencyCase.hospital_id == current_rec.hospital_id,
    ).first()
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency request not found at your hospital.")

    ec.reception_notes = payload.reception_notes.strip()
    ec.updated_at = datetime.now(timezone.utc)
    _log_rec_action(db, current_rec, "EMERGENCY_COORDINATE", "EmergencyCase", ec.id, f"Updated coordination notes on {ec.case_id}")
    db.commit()
    return {"success": True, "emergency": EmergencyService.serialize_emergency(db, ec, include_clinical=False)}


# ==============================================================================
# NOTIFICATIONS, VERIFIED FEE SLIPS, REPORTS, PROFILE & SETTINGS
# ==============================================================================


class ReceptionistSendNoticePayload(BaseModel):
    patient_id: Optional[int] = None
    appointment_id: Optional[int] = None
    title: str = Field(..., min_length=2, max_length=150)
    message: str = Field(..., min_length=2, max_length=1000)
    category: str = "RECEPTION_NOTICE"


@router.get("/notifications")
def get_receptionist_notifications(
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_rec.user_id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return {
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "priority": getattr(n, "priority", "NORMAL"),
                "is_read": bool(n.is_read),
                "created_at": n.created_at.strftime("%d %b %Y, %I:%M %p") if n.created_at else "",
            }
            for n in rows
        ]
    }


@router.post("/notifications/send")
def send_receptionist_patient_notice(
    payload: ReceptionistSendNoticePayload,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    target_patient_id = payload.patient_id
    if payload.appointment_id:
        apt = db.query(Appointment).filter(
            Appointment.id == payload.appointment_id,
            Appointment.hospital_id == current_rec.hospital_id,
        ).first()
        if apt:
            target_patient_id = apt.patient_id
    if not target_patient_id:
        raise HTTPException(status_code=400, detail="Provide Patient ID or Appointment ID.")
    pat = db.query(Patient).filter(Patient.id == target_patient_id).first()
    if not pat or not pat.user_id:
        raise HTTPException(status_code=404, detail="Patient account not found.")
    db.add(Notification(
        user_id=pat.user_id,
        title=payload.title.strip(),
        message=payload.message.strip(),
        category=payload.category,
        priority="HIGH",
        related_entity_type="Appointment",
        related_entity_id=payload.appointment_id,
    ))
    _log_rec_action(db, current_rec, "SEND_NOTIFICATION", "Patient", pat.id, f"Sent '{payload.title}' to PAT-{pat.id:04d}")
    db.commit()
    return {"success": True, "message": "Patient notification dispatched."}


@router.get("/billing")
def get_receptionist_fee_schedules(
    q: Optional[str] = None,
    payment_mode: Optional[str] = Query("ALL"),
    verification_status: Optional[str] = Query("ALL"),
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    """Displays Online and Offline (In-Hospital) patient payments, verification status, receipts & refund records."""
    from app.models.patient_portal import PaymentTransaction, PaymentReceipt, RefundRecord
    from app.services.payment_service import PaymentService

    apts = (
        db.query(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.doctor), joinedload(Appointment.queue_entry))
        .filter(Appointment.hospital_id == current_rec.hospital_id)
        .order_by(Appointment.scheduled_at.desc())
        .limit(120)
        .all()
    )
    tx_rows = (
        db.query(PaymentTransaction)
        .options(joinedload(PaymentTransaction.patient), joinedload(PaymentTransaction.doctor), joinedload(PaymentTransaction.appointment))
        .filter(PaymentTransaction.hospital_id == current_rec.hospital_id)
        .order_by(PaymentTransaction.id.desc())
        .limit(120)
        .all()
    )
    tx_by_apt = {t.appointment_id: t for t in tx_rows if t.appointment_id}
    receipts_by_tx = {
        r.transaction_id: r
        for r in db.query(PaymentReceipt).filter(PaymentReceipt.transaction_id.in_([t.id for t in tx_rows] or [-1])).all()
    }
    staff_ids = {t.verified_by_user_id for t in tx_rows if t.verified_by_user_id}
    staff_users = {
        u.id: u.username
        for u in db.query(User).filter(User.id.in_(list(staff_ids) or [-1])).all()
    }

    items = []
    online_count = 0
    offline_count = 0
    pending_offline = 0
    pending_online_verify = 0
    collected_inr = 0.0

    for a in apts:
        fee = a.doctor.consultation_fee if a.doctor and a.doctor.consultation_fee is not None else None
        tx = tx_by_apt.get(a.id)
        eff_mode = tx.payment_mode if tx else (getattr(a, "payment_mode", "PAY_AT_HOSPITAL") or "PAY_AT_HOSPITAL")
        eff_status = tx.status if tx else (getattr(a, "payment_status", "PENDING") or "PENDING")
        eff_method = tx.payment_method if tx else ("CASH_AT_HOSPITAL" if eff_mode == "PAY_AT_HOSPITAL" else "ONLINE")
        eff_amt = float(tx.total_amount) if tx else (float(fee) if fee is not None else 0.0)
        meta = json.loads(tx.metadata_json or "{}") if tx else {}
        desk_verified = bool(
            tx and tx.verified_by_user_id and (tx.payment_mode == "PAY_AT_HOSPITAL" or meta.get("reception_verified"))
        ) if tx else False
        # Note: if staff verified online or offline via receptionist endpoint
        if tx and tx.verified_by_user_id and tx.verified_by_user_id != (a.patient.user_id if a.patient else -1):
            desk_verified = True

        if eff_mode == "ONLINE":
            online_count += 1
            if not desk_verified:
                pending_online_verify += 1
        else:
            offline_count += 1
            if eff_status != "SUCCESSFUL":
                pending_offline += 1
        if eff_status == "SUCCESSFUL":
            collected_inr += eff_amt

        row = {
            "appointment_id": a.id,
            "appointment_code": a.appointment_code,
            "token": a.queue_entry.token if a.queue_entry else None,
            "patient_name": a.patient.full_name if a.patient else "Patient",
            "doctor_name": a.doctor.full_name if a.doctor else "Specialist",
            "department": a.department,
            "booking_source": getattr(a, "booking_source", "ONLINE") or "ONLINE",
            "status": a.status,
            "scheduled_label": a.scheduled_at.strftime("%d %b %Y, %I:%M %p") if a.scheduled_at else "",
            "consultation_fee": eff_amt,
            "transaction_id": tx.id if tx else None,
            "order_code": tx.order_code if tx else None,
            "gateway": tx.gateway if tx else ("HOSPITAL_DESK" if eff_mode == "PAY_AT_HOSPITAL" else "ONLINE"),
            "gateway_payment_id": tx.gateway_payment_id if tx else None,
            "payment_mode": eff_mode,
            "payment_method": eff_method,
            "payment_status": eff_status,
            "reception_verified": desk_verified,
            "verified_at": tx.verified_at.strftime("%d %b, %I:%M %p") if (tx and tx.verified_at) else None,
            "verified_by": staff_users.get(tx.verified_by_user_id) if (tx and tx.verified_by_user_id) else None,
            "receipt_number": receipts_by_tx[tx.id].receipt_number if (tx and tx.id in receipts_by_tx) else None,
            "fee_status": eff_status if tx else ("Verified Schedule Fee" if fee is not None else "Not Published"),
            "payment_gateway_status": (
                f"{eff_mode} · {eff_method} ({eff_status})"
                if tx
                else "Handled at Hospital Billing Counter"
            ),
        }

        if payment_mode and payment_mode.upper() != "ALL":
            if payment_mode.upper() == "ONLINE" and eff_mode != "ONLINE":
                continue
            if payment_mode.upper() == "OFFLINE" and eff_mode != "PAY_AT_HOSPITAL":
                continue
        if verification_status and verification_status.upper() != "ALL":
            vs = verification_status.upper()
            if vs == "PENDING" and (eff_status == "SUCCESSFUL" and desk_verified):
                continue
            if vs == "VERIFIED" and not (eff_status == "SUCCESSFUL" and desk_verified):
                continue
        if q and q.strip():
            ql = q.strip().lower()
            hay = f"{row['appointment_code']} {row['order_code'] or ''} {row['token'] or ''} {row['patient_name']} {row['doctor_name']} {row['payment_method']}".lower()
            if ql not in hay:
                continue
        items.append(row)

    refunds = (
        db.query(RefundRecord)
        .join(PaymentTransaction, RefundRecord.transaction_id == PaymentTransaction.id)
        .filter(PaymentTransaction.hospital_id == current_rec.hospital_id)
        .order_by(RefundRecord.id.desc())
        .limit(40)
        .all()
    )
    return {
        "payment_gateway_integrated": PaymentService.is_razorpay_configured(),
        "summary": {
            "total_records": online_count + offline_count,
            "online_count": online_count,
            "offline_count": offline_count,
            "pending_offline": pending_offline,
            "pending_online_verify": pending_online_verify,
            "collected_amount_inr": round(collected_inr, 2),
        },
        "items": items,
        "transactions": [PaymentService.serialize_transaction(t, receipt=receipts_by_tx.get(t.id)) for t in tx_rows],
        "refunds": [
            {"refund_code": rf.refund_code, "transaction_id": rf.transaction_id, "requested_amount": rf.requested_amount, "status": rf.status, "reason": rf.reason}
            for rf in refunds
        ],
    }


class CollectOfflinePaymentPayload(BaseModel):
    payment_method: str = "CASH_AT_HOSPITAL"


class VerifyOnlinePaymentDeskPayload(BaseModel):
    note: Optional[str] = "Verified at hospital front desk"


@router.post("/billing/{transaction_id}/collect")
def receptionist_verify_offline_payment(
    transaction_id: int,
    payload: CollectOfflinePaymentPayload,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    """Authorized receptionist records and verifies offline Pay-at-Hospital fee collection."""
    from app.models.patient_portal import PaymentTransaction
    from app.services.payment_service import PaymentService

    tx = db.query(PaymentTransaction).filter(
        PaymentTransaction.id == transaction_id,
        PaymentTransaction.hospital_id == current_rec.hospital_id,
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Hospital transaction not found.")
    try:
        res = PaymentService.verify_offline_payment_by_staff(
            db, transaction_id=tx.id, staff_user_id=current_rec.user_id, payment_method=payload.payment_method
        )
        _log_rec_action(db, current_rec, "OFFLINE_PAYMENT_VERIFIED", "PaymentTransaction", tx.id, f"Collected {tx.order_code} via {payload.payment_method}")
        db.commit()
        return {"success": True, "transaction": res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/billing/{transaction_id}/verify-online")
def receptionist_verify_online_payment(
    transaction_id: int,
    payload: VerifyOnlinePaymentDeskPayload,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    """Authorized receptionist verifies an online patient's digital payment and receipt at check-in desk."""
    from app.models.patient_portal import PaymentTransaction
    from app.services.payment_service import PaymentService

    tx = db.query(PaymentTransaction).filter(
        PaymentTransaction.id == transaction_id,
        PaymentTransaction.hospital_id == current_rec.hospital_id,
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Hospital transaction not found.")
    try:
        res = PaymentService.verify_online_payment_by_staff(
            db, transaction_id=tx.id, staff_user_id=current_rec.user_id, note=payload.note
        )
        _log_rec_action(db, current_rec, "ONLINE_PAYMENT_VERIFIED", "PaymentTransaction", tx.id, f"Verified online {tx.order_code}")
        db.commit()
        return {"success": True, "transaction": res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/reports")
def get_receptionist_reports(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    department: Optional[str] = None,
    doctor_id: Optional[int] = None,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    apts = (
        db.query(Appointment)
        .options(joinedload(Appointment.doctor))
        .filter(Appointment.hospital_id == current_rec.hospital_id)
        .all()
    )
    filtered = []
    for a in apts:
        if start_date and a.scheduled_at and a.scheduled_at.date() < start_date:
            continue
        if end_date and a.scheduled_at and a.scheduled_at.date() > end_date:
            continue
        if department and department != "ALL" and department.lower() not in (a.department or "").lower():
            continue
        if doctor_id and a.doctor_id != doctor_id:
            continue
        filtered.append(a)

    by_source = {"ONLINE": 0, "OFFLINE": 0, "WALK_IN": 0, "URGENT": 0}
    by_doctor: Dict[str, Dict[str, int]] = {}
    wait_vals = []
    for a in filtered:
        src = (getattr(a, "booking_source", None) or "ONLINE").upper()
        by_source[src] = by_source.get(src, 0) + 1
        dname = a.doctor.full_name if a.doctor else "Specialist"
        bucket = by_doctor.setdefault(dname, {"total": 0, "completed": 0, "cancelled": 0, "no_show": 0})
        bucket["total"] += 1
        if a.status == AppointmentStatus.COMPLETED.value:
            bucket["completed"] += 1
        elif a.status == AppointmentStatus.CANCELLED.value:
            bucket["cancelled"] += 1
        elif a.status == AppointmentStatus.NO_SHOW.value:
            bucket["no_show"] += 1
        if a.actual_wait_minutes is not None:
            wait_vals.append(float(a.actual_wait_minutes))

    staff_logs = (
        db.query(ReceptionistSessionLog)
        .filter(ReceptionistSessionLog.hospital_id == current_rec.hospital_id)
        .order_by(ReceptionistSessionLog.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "hospital_name": current_rec.hospital.name if current_rec.hospital else "Hospital",
        "total_appointments": len(filtered),
        "by_source": by_source,
        "completed_count": sum(1 for a in filtered if a.status == AppointmentStatus.COMPLETED.value),
        "cancelled_count": sum(1 for a in filtered if a.status == AppointmentStatus.CANCELLED.value),
        "no_show_count": sum(1 for a in filtered if a.status == AppointmentStatus.NO_SHOW.value),
        "avg_wait_minutes": round(sum(wait_vals) / len(wait_vals), 1) if wait_vals else None,
        "doctor_wise": [{"doctor_name": k, **v} for k, v in by_doctor.items()],
        "receptionist_actions_count": len(staff_logs),
        "recent_staff_activity": [
            {
                "action": l.action,
                "detail": l.detail,
                "created_at": l.created_at.strftime("%d %b %Y, %I:%M %p") if l.created_at else "",
            }
            for l in staff_logs[:20]
        ],
    }


@router.get("/reports/export")
def export_receptionist_reports_csv(
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    data = get_receptionist_reports(current_rec=current_rec, db=db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Doctor", "Total Appointments", "Completed", "Cancelled", "No-Show"])
    for row in data["doctor_wise"]:
        writer.writerow([row["doctor_name"], row["total"], row["completed"], row["cancelled"], row["no_show"]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=mednexora_receptionist_report.csv"},
    )


@router.get("/profile")
def get_receptionist_profile(
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(ReceptionistSessionLog)
        .filter(ReceptionistSessionLog.receptionist_id == current_rec.id)
        .order_by(ReceptionistSessionLog.created_at.desc())
        .limit(20)
        .all()
    )
    try:
        perms = json.loads(current_rec.permissions or "[]")
    except Exception:
        perms = []
    try:
        notif_prefs = json.loads(current_rec.notification_prefs_json or "{}")
    except Exception:
        notif_prefs = {"in_app": True, "emergency_alerts": True, "online_booking_alerts": True}

    return {
        "id": current_rec.id,
        "receptionist_id": current_rec.receptionist_id,
        "username": current_rec.user.username if current_rec.user else current_rec.receptionist_id,
        "full_name": current_rec.full_name,
        "hospital_id": current_rec.hospital_id,
        "hospital_name": current_rec.hospital.name if current_rec.hospital else "Hospital",
        "department": current_rec.department,
        "shift": current_rec.shift,
        "counter_number": current_rec.counter_number,
        "email": current_rec.email,
        "mobile_number": current_rec.user.mobile_number if current_rec.user else None,
        "permissions": perms,
        "notification_prefs": notif_prefs,
        "last_login_at": current_rec.last_login_at.isoformat() if current_rec.last_login_at else None,
        "activity_history": [
            {
                "action": l.action,
                "detail": l.detail,
                "created_at": l.created_at.strftime("%d %b %Y, %I:%M %p") if l.created_at else "",
            }
            for l in logs
        ],
    }


@router.put("/profile")
def update_receptionist_profile(
    payload: Dict[str, Any],
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    if "full_name" in payload and payload["full_name"]:
        current_rec.full_name = str(payload["full_name"]).strip()
    if "shift" in payload and payload["shift"]:
        current_rec.shift = str(payload["shift"]).strip()
    if "counter_number" in payload and payload["counter_number"]:
        current_rec.counter_number = str(payload["counter_number"]).strip()
    if "notification_prefs" in payload and isinstance(payload["notification_prefs"], dict):
        current_rec.notification_prefs_json = json.dumps(payload["notification_prefs"])
    _log_rec_action(db, current_rec, "UPDATE_PROFILE", "Receptionist", current_rec.id, "Updated receptionist settings/profile")
    db.commit()
    return {"success": True}


class ChangePasswordPayload(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


@router.post("/change-password")
def change_receptionist_password(
    payload: ChangePasswordPayload,
    current_rec: Receptionist = Depends(get_current_receptionist),
    db: Session = Depends(get_db),
):
    user = current_rec.user
    if not user or not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    user.password_hash = hash_password(payload.new_password)
    _log_rec_action(db, current_rec, "CHANGE_PASSWORD", "User", user.id, "Receptionist password changed")
    db.commit()
    return {"success": True, "message": "Password updated successfully."}
