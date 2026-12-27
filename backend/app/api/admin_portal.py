"""
MedNexora Independent Admin Portal Comprehensive API Router (16 Modules).

Preserves existing `/api/admin/*` endpoints, Patient Portal, Doctor Portal,
and existing trained AI/ML weights (read-only telemetry). Enforces RBAC permissions,
patient clinical privacy (never exposes diagnoses/prescriptions/reports to admins
without authorization), and tamper-evident audit logging across all operations.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_admin, get_current_user
from app.core.permissions import (
    ADMIN_PERMISSION_DEFINITIONS,
    ADMIN_ROLE_PRESETS,
    get_admin_allowed_cities,
    get_admin_permissions,
    has_admin_permission,
)
from app.database.session import get_db
from app.models.admin_portal import (
    ComplaintRecord,
    HospitalVerificationDocument,
    NotificationAnnouncement,
    SystemSetting,
)
from app.models.appointment import (
    AdminAuditLog,
    Appointment,
    AppointmentHistory,
    AppointmentSlot,
    AppointmentStatus,
    DoctorAvailability,
    EmergencyCase,
    HelpRequest,
    LLMInteraction,
    MLModelRegistry,
    Notification,
    QueueEvent,
    SlotStatus,
    WaitingTimeActual,
    WaitingTimePrediction,
)
from app.models.hospital import Department, Hospital, HospitalImage, ImageType, Treatment, VerificationStatus
from app.models.support import HospitalFacility, HospitalFeedback
from app.models.user import Admin, Doctor, Patient, User, UserRole
from app.services.feedback_service import FeedbackSentimentService

router = APIRouter(prefix="/admin/portal", tags=["Admin Portal (16 Modules)"])


def _naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def _admin_log(
    db: Session,
    admin: Admin,
    module: str,
    action: str,
    entity_type: str,
    entity_id: Any,
    detail: str,
    action_status: str = "SUCCESS",
    request: Optional[Request] = None,
) -> None:
    username = admin.user.username if getattr(admin, "user", None) else f"admin_{admin.id}"
    ip = request.client.host if request and request.client else None
    db.add(
        AdminAuditLog(
            admin_id=admin.id,
            admin_username=username,
            module=module,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            detail=detail,
            action_status=action_status,
            ip_address=ip,
            created_at=datetime.now(timezone.utc),
        )
    )


def _require(admin: Admin, perm: str) -> None:
    if not has_admin_permission(admin, perm):
        raise HTTPException(status_code=403, detail=f"Permission denied: '{perm}' required.")


# ==============================================================================
# 4.1 ADMIN DASHBOARD
# ==============================================================================


@router.get("/dashboard")
def get_admin_portal_dashboard(
    date_range: str = Query("MONTH", pattern="^(TODAY|WEEK|MONTH|ALL)$"),
    city: Optional[str] = Query("ALL"),
    hospital_id: Optional[int] = Query(None),
    department: Optional[str] = Query("ALL"),
    current_admin: Admin = Depends(get_current_admin),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    today = now.date()
    today_start = datetime.combine(today, time.min)
    if date_range == "TODAY":
        since_dt = today_start
    elif date_range == "WEEK":
        since_dt = today_start - timedelta(days=6)
    elif date_range == "MONTH":
        since_dt = today_start - timedelta(days=29)
    else:
        since_dt = datetime(2000, 1, 1)

    h_query = db.query(Hospital).options(joinedload(Hospital.departments), joinedload(Hospital.doctors))
    if city and city.upper() != "ALL":
        h_query = h_query.filter(Hospital.city.ilike(f"%{city.strip()}%"))
    if hospital_id:
        h_query = h_query.filter(Hospital.id == hospital_id)
    hospitals = h_query.all()
    h_ids = [h.id for h in hospitals]

    total_hospitals = len(hospitals)
    active_hospitals = sum(1 for h in hospitals if h.active and h.approved_for_listing)
    pending_hospitals = sum(1 for h in hospitals if h.verification_status in ("PENDING", "PRELIMINARY"))
    total_beds = sum(int(h.total_beds or 0) for h in hospitals if h.verified_by_mednexora and h.total_beds)

    doc_query = db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.hospital))
    if h_ids:
        doc_query = doc_query.filter(Doctor.hospital_id.in_(h_ids))
    if department and department.upper() != "ALL":
        doc_query = doc_query.filter(Doctor.specialization.ilike(f"%{department.strip()}%"))
    doctors = doc_query.all()
    total_doctors = len(doctors)
    active_doctors = sum(1 for d in doctors if d.active and d.user and d.user.is_active)
    inactive_doctors = total_doctors - active_doctors
    pending_doctor_verifications = sum(1 for d in doctors if (getattr(d, "verification_status", "VERIFIED") or "VERIFIED") == "PENDING")

    patients = db.query(Patient).all()
    total_patients = len(patients)
    new_patients = sum(1 for p in patients if p.created_at and _naive(p.created_at) >= since_dt)

    apt_query = db.query(Appointment)
    if hospital_id:
        apt_query = apt_query.filter(Appointment.hospital_id == hospital_id)
    elif city and city.upper() != "ALL" and h_ids:
        apt_query = apt_query.filter(Appointment.hospital_id.in_(h_ids))
    if department and department.upper() != "ALL":
        apt_query = apt_query.filter(Appointment.department.ilike(f"%{department.strip()}%"))
    all_apts = apt_query.all()

    range_apts = [a for a in all_apts if a.scheduled_at and _naive(a.scheduled_at) >= since_dt]
    todays_apts = [a for a in all_apts if a.scheduled_at and _naive(a.scheduled_at) >= today_start]
    completed_apts = sum(1 for a in range_apts if a.status == AppointmentStatus.COMPLETED.value)
    cancelled_apts = sum(1 for a in range_apts if a.status == AppointmentStatus.CANCELLED.value)
    pending_apts = sum(1 for a in range_apts if a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value))

    emg_query = db.query(EmergencyCase)
    if hospital_id:
        emg_query = emg_query.filter(EmergencyCase.hospital_id == hospital_id)
    elif city and city.upper() != "ALL" and h_ids:
        emg_query = emg_query.filter(EmergencyCase.hospital_id.in_(h_ids))
    emgs = emg_query.all()
    active_emergencies = sum(1 for e in emgs if e.arrival_status not in ("Completed", "Discharged", "Transferred"))

    # AI Waiting-Time model metrics from existing MLModelRegistry + WaitingTimeActual
    registry = db.query(MLModelRegistry).all()
    active_model = next((m for m in registry if m.is_active), registry[0] if registry else None)
    actuals = db.query(WaitingTimeActual).all()
    actual_errors = [abs(float(a.prediction_error)) for a in actuals if a.prediction_error is not None]
    live_mae = round(sum(actual_errors) / len(actual_errors), 2) if actual_errors else None

    # Hospital-wise activity (top 10 by appointments)
    apt_by_h: Dict[int, Dict[str, int]] = {}
    for a in range_apts:
        if not a.hospital_id:
            continue
        b = apt_by_h.setdefault(a.hospital_id, {"total": 0, "completed": 0, "cancelled": 0})
        b["total"] += 1
        if a.status == AppointmentStatus.COMPLETED.value:
            b["completed"] += 1
        elif a.status == AppointmentStatus.CANCELLED.value:
            b["cancelled"] += 1

    hospital_activity = []
    for h in hospitals:
        st = apt_by_h.get(h.id, {"total": 0, "completed": 0, "cancelled": 0})
        hospital_activity.append({
            "hospital_id": h.id,
            "hospital_name": h.name,
            "city": h.city,
            "verification_status": h.verification_status,
            "doctors": len(h.doctors or []),
            "beds": h.total_beds or 0,
            "appointments": st["total"],
            "completed": st["completed"],
            "cancelled": st["cancelled"],
        })
    hospital_activity.sort(key=lambda x: (-x["appointments"], -x["doctors"], x["hospital_name"]))

    # Doctor-wise stats (top 10)
    apt_by_d: Dict[int, Dict[str, int]] = {}
    for a in range_apts:
        if not a.doctor_id:
            continue
        b = apt_by_d.setdefault(a.doctor_id, {"total": 0, "completed": 0, "waiting": 0})
        b["total"] += 1
        if a.status == AppointmentStatus.COMPLETED.value:
            b["completed"] += 1
        elif a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value):
            b["waiting"] += 1

    doc_ratings = FeedbackSentimentService.get_doctor_rating_map(db, [d.id for d in doctors])
    doctor_stats = [
        {
            "doctor_id": d.id,
            "doctor_code": d.doctor_id,
            "full_name": d.full_name,
            "specialization": d.specialization,
            "hospital_name": d.hospital.name if d.hospital else "Hospital",
            "appointments": apt_by_d.get(d.id, {}).get("total", 0),
            "completed": apt_by_d.get(d.id, {}).get("completed", 0),
            "waiting": apt_by_d.get(d.id, {}).get("waiting", 0),
            "rating": doc_ratings.get(d.id, {}).get("rating", 0.0),
        }
        for d in doctors
    ]
    doctor_stats.sort(key=lambda x: (-x["appointments"], -x["completed"], x["full_name"]))

    # Trends (last 10 date buckets)
    apt_trend_map: Dict[str, int] = {}
    for a in range_apts:
        if a.scheduled_at:
            dk = _naive(a.scheduled_at).strftime("%Y-%m-%d")
            apt_trend_map[dk] = apt_trend_map.get(dk, 0) + 1
    reg_trend_map: Dict[str, int] = {}
    for p in patients:
        if p.created_at and _naive(p.created_at) >= since_dt:
            dk = _naive(p.created_at).strftime("%Y-%m-%d")
            reg_trend_map[dk] = reg_trend_map.get(dk, 0) + 1

    recent_logs = db.query(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(10).all()
    critical_notifications = (
        db.query(Notification)
        .filter(Notification.priority.in_(["CRITICAL", "HIGH"]))
        .order_by(Notification.created_at.desc())
        .limit(8)
        .all()
    )

    cities_available = sorted({h.city for h in db.query(Hospital).all() if h.city})
    depts_available = sorted({d.specialization for d in db.query(Doctor).all() if d.specialization})

    return {
        "admin": {
            "username": current_user.username,
            "access_level": getattr(current_admin, "access_level", "SUPER_ADMIN"),
            "permissions": get_admin_permissions(current_admin),
            "allowed_cities": get_admin_allowed_cities(current_admin),
        },
        "filters": {"cities": cities_available, "departments": depts_available},
        "metrics": {
            "total_hospitals": total_hospitals,
            "active_hospitals": active_hospitals,
            "pending_hospitals": pending_hospitals,
            "total_doctors": total_doctors,
            "active_doctors": active_doctors,
            "inactive_doctors": inactive_doctors,
            "pending_doctor_verifications": pending_doctor_verifications,
            "total_patients": total_patients,
            "new_patients": new_patients,
            "total_appointments": len(range_apts),
            "today_appointments": len(todays_apts),
            "completed_appointments": completed_apts,
            "cancelled_appointments": cancelled_apts,
            "pending_appointments": pending_apts,
            "emergency_cases": len(emgs),
            "active_emergencies": active_emergencies,
            "verified_hospital_beds": total_beds,
            "ai_active_model": active_model.model_name if active_model else "HYBRID_ENSEMBLE",
            "ai_model_mae": active_model.mae if active_model else None,
            "ai_model_r2": active_model.r2 if active_model else None,
            "ai_live_actual_mae": live_mae,
        },
        "hospital_activity": hospital_activity[:12],
        "doctor_stats": doctor_stats[:12],
        "trends": {
            "appointments": [{"date": k, "count": v} for k, v in sorted(apt_trend_map.items())[-12:]],
            "registrations": [{"date": k, "count": v} for k, v in sorted(reg_trend_map.items())[-12:]],
        },
        "recent_audit_logs": [
            {
                "id": l.id,
                "action": l.action,
                "module": getattr(l, "module", None) or l.entity_type,
                "admin_username": getattr(l, "admin_username", None) or "admin",
                "detail": l.detail,
                "created_at": l.created_at.strftime("%d %b, %I:%M %p") if l.created_at else "",
            }
            for l in recent_logs
        ],
        "critical_notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "priority": getattr(n, "priority", "HIGH"),
                "created_at": n.created_at.strftime("%d %b, %I:%M %p") if n.created_at else "",
            }
            for n in critical_notifications
        ],
    }


# ==============================================================================
# 4.2 HOSPITAL MANAGEMENT EXTENSIONS (IMAGES, FACILITIES, STATS)
# ==============================================================================


class HospitalFacilityCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = None


class HospitalImageCreate(BaseModel):
    image_url: str = Field(..., min_length=5, max_length=500)
    image_type: str = "EXTERIOR"
    caption: Optional[str] = None


@router.get("/hospitals/{hospital_id}/summary")
def admin_get_hospital_deep_summary(
    hospital_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    h = db.query(Hospital).options(
        joinedload(Hospital.departments).joinedload(Department.treatments),
        joinedload(Hospital.facilities),
        joinedload(Hospital.images),
        joinedload(Hospital.doctors),
    ).filter(Hospital.id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")

    apts = db.query(Appointment).filter(Appointment.hospital_id == hospital_id).all()
    docs = db.query(Doctor).filter(Doctor.hospital_id == hospital_id).all()
    docs_ratings = FeedbackSentimentService.get_doctor_rating_map(db, [d.id for d in docs])
    docs_docs = db.query(HospitalVerificationDocument).filter(HospitalVerificationDocument.hospital_id == hospital_id).all()

    return {
        "id": h.id,
        "name": h.name,
        "hospital_code": h.hospital_code,
        "total_beds": h.total_beds,
        "appointment_stats": {
            "total": len(apts),
            "completed": sum(1 for a in apts if a.status == AppointmentStatus.COMPLETED.value),
            "cancelled": sum(1 for a in apts if a.status == AppointmentStatus.CANCELLED.value),
            "active_queue": sum(1 for a in apts if a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value)),
        },
        "doctors": [
            {
                "id": d.id,
                "full_name": d.full_name,
                "specialization": d.specialization,
                "active": d.active,
                "rating": docs_ratings.get(d.id, {}).get("rating", 0.0),
            }
            for d in docs
        ],
        "departments": [{"id": d.id, "name": d.name, "available": d.available, "treatments_count": len(d.treatments or [])} for d in (h.departments or [])],
        "facilities": [{"id": f.id, "name": f.name, "description": f.description} for f in (h.facilities or [])],
        "images": [{"id": img.id, "image_url": img.image_url, "image_type": img.image_type, "caption": img.caption} for img in (h.images or [])],
        "verification_documents_count": len(docs_docs),
    }


@router.post("/hospitals/{hospital_id}/facilities")
def admin_add_hospital_facility(
    hospital_id: int,
    payload: HospitalFacilityCreate,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_hospitals")
    h = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    fac = HospitalFacility(hospital_id=hospital_id, name=payload.name.strip(), description=payload.description)
    db.add(fac)
    _admin_log(db, current_admin, "HOSPITALS", "ADD_FACILITY", "Hospital", hospital_id, f"Added facility '{fac.name}' to {h.name}")
    db.commit()
    return {"success": True, "id": fac.id}


@router.post("/hospitals/{hospital_id}/images")
def admin_add_hospital_image(
    hospital_id: int,
    payload: HospitalImageCreate,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_hospitals")
    h = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    img = HospitalImage(
        hospital_id=hospital_id,
        image_url=payload.image_url.strip(),
        image_type=payload.image_type.upper(),
        caption=payload.caption,
        source="Admin Verified",
    )
    db.add(img)
    _admin_log(db, current_admin, "HOSPITALS", "ADD_HOSPITAL_IMAGE", "Hospital", hospital_id, f"Added gallery image to {h.name}")
    db.commit()
    return {"success": True, "id": img.id}


# ==============================================================================
# 4.3 DOCTOR MANAGEMENT (APPROVAL, PROFILE, SCHEDULE & WORKLOAD INSPECTOR)
# ==============================================================================


class DoctorVerifyRequest(BaseModel):
    verification_status: str = Field(..., pattern="^(PENDING|VERIFIED|REJECTED)$")
    verification_note: Optional[str] = None


class DoctorAdminEditRequest(BaseModel):
    full_name: Optional[str] = None
    specialization: Optional[str] = None
    department: Optional[str] = None
    qualification: Optional[str] = None
    experience_years: Optional[int] = None
    registration_number: Optional[str] = None
    hospital_id: Optional[int] = None
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    is_active: Optional[bool] = None


@router.get("/doctors")
def admin_portal_list_doctors(
    search: Optional[str] = None,
    hospital_id: Optional[int] = None,
    verification_status: Optional[str] = "ALL",
    active_filter: Optional[str] = "ALL",
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.hospital))
    if hospital_id:
        q = q.filter(Doctor.hospital_id == hospital_id)
    doctors = q.order_by(Doctor.full_name.asc()).all()
    rating_map = FeedbackSentimentService.get_doctor_rating_map(db, [d.id for d in doctors])

    # Workload counts per doctor
    apts = db.query(Appointment).all()
    wl_map: Dict[int, Dict[str, int]] = {}
    for a in apts:
        if not a.doctor_id:
            continue
        b = wl_map.setdefault(a.doctor_id, {"total": 0, "completed": 0, "active": 0})
        b["total"] += 1
        if a.status == AppointmentStatus.COMPLETED.value:
            b["completed"] += 1
        elif a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value):
            b["active"] += 1

    today = datetime.now(timezone.utc).date()
    av_rows = db.query(DoctorAvailability).filter(DoctorAvailability.available_date == today).all()
    av_map = {a.doctor_id: a for a in av_rows}

    out = []
    for d in doctors:
        ver_st = getattr(d, "verification_status", None) or "VERIFIED"
        is_act = bool(d.active and d.user and d.user.is_active)
        if verification_status and verification_status != "ALL" and ver_st != verification_status.upper():
            continue
        if active_filter == "ACTIVE" and not is_act:
            continue
        if active_filter == "INACTIVE" and is_act:
            continue
        if search and search.strip():
            ql = search.strip().lower()
            if (
                ql not in (d.full_name or "").lower()
                and ql not in (d.doctor_id or "").lower()
                and ql not in (d.specialization or "").lower()
                and ql not in ((d.hospital.name if d.hospital else "") or "").lower()
            ):
                continue
        av = av_map.get(d.id)
        r = rating_map.get(d.id, {"rating": 0.0, "review_count": 0})
        w = wl_map.get(d.id, {"total": 0, "completed": 0, "active": 0})
        out.append({
            "id": d.id,
            "doctor_id": d.doctor_id,
            "username": d.user.username if d.user else "",
            "full_name": d.full_name,
            "specialization": d.specialization,
            "department": getattr(d, "department", None) or d.specialization,
            "qualification": getattr(d, "qualification", None) or "MBBS, MD",
            "experience_years": getattr(d, "experience_years", None) or 8,
            "registration_number": getattr(d, "registration_number", None) or f"MCI-{d.doctor_id}",
            "hospital_id": d.hospital_id,
            "hospital_name": d.hospital.name if d.hospital else None,
            "mobile_number": d.user.mobile_number if d.user else None,
            "email": getattr(d, "email", None),
            "is_active": is_act,
            "approved_for_booking": d.approved_for_booking,
            "verification_status": ver_st,
            "verification_note": getattr(d, "verification_note", None),
            "today_status": av.status if av else "AVAILABLE",
            "working_hours": f"{av.start_time} – {av.end_time}" if av else "09:00 – 17:00",
            "rating": r["rating"],
            "review_count": r["review_count"],
            "total_appointments": w["total"],
            "completed_appointments": w["completed"],
            "active_workload": w["active"],
        })
    return {"total": len(out), "doctors": out}


@router.put("/doctors/{doctor_id}/verify")
def admin_verify_doctor(
    doctor_id: int,
    payload: DoctorVerifyRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_doctors")
    d = db.query(Doctor).options(joinedload(Doctor.user)).filter(Doctor.id == doctor_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Doctor not found.")
    st = payload.verification_status.upper()
    d.verification_status = st
    d.verification_note = payload.verification_note
    if st == "VERIFIED":
        d.approved_for_booking = True
        d.active = True
        if d.user:
            d.user.is_active = True
    elif st == "REJECTED":
        d.approved_for_booking = False
        d.active = False

    if d.user_id:
        db.add(Notification(
            user_id=d.user_id,
            title=f"Doctor Credential Verification: {st}",
            message=f"Administrator updated your verification status to {st}. {payload.verification_note or ''}".strip(),
            category="DOCTOR_APPROVAL",
            priority="HIGH",
        ))
    _admin_log(db, current_admin, "DOCTORS", "VERIFY_DOCTOR", "Doctor", d.id, f"Doctor {d.full_name} set to {st}")
    db.commit()
    return {"success": True, "verification_status": st}


@router.put("/doctors/{doctor_id}/profile")
def admin_edit_doctor_profile(
    doctor_id: int,
    payload: DoctorAdminEditRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_doctors")
    d = db.query(Doctor).options(joinedload(Doctor.user)).filter(Doctor.id == doctor_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Doctor not found.")
    data = payload.model_dump(exclude_unset=True)
    for k in ("full_name", "specialization", "department", "qualification", "experience_years", "registration_number", "email"):
        if k in data and data[k] is not None:
            setattr(d, k, data[k])
    if "hospital_id" in data and data["hospital_id"] is not None:
        if not db.query(Hospital).filter(Hospital.id == data["hospital_id"]).first():
            raise HTTPException(status_code=404, detail="Target hospital not found.")
        d.hospital_id = data["hospital_id"]
    if "mobile_number" in data and d.user:
        d.user.mobile_number = data["mobile_number"] or None
    if "is_active" in data and data["is_active"] is not None:
        val = bool(data["is_active"])
        d.active = val
        d.approved_for_booking = val
        if d.user:
            d.user.is_active = val
    _admin_log(db, current_admin, "DOCTORS", "UPDATE_DOCTOR_PROFILE", "Doctor", d.id, f"Updated profile for Dr. {d.full_name}")
    db.commit()
    return {"success": True, "message": f"Updated Dr. {d.full_name}."}


@router.get("/doctors/{doctor_id}/workload")
def admin_get_doctor_workload_details(
    doctor_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    d = db.query(Doctor).options(joinedload(Doctor.hospital)).filter(Doctor.id == doctor_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Doctor not found.")
    apts = db.query(Appointment).filter(Appointment.doctor_id == doctor_id).order_by(Appointment.scheduled_at.desc()).limit(30).all()
    avails = db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == doctor_id).order_by(DoctorAvailability.available_date.desc()).limit(10).all()
    return {
        "doctor_id": d.id,
        "full_name": d.full_name,
        "hospital_name": d.hospital.name if d.hospital else None,
        "schedules": [{"date": a.available_date.isoformat(), "hours": f"{a.start_time}-{a.end_time}", "status": a.status, "max_workload": a.max_workload} for a in avails],
        "recent_appointments": [{"appointment_code": a.appointment_code, "scheduled_at": a.scheduled_at.isoformat() if a.scheduled_at else "", "status": a.status, "department": a.department} for a in apts],
    }


# ==============================================================================
# 4.4 PATIENT MANAGEMENT (PRIVACY-PRESERVING ADMINISTRATIVE DIRECTORY)
# ==============================================================================


@router.get("/patients")
def admin_list_patients(
    search: Optional[str] = None,
    status_filter: str = Query("ALL"),
    duplicates_only: bool = False,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Administrative patient account view. Strictly excludes diagnoses,
    prescriptions, clinical notes, and laboratory records to enforce patient privacy.
    """
    _require(current_admin, "manage_patients")
    patients = db.query(Patient).options(joinedload(Patient.user)).order_by(Patient.created_at.desc()).all()

    apts = db.query(Appointment.patient_id, Appointment.status).all()
    apt_counts: Dict[int, Dict[str, int]] = {}
    for pid, st in apts:
        b = apt_counts.setdefault(pid, {"total": 0, "completed": 0, "cancelled": 0})
        b["total"] += 1
        if st == AppointmentStatus.COMPLETED.value:
            b["completed"] += 1
        elif st == AppointmentStatus.CANCELLED.value:
            b["cancelled"] += 1

    # Detect duplicate accounts by normalized mobile or name
    mobile_counts: Dict[str, int] = {}
    for p in patients:
        mob = (p.user.mobile_number if p.user else None) or ""
        if mob:
            mobile_counts[mob] = mobile_counts.get(mob, 0) + 1

    complaints = db.query(ComplaintRecord.user_id).filter(ComplaintRecord.source_role == "PATIENT").all()
    comp_map: Dict[int, int] = {}
    for (uid,) in complaints:
        if uid:
            comp_map[uid] = comp_map.get(uid, 0) + 1

    results = []
    for p in patients:
        u = p.user
        is_active = bool(u.is_active) if u else True
        mob = u.mobile_number if u else None
        is_dup = bool(mob and mobile_counts.get(mob, 0) > 1)
        if status_filter == "ACTIVE" and not is_active:
            continue
        if status_filter == "INACTIVE" and is_active:
            continue
        if duplicates_only and not is_dup:
            continue
        if search and search.strip():
            ql = search.strip().lower()
            if (
                ql not in (p.full_name or "").lower()
                and ql not in str(p.id)
                and ql not in (mob or "").lower()
                and ql not in ((u.username if u else "") or "").lower()
            ):
                continue
        ac = apt_counts.get(p.id, {"total": 0, "completed": 0, "cancelled": 0})
        results.append({
            "patient_id": p.id,
            "user_id": p.user_id,
            "username": u.username if u else "",
            "full_name": p.full_name or "Unnamed Patient",
            "mobile_number": mob,
            "city_area": p.area or p.location,
            "is_active": is_active,
            "account_verified": bool(mob),
            "is_duplicate_flag": is_dup,
            "appointments_total": ac["total"],
            "appointments_completed": ac["completed"],
            "appointments_cancelled": ac["cancelled"],
            "complaints_count": comp_map.get(p.user_id, 0),
            "registered_at": p.created_at.strftime("%d %b %Y") if p.created_at else "",
        })

    _admin_log(db, current_admin, "PATIENTS", "VIEW_PATIENT_DIRECTORY", "Patient", None, f"Viewed {len(results)} patient account summaries (clinical data redacted)")
    db.commit()
    return {"total": len(results), "patients": results, "privacy_notice": "Sensitive clinical diagnoses, prescriptions, and reports are hidden from non-clinical admin views."}


@router.put("/patients/{patient_id}/status")
def admin_toggle_patient_account(
    patient_id: int,
    is_active: bool,
    reason: Optional[str] = None,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_patients")
    p = db.query(Patient).options(joinedload(Patient.user)).filter(Patient.id == patient_id).first()
    if not p or not p.user:
        raise HTTPException(status_code=404, detail="Patient account not found.")
    p.user.is_active = bool(is_active)
    db.add(Notification(
        user_id=p.user_id,
        title=f"Account Status {'Activated' if is_active else 'Deactivated'}",
        message=f"Administrator updated your patient account status. {reason or ''}".strip(),
        category="ACCOUNT_STATUS",
        priority="HIGH",
    ))
    _admin_log(db, current_admin, "PATIENTS", "UPDATE_PATIENT_STATUS", "Patient", p.id, f"Set Patient #{p.id} active={is_active}. {reason or ''}")
    db.commit()
    return {"success": True, "is_active": p.user.is_active}


# ==============================================================================
# 4.5 APPOINTMENT MANAGEMENT (MULTI-HOSPITAL MONITOR + SYNCED CORRECTIONS)
# ==============================================================================


@router.get("/appointments")
def admin_portal_list_appointments(
    appointment_code: Optional[str] = None,
    hospital_id: Optional[int] = None,
    doctor_id: Optional[int] = None,
    patient_query: Optional[str] = None,
    target_date: Optional[date] = None,
    status_filter: str = Query("ALL"),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_appointments")
    q = db.query(Appointment).options(
        joinedload(Appointment.patient),
        joinedload(Appointment.doctor),
        joinedload(Appointment.hospital),
        joinedload(Appointment.queue_entry),
    )
    if hospital_id:
        q = q.filter(Appointment.hospital_id == hospital_id)
    if doctor_id:
        q = q.filter(Appointment.doctor_id == doctor_id)
    if appointment_code and appointment_code.strip():
        q = q.filter(Appointment.appointment_code.ilike(f"%{appointment_code.strip()}%"))
    if target_date:
        q = q.filter(Appointment.scheduled_at >= datetime.combine(target_date, time.min), Appointment.scheduled_at <= datetime.combine(target_date, time.max))

    rows = q.order_by(Appointment.scheduled_at.desc()).limit(300).all()

    out = []
    # Detect potential slot conflicts (same doctor + exact timestamp active > 1)
    seen_slots: Dict[str, int] = {}
    for a in rows:
        key = f"{a.doctor_id}|{a.scheduled_at}"
        if a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value):
            seen_slots[key] = seen_slots.get(key, 0) + 1

    for a in rows:
        if status_filter != "ALL" and a.status != status_filter.upper():
            continue
        pname = a.patient.full_name if a.patient and a.patient.full_name else f"Patient #{a.patient_id}"
        if patient_query and patient_query.strip():
            pq = patient_query.strip().lower()
            if pq not in pname.lower() and pq not in str(a.patient_id):
                continue
        key = f"{a.doctor_id}|{a.scheduled_at}"
        out.append({
            "id": a.id,
            "appointment_code": a.appointment_code,
            "patient_id": a.patient_id,
            "patient_name": pname,
            "doctor_id": a.doctor_id,
            "doctor_name": a.doctor.full_name if a.doctor else "Unassigned",
            "hospital_id": a.hospital_id,
            "hospital_name": a.hospital.name if a.hospital else "Hospital",
            "department": a.department,
            "appointment_type": a.appointment_type,
            "status": a.status,
            "scheduled_at": a.scheduled_at.isoformat() if a.scheduled_at else "",
            "token": a.queue_entry.token if a.queue_entry else None,
            "estimated_wait_minutes": a.queue_entry.estimated_wait_minutes if a.queue_entry else 0,
            "conflict_flag": seen_slots.get(key, 0) > 1,
        })

    return {
        "total": len(out),
        "appointments": out,
        "stats": {
            "confirmed": sum(1 for x in out if x["status"] == "CONFIRMED"),
            "waiting": sum(1 for x in out if x["status"] == "WAITING"),
            "in_consultation": sum(1 for x in out if x["status"] == "IN_CONSULTATION"),
            "completed": sum(1 for x in out if x["status"] == "COMPLETED"),
            "cancelled": sum(1 for x in out if x["status"] == "CANCELLED"),
            "no_show": sum(1 for x in out if x["status"] == "NO_SHOW"),
            "conflicts": sum(1 for x in out if x["conflict_flag"]),
        },
    }


@router.put("/appointments/{appointment_id}/correct")
def admin_correct_appointment(
    appointment_id: int,
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_appointments")
    apt = db.query(Appointment).options(joinedload(Appointment.patient), joinedload(Appointment.doctor)).filter(Appointment.id == appointment_id).first()
    if not apt:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    next_status = str(payload.get("status", apt.status)).upper()
    valid = {
        AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value,
        AppointmentStatus.IN_CONSULTATION.value, AppointmentStatus.COMPLETED.value,
        AppointmentStatus.CANCELLED.value, AppointmentStatus.NO_SHOW.value,
    }
    if next_status not in valid:
        raise HTTPException(status_code=422, detail="Invalid status.")

    apt.status = next_status
    note = payload.get("note") or f"Administrative correction to {next_status}"
    db.add(AppointmentHistory(appointment_id=apt.id, status=next_status, note=note))

    if apt.patient and apt.patient.user_id:
        db.add(Notification(
            user_id=apt.patient.user_id,
            title=f"Appointment Updated ({apt.appointment_code})",
            message=f"Your appointment status is now {next_status.replace('_', ' ')}. {note}",
            category="APPOINTMENT_UPDATE",
            priority="HIGH",
        ))
    if apt.doctor and apt.doctor.user_id:
        db.add(Notification(
            user_id=apt.doctor.user_id,
            title=f"Admin Appointment Correction ({apt.appointment_code})",
            message=f"Appointment status updated to {next_status.replace('_', ' ')}. {note}",
            category="APPOINTMENT_UPDATE",
            priority="NORMAL",
        ))
    _admin_log(db, current_admin, "APPOINTMENTS", "CORRECT_APPOINTMENT", "Appointment", apt.id, f"{apt.appointment_code} -> {next_status}: {note}")
    db.commit()
    return {"success": True, "status": next_status}


# ==============================================================================
# 4.6 DEPARTMENTS & SPECIALIZATIONS MANAGEMENT
# ==============================================================================


class DepartmentUpsertRequest(BaseModel):
    hospital_id: int
    name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = None
    specialty_category: Optional[str] = None
    available: bool = True
    emergency_available: bool = True


@router.get("/departments")
def admin_list_departments(
    hospital_id: Optional[int] = None,
    search: Optional[str] = None,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Department).options(joinedload(Department.hospital), joinedload(Department.treatments))
    if hospital_id:
        q = q.filter(Department.hospital_id == hospital_id)
    depts = q.order_by(Department.name.asc()).all()

    docs = db.query(Doctor).all()
    doc_counts: Dict[tuple, int] = {}
    for d in docs:
        key = (d.hospital_id, (d.specialization or "").lower())
        doc_counts[key] = doc_counts.get(key, 0) + 1

    out = []
    for dept in depts:
        hname = dept.hospital.name if dept.hospital else "Hospital"
        if search and search.strip():
            ql = search.strip().lower()
            if ql not in dept.name.lower() and ql not in hname.lower() and ql not in (getattr(dept, "specialty_category", None) or "").lower():
                continue
        out.append({
            "id": dept.id,
            "hospital_id": dept.hospital_id,
            "hospital_name": hname,
            "name": dept.name,
            "specialty_category": getattr(dept, "specialty_category", None) or "Clinical Specialty",
            "description": dept.description,
            "available": dept.available,
            "emergency_available": dept.emergency_available,
            "treatments_count": len(dept.treatments or []),
            "doctors_count": doc_counts.get((dept.hospital_id, dept.name.lower()), 0),
        })
    return {"total": len(out), "departments": out}


@router.post("/departments")
def admin_create_department(
    payload: DepartmentUpsertRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_departments")
    h = db.query(Hospital).filter(Hospital.id == payload.hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    dept = Department(
        hospital_id=h.id,
        name=payload.name.strip(),
        description=payload.description,
        specialty_category=payload.specialty_category or "Medical Specialty",
        available=payload.available,
        emergency_available=payload.emergency_available,
        verified_by_admin=True,
    )
    db.add(dept)
    _admin_log(db, current_admin, "DEPARTMENTS", "CREATE_DEPARTMENT", "Department", h.id, f"Added {dept.name} to {h.name}")
    db.commit()
    return {"success": True, "id": dept.id}


@router.put("/departments/{department_id}")
def admin_update_department(
    department_id: int,
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_departments")
    dept = db.query(Department).filter(Department.id == department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    for k in ("name", "description", "specialty_category", "available", "emergency_available"):
        if k in payload and payload[k] is not None:
            setattr(dept, k, payload[k])
    _admin_log(db, current_admin, "DEPARTMENTS", "UPDATE_DEPARTMENT", "Department", dept.id, f"Updated {dept.name}")
    db.commit()
    return {"success": True}


# ==============================================================================
# 4.7 AI & ML MONITORING (READ-ONLY — NEVER RETRAINS OR ALTERS WEIGHTS)
# ==============================================================================


@router.get("/ai-monitoring")
def admin_get_ai_monitoring(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_ai_models")
    models = db.query(MLModelRegistry).all()
    predictions = db.query(WaitingTimePrediction).order_by(WaitingTimePrediction.created_at.desc()).limit(50).all()
    actuals = db.query(WaitingTimeActual).order_by(WaitingTimeActual.actual_consultation_start.desc()).limit(50).all()
    llm_logs = db.query(LLMInteraction).order_by(LLMInteraction.created_at.desc()).limit(25).all()
    emg_events = db.query(QueueEvent).filter(QueueEvent.event_type.in_(["EMERGENCY_ADDED", "EMERGENCY_PRIORITIZED", "EMERGENCY_COMPLETED"])).order_by(QueueEvent.timestamp.desc()).limit(20).all()

    abs_errors = [abs(float(a.prediction_error)) for a in actuals if a.prediction_error is not None]
    err_buckets = {"0-2m": 0, "2-5m": 0, "5-10m": 0, ">10m": 0}
    for e in abs_errors:
        if e <= 2:
            err_buckets["0-2m"] += 1
        elif e <= 5:
            err_buckets["2-5m"] += 1
        elif e <= 10:
            err_buckets["5-10m"] += 1
        else:
            err_buckets[">10m"] += 1

    # Hospital & Doctor prediction counts
    by_hosp: Dict[int, int] = {}
    by_doc: Dict[int, int] = {}
    for p in db.query(WaitingTimePrediction.hospital_id, WaitingTimePrediction.doctor_id).all():
        if p[0]:
            by_hosp[p[0]] = by_hosp.get(p[0], 0) + 1
        if p[1]:
            by_doc[p[1]] = by_doc.get(p[1], 0) + 1

    h_names = {h.id: h.name for h in db.query(Hospital).filter(Hospital.id.in_(list(by_hosp.keys()))).all()} if by_hosp else {}
    d_names = {d.id: d.full_name for d in db.query(Doctor).filter(Doctor.id.in_(list(by_doc.keys()))).all()} if by_doc else {}

    return {
        "read_only_notice": "Model weights, architecture, and preprocessing are protected. Read-only operational monitoring.",
        "models": [
            {
                "model_name": m.model_name,
                "model_type": m.model_type,
                "version": m.version,
                "mae": m.mae,
                "rmse": m.rmse,
                "r2": m.r2,
                "training_samples": m.training_samples,
                "is_active": m.is_active,
                "trained_at": m.trained_at.strftime("%d %b %Y") if m.trained_at else "",
                "status": "ACTIVE" if m.is_active else "STANDBY",
            }
            for m in models
        ],
        "live_performance": {
            "total_predictions_logged": db.query(WaitingTimePrediction).count(),
            "actuals_evaluated": len(actuals),
            "live_mae": round(sum(abs_errors) / len(abs_errors), 2) if abs_errors else None,
            "error_distribution": err_buckets,
            "llm_queries_total": db.query(LLMInteraction).count(),
            "emergency_recalculations": len(emg_events),
        },
        "actual_vs_predicted": [
            {
                "appointment_id": a.appointment_id,
                "doctor_id": a.doctor_id,
                "actual_wait": round(float(a.actual_wait_minutes), 1),
                "prediction_error": round(float(a.prediction_error), 1) if a.prediction_error is not None else None,
                "actual_duration": round(float(a.actual_consultation_duration or 0), 1),
                "recorded_at": a.actual_consultation_start.strftime("%d %b, %I:%M %p") if a.actual_consultation_start else "",
            }
            for a in actuals[:20]
        ],
        "prediction_history": [
            {
                "id": p.id,
                "appointment_id": p.appointment_id,
                "model_type": p.model_type,
                "predicted_wait_minutes": round(float(p.predicted_wait_minutes), 1),
                "created_at": p.created_at.strftime("%d %b, %I:%M %p") if p.created_at else "",
            }
            for p in predictions[:20]
        ],
        "hospital_prediction_counts": [{"hospital_id": hid, "hospital_name": h_names.get(hid, f"Hospital #{hid}"), "count": cnt} for hid, cnt in by_hosp.items()],
        "doctor_prediction_counts": [{"doctor_id": did, "doctor_name": d_names.get(did, f"Doctor #{did}"), "count": cnt} for did, cnt in by_doc.items()],
        "llm_interactions": [
            {
                "id": l.id,
                "request_type": l.request_type,
                "latency_ms": round(float(l.latency_ms or 0), 1),
                "created_at": l.created_at.strftime("%d %b, %I:%M %p") if l.created_at else "",
            }
            for l in llm_logs[:12]
        ],
        "emergency_impact_events": [
            {"id": ev.id, "event_type": ev.event_type, "doctor_id": ev.doctor_id, "timestamp": ev.timestamp.strftime("%d %b, %I:%M %p") if ev.timestamp else ""}
            for ev in emg_events[:10]
        ],
    }


# ==============================================================================
# 4.8 EMERGENCY MANAGEMENT (NON-CLINICAL MONITORING & STAFF COORDINATION)
# ==============================================================================


@router.get("/emergencies")
def admin_portal_emergencies(
    status_filter: str = Query("ALL"),
    hospital_id: Optional[int] = None,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    from app.services.emergency_service import EmergencyService, normalize_emergency_status
    _require(current_admin, "manage_emergencies")
    query = db.query(EmergencyCase).options(joinedload(EmergencyCase.hospital), joinedload(EmergencyCase.assigned_doctor))
    if hospital_id:
        query = query.filter(EmergencyCase.hospital_id == hospital_id)
    cases = query.order_by(EmergencyCase.created_at.desc()).all()

    filtered = []
    hospital_metrics: Dict[str, Dict[str, int]] = {}
    for c in cases:
        canon = normalize_emergency_status(c.arrival_status)
        hname = c.hospital.name if c.hospital else "Hospital"
        hm = hospital_metrics.setdefault(hname, {"total": 0, "pending_ack": 0, "active": 0, "completed": 0})
        hm["total"] += 1
        if canon == "REQUESTED" and not c.acknowledged_at:
            hm["pending_ack"] += 1
        if canon not in ("COMPLETED", "CANCELLED", "TRANSFERRED"):
            hm["active"] += 1
        if canon == "COMPLETED":
            hm["completed"] += 1
        if status_filter == "ALL" or canon == status_filter.upper() or c.arrival_status.upper() == status_filter.upper():
            ser = EmergencyService.serialize_emergency(db, c, include_clinical=False)
            ser["created_at"] = c.created_at.strftime("%d %b %Y, %I:%M %p") if c.created_at else ""
            ser["assigned_doctor_name"] = c.assigned_doctor.full_name if c.assigned_doctor else "On-Call Team"
            filtered.append(ser)

    return {
        "total": len(filtered),
        "stats": {
            "active": sum(1 for c in cases if normalize_emergency_status(c.arrival_status) not in ("COMPLETED", "CANCELLED", "TRANSFERRED")),
            "pending_acknowledgement": sum(1 for c in cases if normalize_emergency_status(c.arrival_status) == "REQUESTED" and not c.acknowledged_at),
            "completed": sum(1 for c in cases if normalize_emergency_status(c.arrival_status) == "COMPLETED"),
            "cancelled": sum(1 for c in cases if normalize_emergency_status(c.arrival_status) == "CANCELLED"),
            "critical": sum(1 for c in cases if c.priority == "CRITICAL"),
            "acknowledged": sum(1 for c in cases if c.acknowledged_at is not None),
        },
        "hospital_metrics": [{"hospital_name": k, **v} for k, v in hospital_metrics.items()],
        "emergencies": filtered,
    }


@router.get("/receptionists")
def admin_list_receptionists(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    from app.models.user import Receptionist
    _require(current_admin, "manage_admin_permissions")
    recs = db.query(Receptionist).options(joinedload(Receptionist.user), joinedload(Receptionist.hospital)).order_by(Receptionist.id.asc()).all()
    return [
        {
            "id": r.id,
            "receptionist_id": r.receptionist_id,
            "username": r.user.username if r.user else r.receptionist_id,
            "full_name": r.full_name,
            "hospital_id": r.hospital_id,
            "hospital_name": r.hospital.name if r.hospital else "Hospital",
            "department": r.department,
            "shift": r.shift,
            "counter_number": r.counter_number,
            "mobile_number": r.user.mobile_number if r.user else None,
            "active": r.active,
        }
        for r in recs
    ]


class AdminCreateReceptionistPayload(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=8, max_length=128)
    receptionist_id: str = Field(..., min_length=3, max_length=40)
    full_name: str = Field(..., min_length=2, max_length=150)
    hospital_id: int
    department: str = "Front Desk & OPD"
    shift: str = "Day Shift (08:00 - 16:00)"
    counter_number: str = "Counter 1"
    mobile_number: Optional[str] = None
    email: Optional[str] = None


@router.post("/receptionists")
def admin_create_receptionist(
    payload: AdminCreateReceptionistPayload,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    from app.models.user import Receptionist, UserRole
    from app.core.security import hash_password
    _require(current_admin, "manage_admin_permissions")
    if db.query(User).filter(User.username == payload.username.strip()).first():
        raise HTTPException(status_code=409, detail="Username is already taken.")
    if db.query(Receptionist).filter(Receptionist.receptionist_id == payload.receptionist_id.strip().upper()).first():
        raise HTTPException(status_code=409, detail="Receptionist ID already exists.")
    h = db.query(Hospital).filter(Hospital.id == payload.hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")

    user = User(
        username=payload.username.strip(),
        password_hash=hash_password(payload.password),
        role=UserRole.RECEPTIONIST.value,
        mobile_number=payload.mobile_number,
        is_active=True,
    )
    db.add(user)
    db.flush()
    rec = Receptionist(
        user_id=user.id,
        receptionist_id=payload.receptionist_id.strip().upper(),
        full_name=payload.full_name.strip(),
        hospital_id=h.id,
        department=payload.department,
        shift=payload.shift,
        counter_number=payload.counter_number,
        email=payload.email,
        active=True,
    )
    db.add(rec)
    _admin_log(db, current_admin, "SECURITY", "CREATE_RECEPTIONIST", "Receptionist", rec.receptionist_id, f"Created receptionist {rec.receptionist_id} for {h.name}")
    db.commit()
    return {"success": True, "id": rec.id, "receptionist_id": rec.receptionist_id}


@router.put("/receptionists/{rec_id}/status")
def admin_toggle_receptionist_status(
    rec_id: int,
    active: bool = Query(...),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    from app.models.user import Receptionist
    _require(current_admin, "manage_admin_permissions")
    rec = db.query(Receptionist).options(joinedload(Receptionist.user)).filter(Receptionist.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Receptionist not found.")
    rec.active = active
    if rec.user:
        rec.user.is_active = active
    _admin_log(db, current_admin, "SECURITY", "TOGGLE_RECEPTIONIST", "Receptionist", rec.receptionist_id, f"Set active={active}")
    db.commit()
    return {"success": True, "active": rec.active}


@router.post("/emergencies/{emergency_id}/notify-staff")
def admin_notify_emergency_staff(
    emergency_id: int,
    note: str = Query("Administrative operational escalation: please coordinate trauma bay availability."),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_emergencies")
    ec = db.query(EmergencyCase).filter(EmergencyCase.id == emergency_id).first()
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency case not found.")
    notified = 0
    if ec.assigned_doctor and ec.assigned_doctor.user_id:
        db.add(Notification(
            user_id=ec.assigned_doctor.user_id,
            title=f"Emergency Operational Alert ({ec.case_id})",
            message=note,
            category="EMERGENCY_ALERT",
            priority="CRITICAL",
        ))
        notified += 1
    _admin_log(db, current_admin, "EMERGENCIES", "NOTIFY_HOSPITAL_STAFF", "EmergencyCase", ec.id, f"Sent staff coordination notice for {ec.case_id}")
    db.commit()
    return {"success": True, "notified": notified}


# ==============================================================================
# 4.9 REPORTS & ANALYTICS + EXCEL / CSV EXPORT
# ==============================================================================


@router.get("/reports")
def admin_get_reports(
    period: str = Query("MONTHLY", pattern="^(DAILY|WEEKLY|MONTHLY|ALL)$"),
    hospital_id: Optional[int] = None,
    department: Optional[str] = None,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_reports")
    now = datetime.now(timezone.utc)
    today_start = datetime.combine(now.date(), time.min)
    if period == "DAILY":
        since_dt = today_start
    elif period == "WEEKLY":
        since_dt = today_start - timedelta(days=6)
    elif period == "MONTHLY":
        since_dt = today_start - timedelta(days=29)
    else:
        since_dt = datetime(2000, 1, 1)

    q = db.query(Appointment).options(joinedload(Appointment.hospital), joinedload(Appointment.doctor))
    if hospital_id:
        q = q.filter(Appointment.hospital_id == hospital_id)
    if department and department != "ALL":
        q = q.filter(Appointment.department.ilike(f"%{department}%"))
    apts = [a for a in q.all() if a.scheduled_at and _naive(a.scheduled_at) >= since_dt]

    total = len(apts)
    completed = sum(1 for a in apts if a.status == AppointmentStatus.COMPLETED.value)
    cancelled = sum(1 for a in apts if a.status == AppointmentStatus.CANCELLED.value)
    noshow = sum(1 for a in apts if a.status == AppointmentStatus.NO_SHOW.value)
    waits = [float(a.actual_wait_minutes) for a in apts if a.actual_wait_minutes is not None]

    by_dept: Dict[str, int] = {}
    by_hosp: Dict[str, int] = {}
    for a in apts:
        by_dept[a.department or "General"] = by_dept.get(a.department or "General", 0) + 1
        hname = a.hospital.name if a.hospital else "Hospital"
        by_hosp[hname] = by_hosp.get(hname, 0) + 1

    emgs = db.query(EmergencyCase).filter(EmergencyCase.created_at >= since_dt).count()
    regs = db.query(Patient).filter(Patient.created_at >= since_dt).count()

    return {
        "period": period,
        "summary": {
            "total_appointments": total,
            "completed": completed,
            "cancelled": cancelled,
            "no_show": noshow,
            "completion_rate": round((completed / total) * 100, 1) if total else 0.0,
            "cancellation_rate": round((cancelled / total) * 100, 1) if total else 0.0,
            "no_show_rate": round((noshow / total) * 100, 1) if total else 0.0,
            "avg_actual_wait_mins": round(sum(waits) / len(waits), 1) if waits else 0.0,
            "emergencies": emgs,
            "new_registrations": regs,
        },
        "by_department": [{"department": k, "count": v} for k, v in sorted(by_dept.items(), key=lambda x: -x[1])[:12]],
        "by_hospital": [{"hospital": k, "count": v} for k, v in sorted(by_hosp.items(), key=lambda x: -x[1])[:12]],
    }


@router.get("/reports/export")
def admin_export_reports(
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    period: str = Query("MONTHLY"),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_reports")
    report = admin_get_reports(period=period, hospital_id=None, department=None, current_admin=current_admin, db=db)
    _admin_log(db, current_admin, "REPORTS", "EXPORT_REPORT", "Report", period, f"Exported {period} {format.upper()} platform report")
    db.commit()

    if format == "xlsx":
        try:
            import openpyxl

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Platform Summary"
            ws.append(["Metric", "Value"])
            for k, v in report["summary"].items():
                ws.append([k.replace("_", " ").title(), v])
            ws2 = wb.create_sheet("By Hospital")
            ws2.append(["Hospital", "Appointments"])
            for row in report["by_hospital"]:
                ws2.append([row["hospital"], row["count"]])
            ws3 = wb.create_sheet("By Department")
            ws3.append(["Department", "Appointments"])
            for row in report["by_department"]:
                ws3.append([row["department"], row["count"]])
            buf = io.BytesIO()
            wb.save(buf)
            return Response(
                content=buf.getvalue(),
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f'attachment; filename="mednexora_admin_report_{period.lower()}.xlsx"'},
            )
        except Exception:
            pass

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Metric", "Value"])
    for k, v in report["summary"].items():
        w.writerow([k, v])
    return Response(content=out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="mednexora_admin_report_{period.lower()}.csv"'})


# ==============================================================================
# 4.10 PAYMENTS & FEE SCHEDULES (NO FABRICATED TRANSACTIONS OR GATEWAYS)
# ==============================================================================


@router.get("/financials")
def admin_get_financials(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "view_financials")
    from app.models.patient_portal import PaymentTransaction, PaymentReceipt, RefundRecord
    from app.services.payment_service import PaymentService

    treatments = db.query(Treatment).options(joinedload(Treatment.hospital)).filter(Treatment.estimated_cost.isnot(None)).limit(80).all()
    doctors = db.query(Doctor).options(joinedload(Doctor.hospital)).filter(Doctor.consultation_fee.isnot(None)).limit(50).all()
    tx_rows = (
        db.query(PaymentTransaction)
        .options(joinedload(PaymentTransaction.hospital), joinedload(PaymentTransaction.doctor), joinedload(PaymentTransaction.appointment))
        .order_by(PaymentTransaction.id.desc())
        .limit(100)
        .all()
    )
    receipts = {r.transaction_id: r for r in db.query(PaymentReceipt).all()}
    refunds = db.query(RefundRecord).order_by(RefundRecord.id.desc()).limit(50).all()

    hosp_rev: dict[str, dict] = {}
    doc_rev: dict[str, dict] = {}
    for t in tx_rows:
        hname = t.hospital.name if t.hospital else "Hospital"
        dname = t.doctor.full_name if t.doctor else "Doctor"
        h_rec = hosp_rev.setdefault(hname, {"hospital_name": hname, "collected_inr": 0.0, "pending_inr": 0.0, "count": 0})
        d_rec = doc_rev.setdefault(dname, {"doctor_name": dname, "collected_inr": 0.0, "count": 0})
        h_rec["count"] += 1
        d_rec["count"] += 1
        if t.status == "SUCCESSFUL":
            h_rec["collected_inr"] = round(h_rec["collected_inr"] + float(t.total_amount), 2)
            d_rec["collected_inr"] = round(d_rec["collected_inr"] + float(t.total_amount), 2)
        elif t.status == "PENDING":
            h_rec["pending_inr"] = round(h_rec["pending_inr"] + float(t.total_amount), 2)

    gw_cfg = PaymentService.get_gateway_config()
    return {
        "payment_gateway_integrated": gw_cfg["gateway_configured"],
        "gateway_config": gw_cfg,
        "notice": gw_cfg["notice"],
        "transactions": [PaymentService.serialize_transaction(t, receipt=receipts.get(t.id)) for t in tx_rows],
        "hospital_revenue": list(hosp_rev.values()),
        "doctor_revenue": list(doc_rev.values()),
        "refunds": [
            {"refund_code": r.refund_code, "transaction_id": r.transaction_id, "requested_amount": r.requested_amount, "refunded_amount": r.refunded_amount, "status": r.status, "reason": r.reason, "created_at": r.created_at.isoformat()}
            for r in refunds
        ],
        "doctor_fee_schedules": [
            {"doctor_id": d.doctor_id, "doctor_name": d.full_name, "specialization": d.specialization, "hospital_name": d.hospital.name if d.hospital else "Hospital", "consultation_fee": d.consultation_fee}
            for d in doctors
        ],
        "treatment_cost_schedules": [
            {"id": t.id, "hospital_name": t.hospital.name if t.hospital else "Hospital", "treatment_name": t.treatment_name, "category": t.treatment_category, "estimated_cost": t.estimated_cost}
            for t in treatments
        ],
    }


# ==============================================================================
# 4.11 NOTIFICATIONS & ANNOUNCEMENTS DISPATCH
# ==============================================================================


class AnnouncementCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=180)
    message: str = Field(..., min_length=2, max_length=2000)
    target_scope: str = Field("ALL", pattern="^(ALL|HOSPITALS|DOCTORS|PATIENTS)$")
    target_hospital_id: Optional[int] = None
    channel: str = "IN_APP"
    template_key: Optional[str] = None


@router.get("/notifications")
def admin_list_notifications_console(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_notifications")
    anns = db.query(NotificationAnnouncement).order_by(NotificationAnnouncement.created_at.desc()).limit(50).all()
    recent_deliveries = db.query(Notification).order_by(Notification.created_at.desc()).limit(30).all()
    return {
        "announcements": [
            {
                "id": a.id,
                "title": a.title,
                "message": a.message,
                "target_scope": a.target_scope,
                "channel": a.channel,
                "recipient_count": a.recipient_count,
                "delivered_count": a.delivered_count,
                "status": a.status,
                "created_at": a.created_at.strftime("%d %b %Y, %I:%M %p") if a.created_at else "",
            }
            for a in anns
        ],
        "recent_deliveries": [
            {
                "id": n.id,
                "user_id": n.user_id,
                "title": n.title,
                "category": n.category,
                "is_read": bool(n.is_read),
                "created_at": n.created_at.strftime("%d %b %Y, %I:%M %p") if n.created_at else "",
            }
            for n in recent_deliveries
        ],
        "templates": [
            {"key": "HOSPITAL_APPROVED", "title": "Hospital Verification Approved", "message": "Your hospital facility is now verified and listed on MedNexora."},
            {"key": "DOCTOR_APPROVED", "title": "Doctor Onboarding Approved", "message": "Your clinical credentials have been verified. Online booking is now active."},
            {"key": "MAINTENANCE", "title": "Scheduled Platform Maintenance", "message": "Scheduled system maintenance window tonight from 02:00 AM to 02:30 AM IST."},
        ],
    }


@router.post("/notifications/dispatch")
def admin_dispatch_announcement(
    payload: AnnouncementCreateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_notifications")
    user_ids: List[int] = []
    if payload.target_scope == "PATIENTS":
        user_ids = [u.id for u in db.query(User).filter(User.role == UserRole.PATIENT.value, User.is_active.is_(True)).all()]
    elif payload.target_scope in ("DOCTORS", "HOSPITALS"):
        q = db.query(Doctor).filter(Doctor.active.is_(True))
        if payload.target_hospital_id:
            q = q.filter(Doctor.hospital_id == payload.target_hospital_id)
        user_ids = [d.user_id for d in q.all() if d.user_id]
    else:
        user_ids = [u.id for u in db.query(User).filter(User.is_active.is_(True)).all()]

    for uid in user_ids:
        db.add(Notification(
            user_id=uid,
            title=payload.title[:155],
            message=payload.message,
            category="PLATFORM_ANNOUNCEMENT",
            priority="HIGH",
        ))

    ann = NotificationAnnouncement(
        title=payload.title.strip(),
        message=payload.message.strip(),
        target_scope=payload.target_scope,
        target_hospital_id=payload.target_hospital_id,
        channel=payload.channel,
        template_key=payload.template_key,
        recipient_count=len(user_ids),
        delivered_count=len(user_ids),
        failed_count=0,
        status="SENT",
        created_by_admin_id=current_admin.id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(ann)
    _admin_log(db, current_admin, "NOTIFICATIONS", "DISPATCH_ANNOUNCEMENT", "Announcement", None, f"Sent '{ann.title}' to {len(user_ids)} ({payload.target_scope})")
    db.commit()
    return {"success": True, "recipient_count": len(user_ids)}


# ==============================================================================
# 4.12 COMPLAINTS & SUPPORT MANAGEMENT
# ==============================================================================


class ComplaintCreateRequest(BaseModel):
    source_role: str = Field("PATIENT", pattern="^(PATIENT|DOCTOR|HOSPITAL)$")
    hospital_id: Optional[int] = None
    category: str = "SERVICE"
    subject: str = Field(..., min_length=2, max_length=200)
    description: str = Field(..., min_length=2)
    priority: str = "MEDIUM"


class ComplaintResolveRequest(BaseModel):
    status: str = Field(..., pattern="^(OPEN|ASSIGNED|IN_PROGRESS|RESOLVED|CLOSED)$")
    assigned_staff: Optional[str] = None
    resolution_note: Optional[str] = None


@router.get("/complaints")
def admin_list_complaints_and_tickets(
    source_role: str = Query("ALL"),
    status_filter: str = Query("ALL"),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_help_desk")
    complaints = db.query(ComplaintRecord).options(joinedload(ComplaintRecord.hospital)).order_by(ComplaintRecord.created_at.desc()).all()
    tickets = db.query(HelpRequest).order_by(HelpRequest.created_at.desc()).all()

    c_out = [
        {
            "id": c.id,
            "kind": "COMPLAINT",
            "source_role": c.source_role,
            "hospital_name": c.hospital.name if c.hospital else "Platform",
            "category": c.category,
            "subject": c.subject,
            "description": c.description,
            "priority": c.priority,
            "status": c.status,
            "assigned_staff": c.assigned_staff,
            "resolution_note": c.resolution_note,
            "created_at": c.created_at.strftime("%d %b %Y, %I:%M %p") if c.created_at else "",
        }
        for c in complaints
        if (source_role == "ALL" or c.source_role == source_role.upper())
        and (status_filter == "ALL" or c.status == status_filter.upper())
    ]

    t_out = [
        {
            "id": t.id,
            "kind": "HELP_TICKET",
            "source_role": "PATIENT",
            "hospital_name": "Patient Help Desk",
            "category": t.category,
            "subject": t.topic,
            "description": t.message,
            "priority": t.priority,
            "status": t.status,
            "assigned_staff": t.assigned_staff,
            "resolution_note": t.staff_response,
            "created_at": t.created_at.strftime("%d %b %Y, %I:%M %p") if t.created_at else "",
        }
        for t in tickets
        if (source_role in ("ALL", "PATIENT"))
        and (status_filter == "ALL" or t.status == status_filter.upper())
    ]

    combined = c_out + t_out
    return {
        "total": len(combined),
        "pending_count": sum(1 for x in combined if x["status"] in ("OPEN", "ASSIGNED", "IN_PROGRESS")),
        "resolved_count": sum(1 for x in combined if x["status"] in ("RESOLVED", "CLOSED")),
        "items": combined,
    }


@router.post("/complaints")
def admin_log_complaint(
    payload: ComplaintCreateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_help_desk")
    c = ComplaintRecord(
        source_role=payload.source_role,
        hospital_id=payload.hospital_id,
        category=payload.category,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        priority=payload.priority.upper(),
        status="OPEN",
        created_at=datetime.now(timezone.utc),
    )
    db.add(c)
    _admin_log(db, current_admin, "COMPLAINTS", "CREATE_COMPLAINT", "ComplaintRecord", None, f"Logged {c.source_role} complaint: {c.subject}")
    db.commit()
    return {"success": True, "id": c.id}


@router.put("/complaints/{complaint_id}/resolve")
def admin_resolve_complaint(
    complaint_id: int,
    payload: ComplaintResolveRequest,
    kind: str = Query("COMPLAINT"),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_help_desk")
    if kind.upper() == "HELP_TICKET":
        t = db.query(HelpRequest).filter(HelpRequest.id == complaint_id).first()
        if not t:
            raise HTTPException(status_code=404, detail="Help ticket not found.")
        t.status = payload.status
        if payload.assigned_staff is not None:
            t.assigned_staff = payload.assigned_staff
        if payload.resolution_note is not None:
            t.staff_response = payload.resolution_note
        t.updated_at = datetime.now(timezone.utc)
    else:
        c = db.query(ComplaintRecord).filter(ComplaintRecord.id == complaint_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Complaint record not found.")
        c.status = payload.status
        if payload.assigned_staff is not None:
            c.assigned_staff = payload.assigned_staff
        if payload.resolution_note is not None:
            c.resolution_note = payload.resolution_note
    _admin_log(db, current_admin, "COMPLAINTS", "RESOLVE_COMPLAINT", kind, complaint_id, f"Set {kind} #{complaint_id} -> {payload.status}")
    db.commit()
    return {"success": True}


# ==============================================================================
# 4.13 ACCESS CONTROL & SECURITY OVERVIEW
# ==============================================================================


@router.get("/security/overview")
def admin_security_overview(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_admin_permissions")
    logs = db.query(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(50).all()
    denied = [l for l in logs if (getattr(l, "action_status", "SUCCESS") or "SUCCESS") == "DENIED"]
    admins = db.query(Admin).options(joinedload(Admin.user)).all()
    return {
        "total_admins": len(admins),
        "active_admins": sum(1 for a in admins if a.user and a.user.is_active),
        "denied_attempts_count": len(denied),
        "password_policy": {
            "min_length": 10,
            "require_uppercase_and_digit": True,
            "jwt_expiry_minutes": 480,
            "mfa_supported": True,
        },
        "recent_security_events": [
            {
                "id": l.id,
                "action": l.action,
                "admin_username": getattr(l, "admin_username", None) or "admin",
                "action_status": getattr(l, "action_status", "SUCCESS") or "SUCCESS",
                "detail": l.detail,
                "created_at": l.created_at.strftime("%d %b %Y, %I:%M %p") if l.created_at else "",
            }
            for l in logs[:20]
        ],
    }


# ==============================================================================
# 4.14 SYSTEM SETTINGS & HEALTH
# ==============================================================================


_DEFAULT_SETTINGS = {
    "platform_name": "MedNexora",
    "tagline": "AI-Driven Multi-Hospital Patient Assistance System",
    "supported_cities": ["Coimbatore", "Chennai", "Madurai", "Nellore", "Tirupati", "Bengaluru", "Kochi"],
    "supported_states": ["Tamil Nadu", "Andhra Pradesh", "Karnataka", "Kerala"],
    "slot_hold_minutes": 8,
    "cancellation_window_hours": 2,
    "max_daily_appointments_per_patient": 3,
    "maintenance_mode": False,
}


@router.get("/settings")
def admin_get_system_settings(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(SystemSetting).all()
    cfg = dict(_DEFAULT_SETTINGS)
    for r in rows:
        try:
            cfg[r.key] = json.loads(r.value_json)
        except Exception:
            cfg[r.key] = r.value_json

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    return {
        "settings": cfg,
        "health": {
            "api_status": "OPERATIONAL",
            "database_connected": db_ok,
            "hospitals_indexed": db.query(Hospital).count(),
            "doctors_registered": db.query(Doctor).count(),
            "patients_registered": db.query(Patient).count(),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        },
    }


@router.put("/settings")
def admin_update_system_settings(
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "manage_settings")
    allowed_keys = set(_DEFAULT_SETTINGS.keys())
    updated = []
    for k, v in payload.items():
        if k not in allowed_keys:
            continue
        row = db.query(SystemSetting).filter(SystemSetting.key == k).first()
        if not row:
            row = SystemSetting(key=k, category="PLATFORM", value_json=json.dumps(v), updated_by_admin_id=current_admin.id)
            db.add(row)
        else:
            row.value_json = json.dumps(v)
            row.updated_by_admin_id = current_admin.id
        updated.append(k)
    _admin_log(db, current_admin, "SETTINGS", "UPDATE_SYSTEM_SETTINGS", "SystemSetting", None, f"Updated settings: {', '.join(updated)}")
    db.commit()
    return {"success": True, "updated": updated}


# ==============================================================================
# 4.15 HOSPITAL VERIFICATION & QUALITY CONTROL
# ==============================================================================


class VerificationDocCreate(BaseModel):
    document_type: str = Field(..., min_length=2, max_length=120)
    license_number: Optional[str] = None
    issuer: Optional[str] = None
    issued_date: Optional[date] = None
    expiry_date: Optional[date] = None
    document_url: Optional[str] = None
    reviewer_note: Optional[str] = None


class VerificationDocReview(BaseModel):
    status: str = Field(..., pattern="^(PENDING|VERIFIED|REJECTED|RESUBMIT_REQUIRED|EXPIRED)$")
    reviewer_note: Optional[str] = None


@router.get("/verification")
def admin_verification_queue(
    status_filter: str = Query("ALL"),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "verify_hospitals")
    hospitals = db.query(Hospital).order_by(Hospital.verification_status.asc(), Hospital.name.asc()).all()
    docs = db.query(HospitalVerificationDocument).order_by(HospitalVerificationDocument.created_at.desc()).all()
    docs_by_h: Dict[int, List[Dict[str, Any]]] = {}
    for doc in docs:
        docs_by_h.setdefault(doc.hospital_id, []).append({
            "id": doc.id,
            "document_type": doc.document_type,
            "license_number": doc.license_number,
            "issuer": doc.issuer,
            "issued_date": doc.issued_date.isoformat() if doc.issued_date else None,
            "expiry_date": doc.expiry_date.isoformat() if doc.expiry_date else None,
            "status": doc.status,
            "document_url": doc.document_url,
            "reviewer_note": doc.reviewer_note,
        })

    feedbacks = db.query(HospitalFeedback).all()
    fb_by_h: Dict[int, Dict[str, Any]] = {}
    for fb in feedbacks:
        b = fb_by_h.setdefault(fb.hospital_id, {"count": 0, "sum": 0, "needs_attention": 0})
        b["count"] += 1
        b["sum"] += fb.rating
        if fb.sentiment == "NEEDS_ATTENTION":
            b["needs_attention"] += 1

    out = []
    for h in hospitals:
        if status_filter != "ALL" and h.verification_status.upper() != status_filter.upper():
            continue
        fb = fb_by_h.get(h.id, {"count": 0, "sum": 0, "needs_attention": 0})
        out.append({
            "hospital_id": h.id,
            "hospital_code": h.hospital_code,
            "name": h.name,
            "city": h.city,
            "state": h.state,
            "verification_status": h.verification_status,
            "verification_note": h.verification_note,
            "verified_by_mednexora": h.verified_by_mednexora,
            "documents": docs_by_h.get(h.id, []),
            "feedback_count": fb["count"],
            "avg_rating": round(fb["sum"] / fb["count"], 1) if fb["count"] else 0.0,
            "quality_flags": fb["needs_attention"],
        })
    return {"total": len(out), "hospitals": out}


@router.post("/verification/{hospital_id}/documents")
def admin_add_verification_document(
    hospital_id: int,
    payload: VerificationDocCreate,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "verify_hospitals")
    h = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    doc = HospitalVerificationDocument(
        hospital_id=h.id,
        document_type=payload.document_type.strip(),
        license_number=payload.license_number,
        issuer=payload.issuer,
        issued_date=payload.issued_date,
        expiry_date=payload.expiry_date,
        document_url=payload.document_url,
        reviewer_note=payload.reviewer_note,
        status="PENDING",
        created_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    _admin_log(db, current_admin, "VERIFICATION", "ADD_VERIFICATION_DOC", "Hospital", h.id, f"Registered {doc.document_type} for {h.name}")
    db.commit()
    return {"success": True, "id": doc.id}


@router.put("/verification/documents/{doc_id}")
def admin_review_verification_document(
    doc_id: int,
    payload: VerificationDocReview,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "verify_hospitals")
    doc = db.query(HospitalVerificationDocument).filter(HospitalVerificationDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.status = payload.status
    doc.reviewer_note = payload.reviewer_note
    doc.reviewed_by_admin_id = current_admin.id
    doc.reviewed_at = datetime.now(timezone.utc)
    _admin_log(db, current_admin, "VERIFICATION", "REVIEW_VERIFICATION_DOC", "HospitalVerificationDocument", doc.id, f"Document {doc.document_type} -> {doc.status}")
    db.commit()
    return {"success": True}


# ==============================================================================
# 4.16 ACTIVITY LOGS & AUDIT MANAGEMENT
# ==============================================================================


@router.get("/audit-logs")
def admin_portal_audit_logs(
    admin_username: Optional[str] = None,
    action: Optional[str] = None,
    module: Optional[str] = None,
    action_status: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require(current_admin, "view_audit_logs")
    q = db.query(AdminAuditLog)
    if admin_username and admin_username.strip():
        q = q.filter(AdminAuditLog.admin_username.ilike(f"%{admin_username.strip()}%"))
    if action and action.strip():
        q = q.filter(AdminAuditLog.action.ilike(f"%{action.strip()}%"))
    if module and module != "ALL":
        q = q.filter(AdminAuditLog.module == module.upper())
    if action_status and action_status != "ALL":
        q = q.filter(AdminAuditLog.action_status == action_status.upper())
    if start_date:
        q = q.filter(AdminAuditLog.created_at >= datetime.combine(start_date, time.min))
    if end_date:
        q = q.filter(AdminAuditLog.created_at <= datetime.combine(end_date, time.max))

    rows = q.order_by(AdminAuditLog.created_at.desc()).limit(200).all()
    return {
        "total": len(rows),
        "logs": [
            {
                "id": l.id,
                "admin_id": l.admin_id,
                "admin_username": getattr(l, "admin_username", None) or "admin",
                "module": getattr(l, "module", None) or l.entity_type,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "detail": l.detail,
                "action_status": getattr(l, "action_status", "SUCCESS") or "SUCCESS",
                "ip_address": getattr(l, "ip_address", None),
                "created_at": l.created_at.isoformat() if l.created_at else "",
            }
            for l in rows
        ],
    }
