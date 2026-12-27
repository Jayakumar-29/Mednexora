"""
MedNexora Doctors Portal Comprehensive API Router (12 Modules).

All endpoints strictly require an authenticated doctor (`get_current_doctor`),
enforce per-doctor authorization on patient/appointment/emergency records,
preserve existing trained ML/DL waiting-time models, and synchronize seamlessly
with the existing Patient Portal via shared DB models and Notification records.
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.ai.appointment_engine.queue_manager import QueueManager
from app.ai.appointment_engine.slot_allocator import (
    _release_slot_atomically,
    cancel_slot_and_appointment_atomically,
    reschedule_slot_and_appointment_atomically,
)
from app.ai.appointment_engine.slot_optimizer import SlotOptimizer
from app.ai.prescription_engine import MEDICINE_KNOWLEDGE_CATALOG
from app.ai.waiting_time.features import FeatureEngineeringService
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine
from app.api.deps import get_current_doctor, get_current_user
from app.core.security import hash_password, verify_password
from app.database.session import get_db
from app.models.appointment import (
    Appointment,
    AppointmentHistory,
    AppointmentQueue,
    AppointmentSlot,
    AppointmentStatus,
    DoctorAvailability,
    DoctorBreak,
    DoctorLeave,
    DoctorStatus,
    EmergencyArrivalStatus,
    EmergencyCase,
    EmergencyPriority,
    MLModelRegistry,
    Notification,
    QueueEvent,
    SlotStatus,
    WaitingTimeActual,
    WaitingTimePrediction,
)
from app.models.doctor_portal import DoctorHoliday, DoctorSessionLog, PatientClinicalRecord
from app.models.hospital import Hospital
from app.models.support import HospitalFeedback
from app.models.user import Doctor, Patient, User
from app.services.doctor_portal_service import DoctorPortalService
from app.services.event_processor import QueueEventProcessor
from app.services.feedback_service import FeedbackSentimentService

router = APIRouter(prefix="/doctors/portal", tags=["Doctors Portal (12 Modules)"])


def _naive_dt(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def _status_display(raw_status: str, apt: Optional[Appointment] = None) -> str:
    if apt and apt.is_emergency and raw_status not in (AppointmentStatus.COMPLETED.value, AppointmentStatus.CANCELLED.value):
        return "Emergency"
    if raw_status == AppointmentStatus.CONFIRMED.value and apt and getattr(apt, "priority_level", None) == "PENDING_APPROVAL":
        return "Pending"
    if raw_status == AppointmentStatus.WAITING.value and apt and apt.actual_arrival_time and not apt.actual_consultation_start:
        # Both Arrived / Waiting apply cleanly; expose Arrived if freshly checked in
        return "Waiting"
    mapping = {
        "PENDING": "Pending",
        "CONFIRMED": "Confirmed",
        "ARRIVED": "Arrived",
        "WAITING": "Waiting",
        "IN_CONSULTATION": "In Consultation",
        "COMPLETED": "Completed",
        "CANCELLED": "Cancelled",
        "NO_SHOW": "No Show",
        "EMERGENCY_DELAYED": "Emergency",
    }
    return mapping.get(raw_status, raw_status.replace("_", " ").title())


def _serialize_doctor_appointment(apt: Appointment, db: Session, include_ai: bool = False) -> Dict[str, Any]:
    pred_data: Optional[Dict[str, Any]] = None
    if include_ai and apt.status in (
        AppointmentStatus.CONFIRMED.value,
        AppointmentStatus.WAITING.value,
        AppointmentStatus.IN_CONSULTATION.value,
    ):
        try:
            pred_data = HybridWaitingTimeEngine.predict(db, apt.id, persist_prediction=False)
        except Exception:
            pred_data = None

    wait_mins = (
        float(pred_data["estimated_wait_minutes"])
        if pred_data
        else float(apt.queue_entry.estimated_wait_minutes if apt.queue_entry else 0)
    )
    avg_dur = (
        float(pred_data.get("avg_time", 18.0))
        if pred_data
        else FeatureEngineeringService.get_dataset_avg_duration(apt.department, apt.appointment_type)
    )
    sched = _naive_dt(apt.scheduled_at) or datetime.now()
    est_start = (
        pred_data.get("predicted_consultation_start")
        if pred_data
        else (datetime.now(timezone.utc) + timedelta(minutes=wait_mins)).isoformat()
    )
    try:
        start_dt = datetime.fromisoformat(est_start.replace("Z", "+00:00"))
    except Exception:
        start_dt = datetime.now(timezone.utc) + timedelta(minutes=wait_mins)
    est_end = (start_dt + timedelta(minutes=avg_dur)).isoformat()

    return {
        "id": apt.id,
        "appointment_code": apt.appointment_code,
        "patient_id": apt.patient_id,
        "patient_name": apt.patient.full_name if apt.patient and apt.patient.full_name else "Patient",
        "patient_phone": apt.patient.user.mobile_number if apt.patient and apt.patient.user else None,
        "patient_age": apt.patient.age if apt.patient else None,
        "patient_gender": apt.patient.gender if apt.patient else None,
        "hospital_id": apt.hospital_id,
        "hospital_name": apt.hospital.name if apt.hospital else "Hospital",
        "doctor_id": apt.doctor_id,
        "slot_id": apt.slot_id,
        "department": apt.department,
        "appointment_type": apt.appointment_type,
        "status": apt.status,
        "status_label": _status_display(apt.status, apt),
        "priority_level": getattr(apt, "priority_level", "NORMAL") or "NORMAL",
        "is_emergency": bool(apt.is_emergency),
        "symptoms": apt.symptoms,
        "requirement": apt.requirement,
        "diagnosis": apt.diagnosis,
        "prescription": apt.prescription,
        "has_prescription": bool(apt.prescription),
        "consultation_instructions": getattr(apt, "consultation_instructions", None),
        "follow_up_date": getattr(apt, "follow_up_date", None),
        "scheduled_at": apt.scheduled_at.isoformat() if apt.scheduled_at else None,
        "scheduled_date": sched.strftime("%Y-%m-%d"),
        "scheduled_time": sched.strftime("%I:%M %p"),
        "slot_time_range": (
            f"{apt.slot.start_time} - {apt.slot.end_time}"
            if getattr(apt, "slot", None)
            else sched.strftime("%H:%M")
        ),
        "payment_mode": getattr(apt, "payment_mode", "PAY_AT_HOSPITAL") or "PAY_AT_HOSPITAL",
        "payment_status": getattr(apt, "payment_status", "PENDING") or "PENDING",
        "actual_arrival_time": apt.actual_arrival_time.isoformat() if apt.actual_arrival_time else None,
        "actual_consultation_start": apt.actual_consultation_start.isoformat() if apt.actual_consultation_start else None,
        "actual_consultation_end": apt.actual_consultation_end.isoformat() if apt.actual_consultation_end else None,
        "actual_wait_minutes": apt.actual_wait_minutes,
        "actual_duration_minutes": apt.actual_duration_minutes,
        "token": apt.queue_entry.token if apt.queue_entry else f"T-{apt.id + 100}",
        "queue_position": apt.queue_entry.queue_position if apt.queue_entry else 0,
        "estimated_wait_minutes": round(wait_mins, 1),
        "predicted_duration_minutes": round(avg_dur, 1),
        "predicted_start_time": est_start,
        "predicted_completion_time": est_end,
        "confidence_interval_low": pred_data.get("confidence_interval_low", 0) if pred_data else 0,
        "confidence_interval_high": pred_data.get("confidence_interval_high", 0) if pred_data else 0,
        "top_factors": pred_data.get("top_factors", []) if pred_data else [],
        "patients_ahead": pred_data.get("patients_ahead", 0) if pred_data else 0,
    }


# ==============================================================================
# MODULE 1 – COMPREHENSIVE DASHBOARD OVERVIEW
# ==============================================================================


@router.get("/dashboard")
def get_doctor_portal_dashboard(
    target_date: Optional[date] = None,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    today = target_date or datetime.now(timezone.utc).date()
    today_start = datetime.combine(today, time.min)
    today_end = datetime.combine(today, time.max)
    week_start = today_start - timedelta(days=6)
    month_start = today_start - timedelta(days=29)

    all_apts = (
        db.query(Appointment)
        .options(
            joinedload(Appointment.patient).joinedload(Patient.user),
            joinedload(Appointment.queue_entry),
            joinedload(Appointment.hospital),
        )
        .filter(Appointment.doctor_id == current_doctor.id)
        .order_by(Appointment.scheduled_at.desc())
        .all()
    )

    unique_patient_ids = {a.patient_id for a in all_apts if a.patient_id}
    todays_apts = [a for a in all_apts if a.scheduled_at and today_start <= _naive_dt(a.scheduled_at) <= today_end]
    upcoming_apts = [
        a for a in all_apts
        if a.scheduled_at and _naive_dt(a.scheduled_at) >= today_start
        and a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value)
    ]
    completed_apts = [a for a in all_apts if a.status == AppointmentStatus.COMPLETED.value]
    cancelled_apts = [a for a in all_apts if a.status == AppointmentStatus.CANCELLED.value]
    waiting_apts = [a for a in todays_apts if a.status in (AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value)]
    follow_up_apts = [
        a for a in all_apts
        if (a.appointment_type == "Follow-up" or getattr(a, "follow_up_date", None))
        and a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value, AppointmentStatus.COMPLETED.value)
    ]
    pending_prescriptions = [a for a in completed_apts if not a.prescription]

    # Emergency cases linked to doctor or hospital
    emergencies = (
        db.query(EmergencyCase)
        .filter(
            (EmergencyCase.assigned_doctor_id == current_doctor.id)
            | (EmergencyCase.hospital_id == current_doctor.hospital_id)
        )
        .order_by(EmergencyCase.created_at.desc())
        .all()
    )
    active_emergencies = [
        e for e in emergencies
        if e.arrival_status not in ("Discharged", "Completed", "Transferred")
    ]

    # Pending medical/lab reports recorded for doctor's patients
    pending_reports = (
        db.query(PatientClinicalRecord)
        .filter(
            PatientClinicalRecord.doctor_id == current_doctor.id,
            PatientClinicalRecord.record_type.in_(["LAB_REPORT", "DOCUMENT"]),
            PatientClinicalRecord.is_critical.is_(True),
        )
        .count()
    )

    # Actual waiting & duration averages + live prediction fallback
    actual_waits = [float(a.actual_wait_minutes) for a in all_apts if a.actual_wait_minutes is not None]
    queued_waits = [float(a.queue_entry.estimated_wait_minutes) for a in waiting_apts if a.queue_entry]
    avg_waiting_time = round(
        sum(actual_waits) / len(actual_waits)
        if actual_waits
        else (sum(queued_waits) / len(queued_waits) if queued_waits else 0.0),
        1,
    )
    actual_durs = [float(a.actual_duration_minutes) for a in completed_apts if a.actual_duration_minutes is not None]
    avg_consult_duration = round(
        sum(actual_durs) / len(actual_durs)
        if actual_durs
        else FeatureEngineeringService.get_dataset_avg_duration(department=current_doctor.specialization),
        1,
    )

    # Availability
    avail = db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id == current_doctor.id,
        DoctorAvailability.available_date == today,
    ).first()
    availability_info = {
        "status": avail.status if avail else "NOT_PUBLISHED",
        "start_time": avail.start_time if avail else "--:--",
        "end_time": avail.end_time if avail else "--:--",
        "consultation_minutes": avail.consultation_minutes if avail else 10,
        "max_workload": avail.max_workload if avail else 25,
        "is_available": avail.is_available if avail else False,
    }

    # Daily, Weekly, Monthly Stats
    def _bucket_stats(since_dt: datetime) -> Dict[str, Any]:
        subset = [a for a in all_apts if a.scheduled_at and _naive_dt(a.scheduled_at) >= since_dt]
        return {
            "total": len(subset),
            "completed": sum(1 for a in subset if a.status == AppointmentStatus.COMPLETED.value),
            "cancelled": sum(1 for a in subset if a.status == AppointmentStatus.CANCELLED.value),
            "no_show": sum(1 for a in subset if a.status == AppointmentStatus.NO_SHOW.value),
            "waiting_or_upcoming": sum(1 for a in subset if a.status in (AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value)),
        }

    daily_stats = _bucket_stats(today_start)
    weekly_stats = _bucket_stats(week_start)
    monthly_stats = _bucket_stats(month_start)

    # Recent patient activities from appointments + clinical records + emergencies
    recent_activities: List[Dict[str, Any]] = []
    for a in all_apts[:8]:
        pat_name = a.patient.full_name if a.patient and a.patient.full_name else "Patient"
        recent_activities.append({
            "id": f"apt-{a.id}",
            "type": "APPOINTMENT",
            "title": f"{pat_name} · {a.appointment_code}",
            "detail": f"{_status_display(a.status, a)} · {a.appointment_type} ({a.symptoms or a.department})",
            "status": a.status,
            "time": (_naive_dt(a.actual_consultation_end or a.actual_consultation_start or a.created_at) or datetime.now()).strftime("%d %b, %I:%M %p"),
        })
    for e in active_emergencies[:3]:
        recent_activities.append({
            "id": f"emg-{e.id}",
            "type": "EMERGENCY",
            "title": f"Emergency {e.case_id} · {e.patient_name}",
            "detail": f"{e.priority} · {e.arrival_status} · {e.patient_symptoms[:90]}",
            "status": e.arrival_status,
            "time": e.created_at.strftime("%d %b, %I:%M %p") if e.created_at else "Now",
        })

    # AI-Generated Daily Workload Summary (strictly grounded in live DB stats)
    max_wl = availability_info["max_workload"] or 25
    load_pct = min(100, int(round((len(todays_apts) / max(1, max_wl)) * 100)))
    workload_band = "Heavy" if load_pct >= 80 or len(active_emergencies) >= 2 else ("Moderate" if load_pct >= 45 else "Light")
    est_remaining_mins = int(round(len(waiting_apts) * avg_consult_duration))
    ai_summary = (
        f"{workload_band} clinical workload ({load_pct}% of {max_wl}-patient daily capacity). "
        f"You have {len(todays_apts)} scheduled patient(s) today with {len(waiting_apts)} currently waiting/upcoming "
        f"(~{est_remaining_mins} mins projected remaining queue time at {avg_consult_duration} min/consult). "
        f"{len(active_emergencies)} active emergency alert(s), {len(pending_prescriptions)} pending prescription(s), "
        f"and {len(follow_up_apts)} follow-up schedule(s) need attention."
    )

    doc_rating = FeedbackSentimentService.get_single_doctor_stats(db, current_doctor.id)
    unread_notifs = (
        db.query(Notification)
        .filter(Notification.user_id == current_doctor.user_id, Notification.is_read == 0)
        .count()
    )

    return {
        "doctor": {
            "id": current_doctor.id,
            "doctor_id": current_doctor.doctor_id,
            "full_name": current_doctor.full_name,
            "specialization": current_doctor.specialization,
            "hospital_id": current_doctor.hospital_id,
            "hospital_name": current_doctor.hospital.name if current_doctor.hospital else "Hospital",
            "rating": doc_rating["rating"],
            "review_count": doc_rating["review_count"],
        },
        "kpis": {
            "total_patients": len(unique_patient_ids),
            "todays_patients": len(todays_apts),
            "upcoming_appointments": len(upcoming_apts),
            "completed_appointments": len(completed_apts),
            "cancelled_appointments": len(cancelled_apts),
            "waiting_patients": len(waiting_apts),
            "emergency_cases": len(active_emergencies),
            "avg_waiting_time_minutes": avg_waiting_time,
            "avg_consultation_duration_minutes": avg_consult_duration,
            "pending_prescriptions": len(pending_prescriptions),
            "pending_medical_reports": pending_reports,
            "follow_up_appointments": len(follow_up_apts),
            "unread_notifications": unread_notifs,
        },
        "availability": availability_info,
        "period_stats": {
            "daily": daily_stats,
            "weekly": weekly_stats,
            "monthly": monthly_stats,
        },
        "recent_activities": recent_activities[:10],
        "todays_queue": [_serialize_doctor_appointment(a, db, include_ai=True) for a in sorted(todays_apts, key=lambda x: x.scheduled_at)],
        "ai_workload_summary": ai_summary,
        "workload_percent": load_pct,
        "workload_band": workload_band,
    }


# ==============================================================================
# MODULE 2 – AUTHORIZED PATIENT MANAGEMENT & HEALTH TIMELINE
# ==============================================================================


class ClinicalRecordCreateRequest(BaseModel):
    record_type: str = Field(..., pattern="^(MEDICAL_HISTORY|ALLERGY|VITAL_SIGNS|LAB_REPORT|DOCUMENT|CONSULTATION_NOTE|FOLLOW_UP)$")
    title: str = Field(..., min_length=2, max_length=200)
    summary: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    appointment_id: Optional[int] = None
    is_critical: bool = False


@router.get("/patients")
def list_authorized_patients(
    q: Optional[str] = Query(None),
    filter_status: Optional[str] = Query("ALL"),
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    """List ONLY patients associated with this doctor through appointments, emergencies, or clinical records."""
    apts = (
        db.query(Appointment)
        .options(joinedload(Appointment.patient).joinedload(Patient.user))
        .filter(Appointment.doctor_id == current_doctor.id)
        .order_by(Appointment.scheduled_at.desc())
        .all()
    )
    by_patient: Dict[int, Dict[str, Any]] = {}
    for a in apts:
        if not a.patient:
            continue
        pid = a.patient.id
        if pid not in by_patient:
            by_patient[pid] = {
                "patient_id": pid,
                "full_name": a.patient.full_name or f"Patient #{pid}",
                "mobile_number": a.patient.user.mobile_number if a.patient.user else None,
                "age": a.patient.age,
                "gender": a.patient.gender,
                "blood_group": a.patient.blood_group,
                "location": a.patient.location or a.patient.area,
                "total_visits": 0,
                "completed_visits": 0,
                "last_visit_date": a.scheduled_at.strftime("%d %b %Y") if a.scheduled_at else None,
                "last_diagnosis": a.diagnosis or a.symptoms,
                "latest_status": a.status,
                "has_allergy_alert": False,
                "has_follow_up": bool(getattr(a, "follow_up_date", None)),
            }
        entry = by_patient[pid]
        entry["total_visits"] += 1
        if a.status == AppointmentStatus.COMPLETED.value:
            entry["completed_visits"] += 1
        if not entry["last_diagnosis"] and (a.diagnosis or a.symptoms):
            entry["last_diagnosis"] = a.diagnosis or a.symptoms

    # Include emergency-assigned patients
    emgs = db.query(EmergencyCase).filter(EmergencyCase.assigned_doctor_id == current_doctor.id).all()
    for e in emgs:
        if e.patient_id and e.patient and e.patient_id not in by_patient:
            by_patient[e.patient_id] = {
                "patient_id": e.patient_id,
                "full_name": e.patient.full_name or e.patient_name,
                "mobile_number": e.patient_phone,
                "age": e.patient.age,
                "gender": e.patient.gender,
                "blood_group": e.patient.blood_group,
                "location": e.patient.location or e.location_address,
                "total_visits": 1,
                "completed_visits": 0,
                "last_visit_date": e.created_at.strftime("%d %b %Y") if e.created_at else "Recent",
                "last_diagnosis": e.patient_symptoms[:90],
                "latest_status": "EMERGENCY",
                "has_allergy_alert": bool(e.allergies),
                "has_follow_up": False,
            }

    if by_patient:
        allergy_pids = {
            r[0]
            for r in db.query(PatientClinicalRecord.patient_id)
            .filter(
                PatientClinicalRecord.patient_id.in_(list(by_patient.keys())),
                PatientClinicalRecord.record_type == "ALLERGY",
            )
            .all()
        }
        for pid in allergy_pids:
            if pid in by_patient:
                by_patient[pid]["has_allergy_alert"] = True

    results = list(by_patient.values())
    if q and q.strip():
        ql = q.strip().lower()
        results = [
            p for p in results
            if ql in (p["full_name"] or "").lower()
            or ql in (p["mobile_number"] or "").lower()
            or ql in (p["last_diagnosis"] or "").lower()
            or ql in (p["blood_group"] or "").lower()
        ]
    if filter_status and filter_status != "ALL":
        fs = filter_status.upper()
        if fs == "ALLERGY":
            results = [p for p in results if p["has_allergy_alert"]]
        elif fs == "FOLLOW_UP":
            results = [p for p in results if p["has_follow_up"]]
        elif fs == "COMPLETED":
            results = [p for p in results if p["completed_visits"] > 0]
        elif fs == "ACTIVE":
            results = [p for p in results if p["latest_status"] in ("CONFIRMED", "WAITING", "IN_CONSULTATION", "EMERGENCY")]

    return {"total": len(results), "patients": results}


@router.get("/patients/{patient_id}")
def get_authorized_patient_detail(
    patient_id: int,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    if not DoctorPortalService.doctor_can_access_patient(db, current_doctor, patient_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: this patient has no consultation or clinical assignment with your profile.",
        )

    pat = db.query(Patient).options(joinedload(Patient.user)).filter(Patient.id == patient_id).first()
    if not pat:
        raise HTTPException(status_code=404, detail="Patient record not found.")

    DoctorPortalService.log_doctor_event(
        db, current_doctor, "EHR_ACCESSED", f"Viewed clinical chart for Patient #{pat.id} ({pat.full_name or pat.id})"
    )
    db.commit()

    consultations = (
        db.query(Appointment)
        .options(joinedload(Appointment.hospital), joinedload(Appointment.queue_entry))
        .filter(Appointment.patient_id == patient_id, Appointment.doctor_id == current_doctor.id)
        .order_by(Appointment.scheduled_at.desc())
        .all()
    )

    records = (
        db.query(PatientClinicalRecord)
        .filter(PatientClinicalRecord.patient_id == patient_id)
        .order_by(PatientClinicalRecord.created_at.desc())
        .all()
    )

    # Extract prescriptions, diagnoses, medications, and timeline entries
    prescriptions: List[Dict[str, Any]] = []
    medications_history: List[Dict[str, Any]] = []
    diagnoses_history: List[Dict[str, Any]] = []
    follow_ups: List[Dict[str, Any]] = []
    timeline: List[Dict[str, Any]] = []

    for a in consultations:
        dt_str = a.scheduled_at.strftime("%d %b %Y, %I:%M %p") if a.scheduled_at else "Recent"
        if a.diagnosis:
            diagnoses_history.append({
                "appointment_id": a.id,
                "appointment_code": a.appointment_code,
                "diagnosis": a.diagnosis,
                "symptoms": a.symptoms,
                "date": dt_str,
                "status": a.status,
            })
        if getattr(a, "follow_up_date", None) or a.appointment_type == "Follow-up":
            follow_ups.append({
                "appointment_id": a.id,
                "appointment_code": a.appointment_code,
                "follow_up_date": getattr(a, "follow_up_date", None) or a.scheduled_at.strftime("%Y-%m-%d"),
                "notes": getattr(a, "consultation_instructions", None) or a.requirement,
                "status": a.status,
            })
        if a.prescription:
            try:
                rx = json.loads(a.prescription)
            except Exception:
                rx = {"diagnosis": a.diagnosis, "medications": []}
            prescriptions.append({
                "appointment_id": a.id,
                "appointment_code": a.appointment_code,
                "prescription_id": rx.get("prescription_id") or f"RX-{a.id:04d}",
                "date": rx.get("date") or dt_str,
                "diagnosis": rx.get("diagnosis") or a.diagnosis,
                "advice": rx.get("advice"),
                "follow_up": rx.get("follow_up"),
                "medications": rx.get("medications") or [],
                "raw_json": a.prescription,
            })
            for m in rx.get("medications") or []:
                if isinstance(m, dict):
                    medications_history.append({
                        "name": m.get("name"),
                        "dosage": m.get("dosage"),
                        "frequency": m.get("frequency"),
                        "duration": m.get("duration"),
                        "date": rx.get("date") or dt_str,
                        "diagnosis": rx.get("diagnosis") or a.diagnosis,
                    })
        timeline.append({
            "id": f"visit-{a.id}",
            "type": "CONSULTATION",
            "title": f"{a.appointment_type}: {a.diagnosis or a.symptoms or a.department}",
            "detail": f"Status: {_status_display(a.status, a)} · {a.hospital.name if a.hospital else 'Clinic'}",
            "timestamp": a.scheduled_at.isoformat() if a.scheduled_at else "",
            "date_label": dt_str,
        })

    grouped: Dict[str, List[Dict[str, Any]]] = {
        "MEDICAL_HISTORY": [],
        "ALLERGY": [],
        "VITAL_SIGNS": [],
        "LAB_REPORT": [],
        "DOCUMENT": [],
        "CONSULTATION_NOTE": [],
        "FOLLOW_UP": [],
    }
    for r in records:
        try:
            parsed_data = json.loads(r.data_json) if r.data_json else {}
        except Exception:
            parsed_data = {}
        item = {
            "id": r.id,
            "record_type": r.record_type,
            "title": r.title,
            "summary": r.summary,
            "data": parsed_data,
            "is_critical": r.is_critical,
            "appointment_id": r.appointment_id,
            "created_at": r.created_at.strftime("%d %b %Y, %I:%M %p") if r.created_at else "Recent",
        }
        grouped.setdefault(r.record_type, []).append(item)
        if r.record_type == "FOLLOW_UP":
            follow_ups.append({
                "record_id": r.id,
                "follow_up_date": parsed_data.get("follow_up_date") or item["created_at"],
                "notes": r.summary or r.title,
                "status": "SCHEDULED",
            })
        timeline.append({
            "id": f"rec-{r.id}",
            "type": r.record_type,
            "title": r.title,
            "detail": r.summary or json.dumps(parsed_data),
            "timestamp": r.created_at.isoformat() if r.created_at else "",
            "date_label": item["created_at"],
            "is_critical": r.is_critical,
        })

    timeline.sort(key=lambda t: t.get("timestamp", ""), reverse=True)

    return {
        "profile": {
            "id": pat.id,
            "full_name": pat.full_name or f"Patient #{pat.id}",
            "username": pat.user.username if pat.user else None,
            "mobile_number": pat.user.mobile_number if pat.user else None,
            "age": pat.age,
            "gender": pat.gender,
            "blood_group": pat.blood_group,
            "date_of_birth": pat.date_of_birth,
            "area": pat.area,
            "location": pat.location,
        },
        "consultations": [_serialize_doctor_appointment(a, db, include_ai=False) for a in consultations],
        "medical_history": grouped["MEDICAL_HISTORY"],
        "allergies": grouped["ALLERGY"],
        "vital_signs": grouped["VITAL_SIGNS"],
        "lab_reports": grouped["LAB_REPORT"],
        "documents": grouped["DOCUMENT"],
        "consultation_notes": grouped["CONSULTATION_NOTE"],
        "follow_ups": follow_ups,
        "diagnoses_history": diagnoses_history,
        "prescriptions": prescriptions,
        "medication_history": medications_history,
        "treatment_history": diagnoses_history,
        "health_timeline": timeline,
    }


@router.post("/patients/{patient_id}/records")
def add_patient_clinical_record(
    patient_id: int,
    payload: ClinicalRecordCreateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    if not DoctorPortalService.doctor_can_access_patient(db, current_doctor, patient_id):
        raise HTTPException(status_code=403, detail="Unauthorized to modify clinical records for this patient.")

    rec = PatientClinicalRecord(
        patient_id=patient_id,
        doctor_id=current_doctor.id,
        appointment_id=payload.appointment_id,
        record_type=payload.record_type,
        title=payload.title.strip(),
        summary=(payload.summary or "").strip() or None,
        data_json=json.dumps(payload.data or {}),
        is_critical=bool(payload.is_critical),
        created_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    DoctorPortalService.log_doctor_event(
        db, current_doctor, "CLINICAL_RECORD_ADDED", f"Added {payload.record_type} for Patient #{patient_id}: {rec.title}"
    )
    if payload.record_type in ("FOLLOW_UP", "CONSULTATION_NOTE", "LAB_REPORT"):
        DoctorPortalService.notify_patient(
            db,
            patient_id,
            title=f"New Clinical Update from Dr. {current_doctor.full_name}",
            message=f"{payload.record_type.replace('_', ' ').title()}: {rec.title}. {rec.summary or ''}".strip(),
            category="CLINICAL_RECORD",
            priority="HIGH" if payload.is_critical else "NORMAL",
        )
    db.commit()
    db.refresh(rec)
    return {"success": True, "id": rec.id, "message": f"{payload.record_type.replace('_', ' ').title()} saved."}


# ==============================================================================
# MODULE 3 – COMPLETE APPOINTMENT & QUEUE WORKFLOW
# ==============================================================================


class DoctorAppointmentActionRequest(BaseModel):
    action: str = Field(..., pattern="^(ACCEPT|REJECT|ARRIVED|WAITING|START|COMPLETE|CANCEL|NO_SHOW|SET_PRIORITY|ADD_INSTRUCTIONS)$")
    reason: Optional[str] = None
    priority_level: Optional[str] = None
    instructions: Optional[str] = None


class DoctorRescheduleRequest(BaseModel):
    target_date: date
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    reason: Optional[str] = None


class WalkInAppointmentRequest(BaseModel):
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None
    appointment_type: str = "General Consultation"
    symptoms: str = "Walk-in clinical consultation"
    priority_level: str = "NORMAL"
    is_emergency: bool = False


class FollowUpCreateRequest(BaseModel):
    patient_id: int
    source_appointment_id: Optional[int] = None
    target_date: date
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    notes: Optional[str] = None


@router.get("/appointments")
def list_doctor_appointments_portal(
    target_date: Optional[date] = None,
    status_filter: Optional[str] = Query("ALL"),
    search: Optional[str] = Query(None),
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Appointment)
        .options(
            joinedload(Appointment.patient).joinedload(Patient.user),
            joinedload(Appointment.queue_entry),
            joinedload(Appointment.hospital),
        )
        .filter(Appointment.doctor_id == current_doctor.id)
    )
    if target_date:
        start_dt = datetime.combine(target_date, time.min)
        end_dt = datetime.combine(target_date, time.max)
        query = query.filter(Appointment.scheduled_at >= start_dt, Appointment.scheduled_at <= end_dt)

    apts = query.order_by(Appointment.scheduled_at.asc()).all()
    serialized = [_serialize_doctor_appointment(a, db, include_ai=True) for a in apts]

    if status_filter and status_filter.upper() != "ALL":
        sf = status_filter.upper()
        if sf == "TODAY":
            t_str = datetime.now(timezone.utc).date().strftime("%Y-%m-%d")
            serialized = [s for s in serialized if s["scheduled_date"] == t_str]
        elif sf == "UPCOMING":
            t_str = datetime.now(timezone.utc).date().strftime("%Y-%m-%d")
            serialized = [s for s in serialized if s["scheduled_date"] >= t_str and s["status"] in ("CONFIRMED", "WAITING")]
        elif sf == "PENDING":
            serialized = [s for s in serialized if s["status_label"] == "Pending" or s["status"] == "CONFIRMED"]
        elif sf == "ARRIVED":
            serialized = [s for s in serialized if s["actual_arrival_time"] is not None and s["status"] == "WAITING"]
        elif sf == "EMERGENCY":
            serialized = [s for s in serialized if s["is_emergency"] or s["priority_level"] == "EMERGENCY"]
        else:
            serialized = [s for s in serialized if s["status"] == sf]

    if search and search.strip():
        ql = search.strip().lower()
        serialized = [
            s for s in serialized
            if ql in (s["patient_name"] or "").lower()
            or ql in (s["appointment_code"] or "").lower()
            or ql in (s["token"] or "").lower()
            or ql in (s["symptoms"] or "").lower()
        ]

    return {"total": len(serialized), "appointments": serialized}


@router.put("/appointments/{appointment_id}/action")
def perform_doctor_appointment_action(
    appointment_id: int,
    payload: DoctorAppointmentActionRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    apt = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.doctor_id == current_doctor.id,
    ).first()
    if not apt:
        raise HTTPException(status_code=404, detail="Appointment not found for this doctor.")

    act = payload.action.upper()
    now = datetime.now(timezone.utc)
    recalc_event: Optional[str] = None
    patient_notif_title = f"Appointment Update ({apt.appointment_code})"
    patient_notif_msg = ""

    if act == "ACCEPT":
        apt.status = AppointmentStatus.CONFIRMED.value
        if getattr(apt, "priority_level", None) == "PENDING_APPROVAL":
            apt.priority_level = "NORMAL"
        patient_notif_title = f"Appointment Accepted ({apt.appointment_code})"
        patient_notif_msg = f"Dr. {current_doctor.full_name} confirmed your consultation for {apt.scheduled_at.strftime('%d %b %Y %I:%M %p')}."
        db.add(AppointmentHistory(appointment_id=apt.id, status="CONFIRMED", note=payload.reason or "Accepted by doctor"))

    elif act in ("REJECT", "CANCEL"):
        reason_text = payload.reason or (
            "Doctor unavailable for this slot" if act == "REJECT" else "Schedule adjustment"
        )
        ok, msg, code, updated_apt = cancel_slot_and_appointment_atomically(
            db,
            appointment_id=apt.id,
            next_status=AppointmentStatus.CANCELLED.value,
            reason=reason_text,
            doctor_id=current_doctor.id,
            actor_user_id=current_doctor.user_id,
            actor_role="doctor",
            run_queue_events=True,
        )
        if not ok or updated_apt is None:
            raise HTTPException(status_code=code if code >= 400 else 400, detail=msg)
        return {"success": True, "action": act, "message": msg, "recalculated_count": 0}

    elif act in ("ARRIVED", "WAITING"):
        recalc_event = "PATIENT_CHECKED_IN"
        patient_notif_title = f"Checked In & Queued ({apt.appointment_code})"
        patient_notif_msg = f"You are checked in with Dr. {current_doctor.full_name}. Live queue countdown is active."

    elif act == "START":
        recalc_event = "CONSULTATION_STARTED"
        patient_notif_title = f"Consultation Started ({apt.appointment_code})"
        patient_notif_msg = f"Dr. {current_doctor.full_name} is ready for your consultation now."

    elif act == "COMPLETE":
        recalc_event = "CONSULTATION_COMPLETED"
        patient_notif_title = f"Consultation Completed ({apt.appointment_code})"
        patient_notif_msg = f"Your consultation with Dr. {current_doctor.full_name} is completed. View prescriptions and submit feedback."

    elif act == "NO_SHOW":
        recalc_event = "PATIENT_NO_SHOW"
        patient_notif_title = f"Marked No-Show ({apt.appointment_code})"
        patient_notif_msg = f"You were marked as missed for {apt.scheduled_at.strftime('%I:%M %p')}. Please rebook if care is still needed."

    elif act == "SET_PRIORITY":
        prio = (payload.priority_level or "URGENT").upper()
        apt.priority_level = prio
        if prio == "EMERGENCY":
            apt.is_emergency = True
            apt.emergency_severity = "URGENT"
        if apt.queue_entry and prio in ("URGENT", "PRIORITY", "EMERGENCY"):
            apt.queue_entry.queue_position = 1
        patient_notif_title = f"Queue Priority Updated ({apt.appointment_code})"
        patient_notif_msg = f"Your appointment priority was updated to {prio} by Dr. {current_doctor.full_name}."
        db.commit()
        res = QueueEventProcessor.process_event(
            db=db,
            event_type="EMERGENCY_PRIORITIZED" if prio == "EMERGENCY" else "SCHEDULE_UPDATED",
            doctor_id=current_doctor.id,
            appointment_id=apt.id,
            hospital_id=current_doctor.hospital_id,
        )
        DoctorPortalService.notify_patient(db, apt.patient_id, patient_notif_title, patient_notif_msg, category="APPOINTMENT_UPDATE", priority="HIGH", entity_type="Appointment", entity_id=apt.id)
        db.commit()
        return {"success": True, "action": act, "recalculated_count": res.get("recalculated_count", 0)}

    elif act == "ADD_INSTRUCTIONS":
        text = (payload.instructions or payload.reason or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Consultation instructions text cannot be empty.")
        apt.consultation_instructions = text
        db.add(AppointmentHistory(appointment_id=apt.id, status=apt.status, note=f"Doctor Instructions: {text}"))
        DoctorPortalService.notify_patient(
            db,
            apt.patient_id,
            title=f"Consultation Instructions from Dr. {current_doctor.full_name}",
            message=text,
            category="CONSULTATION_INSTRUCTIONS",
            priority="HIGH",
            entity_type="Appointment",
            entity_id=apt.id,
        )
        db.commit()
        return {"success": True, "message": "Consultation instructions saved and sent to patient."}

    db.commit()
    recalculated_count = 0
    if recalc_event:
        res = QueueEventProcessor.process_event(
            db=db,
            event_type=recalc_event,
            doctor_id=current_doctor.id,
            appointment_id=apt.id,
            hospital_id=current_doctor.hospital_id,
            payload={"reason": payload.reason},
            event_time=now,
        )
        recalculated_count = res.get("recalculated_count", 0)
        DoctorPortalService.notify_affected_waiting_patients(
            db, current_doctor, f"Queue updated ({act.replace('_', ' ').lower()})", res.get("predictions", {})
        )

    if patient_notif_msg:
        DoctorPortalService.notify_patient(
            db, apt.patient_id, patient_notif_title, patient_notif_msg, category="APPOINTMENT_UPDATE", priority="HIGH", entity_type="Appointment", entity_id=apt.id
        )
    db.commit()
    return {"success": True, "action": act, "message": f"Appointment updated ({act}).", "recalculated_count": recalculated_count}


@router.put("/appointments/{appointment_id}/reschedule")
def doctor_reschedule_appointment(
    appointment_id: int,
    payload: DoctorRescheduleRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    apt = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.doctor_id == current_doctor.id,
    ).first()
    if not apt:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    hh, mm = map(int, payload.start_time.split(":"))
    new_start = datetime.combine(payload.target_date, time(hh, mm))
    duration = int(apt.actual_duration_minutes or 20)
    new_end = new_start + timedelta(minutes=duration)

    # Duplicate booking prevention for same patient + overlapping time
    overlap = db.query(Appointment).filter(
        Appointment.id != apt.id,
        Appointment.patient_id == apt.patient_id,
        Appointment.status.in_([AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value]),
        Appointment.scheduled_at == new_start,
    ).first()
    if overlap:
        raise HTTPException(status_code=409, detail="Patient already has another appointment at that exact time.")

    matching_slot = db.query(AppointmentSlot).filter(
        AppointmentSlot.doctor_id == current_doctor.id,
        AppointmentSlot.slot_date == payload.target_date,
        AppointmentSlot.start_time == payload.start_time,
    ).first()
    if matching_slot:
        ok, msg, code, _ = reschedule_slot_and_appointment_atomically(
            db,
            appointment_id=apt.id,
            new_slot_id=matching_slot.id,
            reason=payload.reason,
            doctor_id=current_doctor.id,
            actor_user_id=current_doctor.user_id,
            actor_role="doctor",
            run_queue_events=True,
        )
        if not ok:
            raise HTTPException(status_code=code if code >= 400 else 409, detail=msg)
        return {"success": True, "message": "Appointment rescheduled and patient notified."}

    if apt.slot_id is not None:
        _release_slot_atomically(db, slot_id=apt.slot_id)

    apt.scheduled_at = new_start
    apt.scheduled_end = new_end
    apt.status = AppointmentStatus.CONFIRMED.value
    db.add(AppointmentHistory(
        appointment_id=apt.id,
        status="RESCHEDULED",
        note=f"Rescheduled to {new_start.strftime('%d %b %Y %I:%M %p')}. {payload.reason or ''}".strip(),
    ))
    DoctorPortalService.notify_patient(
        db,
        apt.patient_id,
        title=f"Appointment Rescheduled ({apt.appointment_code})",
        message=(
            f"Dr. {current_doctor.full_name} rescheduled your appointment to "
            f"{new_start.strftime('%d %b %Y at %I:%M %p')}. {payload.reason or ''}"
        ).strip(),
        category="APPOINTMENT_RESCHEDULED",
        priority="HIGH",
        entity_type="Appointment",
        entity_id=apt.id,
    )
    db.commit()
    QueueEventProcessor.process_event(
        db=db,
        event_type="SCHEDULE_UPDATED",
        doctor_id=current_doctor.id,
        appointment_id=apt.id,
        hospital_id=current_doctor.hospital_id,
    )
    return {"success": True, "message": "Appointment rescheduled and patient notified."}


@router.post("/appointments/walk-in")
def create_walkin_appointment(
    payload: WalkInAppointmentRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    patient: Optional[Patient] = None
    if payload.patient_id:
        patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    elif payload.patient_phone:
        clean_phone = payload.patient_phone.strip()
        u = db.query(User).filter(User.mobile_number == clean_phone).first()
        if u and u.patient_profile:
            patient = u.patient_profile
        else:
            walk_user = User(
                username=f"walkin_{uuid.uuid4().hex[:6]}",
                password_hash=hash_password(uuid.uuid4().hex),
                role="patient",
                mobile_number=clean_phone,
                is_active=True,
            )
            db.add(walk_user)
            db.flush()
            patient = Patient(
                user_id=walk_user.id,
                full_name=(payload.patient_name or "Walk-In Patient").strip(),
            )
            db.add(patient)
            db.flush()

    if not patient:
        raise HTTPException(status_code=400, detail="Provide an existing Patient ID or Walk-in Patient Name & Phone.")

    # Duplicate active check within same day
    day_start = datetime.combine(now.date(), time.min)
    day_end = datetime.combine(now.date(), time.max)
    dup = db.query(Appointment).filter(
        Appointment.patient_id == patient.id,
        Appointment.doctor_id == current_doctor.id,
        Appointment.scheduled_at >= day_start,
        Appointment.scheduled_at <= day_end,
        Appointment.status.in_([AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value]),
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail=f"Duplicate booking prevented: {patient.full_name or 'Patient'} already has active appointment {dup.appointment_code} today.")

    apt_code = f"WLK-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    apt = Appointment(
        appointment_code=apt_code,
        patient_id=patient.id,
        hospital_id=current_doctor.hospital_id,
        doctor_id=current_doctor.id,
        department=current_doctor.specialization or "General Medicine",
        appointment_type=payload.appointment_type,
        symptoms=payload.symptoms,
        requirement=payload.symptoms,
        status=AppointmentStatus.WAITING.value,
        scheduled_at=now,
        scheduled_end=now + timedelta(minutes=20),
        actual_arrival_time=now,
        is_emergency=payload.is_emergency,
        priority_level="EMERGENCY" if payload.is_emergency else payload.priority_level,
        created_at=now,
    )
    db.add(apt)
    db.flush()
    QueueManager.assign_queue_position(db, apt)
    db.add(AppointmentHistory(appointment_id=apt.id, status="WAITING", note="Added via Doctor Portal Walk-In Desk"))
    db.commit()

    QueueEventProcessor.process_event(
        db=db,
        event_type="EMERGENCY_ADDED" if payload.is_emergency else "PATIENT_CHECKED_IN",
        doctor_id=current_doctor.id,
        appointment_id=apt.id,
        hospital_id=current_doctor.hospital_id,
        event_time=now,
    )
    db.refresh(apt)
    return {"success": True, "message": f"Walk-in patient checked into queue ({apt_code}).", "appointment": _serialize_doctor_appointment(apt, db, include_ai=True)}


@router.post("/appointments/follow-up")
def schedule_followup_appointment(
    payload: FollowUpCreateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    pat = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not pat:
        raise HTTPException(status_code=404, detail="Patient not found.")

    hh, mm = map(int, payload.start_time.split(":"))
    sched_dt = datetime.combine(payload.target_date, time(hh, mm))
    dup = db.query(Appointment).filter(
        Appointment.patient_id == pat.id,
        Appointment.doctor_id == current_doctor.id,
        Appointment.scheduled_at == sched_dt,
        Appointment.status.in_([AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value]),
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail="Patient already has an appointment scheduled at that date and time.")

    apt_code = f"FUP-{payload.target_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    apt = Appointment(
        appointment_code=apt_code,
        patient_id=pat.id,
        hospital_id=current_doctor.hospital_id,
        doctor_id=current_doctor.id,
        department=current_doctor.specialization or "General Medicine",
        appointment_type="Follow-up",
        symptoms=payload.notes or "Scheduled post-consultation follow-up",
        requirement=payload.notes or "Scheduled follow-up visit",
        consultation_instructions=payload.notes,
        follow_up_date=payload.target_date.isoformat(),
        status=AppointmentStatus.CONFIRMED.value,
        scheduled_at=sched_dt,
        scheduled_end=sched_dt + timedelta(minutes=15),
        created_at=datetime.now(timezone.utc),
    )
    db.add(apt)
    db.flush()
    QueueManager.assign_queue_position(db, apt)

    if payload.source_appointment_id:
        src = db.query(Appointment).filter(Appointment.id == payload.source_appointment_id, Appointment.doctor_id == current_doctor.id).first()
        if src:
            src.follow_up_date = payload.target_date.isoformat()

    db.add(PatientClinicalRecord(
        patient_id=pat.id,
        doctor_id=current_doctor.id,
        appointment_id=apt.id,
        record_type="FOLLOW_UP",
        title=f"Follow-Up Scheduled ({payload.target_date.isoformat()} {payload.start_time})",
        summary=payload.notes or "Follow-up consultation scheduled by doctor.",
        data_json=json.dumps({"follow_up_date": payload.target_date.isoformat(), "start_time": payload.start_time}),
    ))
    DoctorPortalService.notify_patient(
        db,
        pat.id,
        title=f"Follow-Up Scheduled ({apt_code})",
        message=f"Dr. {current_doctor.full_name} scheduled your follow-up visit for {sched_dt.strftime('%d %b %Y at %I:%M %p')}. {payload.notes or ''}".strip(),
        category="FOLLOW_UP_REMINDER",
        priority="HIGH",
        entity_type="Appointment",
        entity_id=apt.id,
    )
    db.commit()
    return {"success": True, "message": f"Follow-up scheduled for {sched_dt.strftime('%d %b %Y %I:%M %p')}.", "appointment_code": apt_code}


# ==============================================================================
# MODULE 4 – AVAILABILITY & SCHEDULE CALENDAR + HOLIDAYS
# ==============================================================================


class HolidayCreateRequest(BaseModel):
    holiday_date: date
    title: str = Field(..., min_length=2, max_length=160)
    notes: Optional[str] = None


@router.get("/schedule/calendar")
def get_doctor_schedule_calendar(
    start_date: Optional[date] = None,
    days: int = Query(30, ge=7, le=45),
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    base_date = start_date or datetime.now(timezone.utc).date()
    end_date = base_date + timedelta(days=days - 1)

    avail_rows = db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id == current_doctor.id,
        DoctorAvailability.available_date >= base_date,
        DoctorAvailability.available_date <= end_date,
    ).all()
    avail_map = {a.available_date: a for a in avail_rows}

    slot_rows = db.query(AppointmentSlot).filter(
        AppointmentSlot.doctor_id == current_doctor.id,
        AppointmentSlot.slot_date >= base_date,
        AppointmentSlot.slot_date <= end_date,
    ).order_by(AppointmentSlot.starts_at.asc()).all()
    slots_by_date: Dict[date, List[Dict[str, Any]]] = {}
    for s in slot_rows:
        slots_by_date.setdefault(s.slot_date, []).append({
            "id": s.id,
            "start_time": s.start_time,
            "end_time": s.end_time,
            "duration_minutes": s.duration_minutes,
            "capacity": s.capacity,
            "booked_count": s.booked_count,
            "status": s.status,
        })

    holidays = db.query(DoctorHoliday).filter(
        DoctorHoliday.doctor_id == current_doctor.id,
        DoctorHoliday.holiday_date >= base_date,
    ).order_by(DoctorHoliday.holiday_date.asc()).all()
    holiday_map = {h.holiday_date: h for h in holidays}

    leaves = db.query(DoctorLeave).filter(DoctorLeave.doctor_id == current_doctor.id).order_by(DoctorLeave.start_date.desc()).all()
    breaks = db.query(DoctorBreak).filter(DoctorBreak.doctor_id == current_doctor.id).all()
    unique_breaks = list({(b.start_time, b.end_time, b.label): {"id": b.id, "start_time": b.start_time, "end_time": b.end_time, "label": b.label} for b in breaks}.values())

    calendar_days = []
    for i in range(days):
        d = base_date + timedelta(days=i)
        av = avail_map.get(d)
        hol = holiday_map.get(d)
        day_slots = slots_by_date.get(d, [])
        calendar_days.append({
            "date": d.isoformat(),
            "day_of_week": d.strftime("%A"),
            "status": "HOLIDAY" if hol else (av.status if av else "NOT_PUBLISHED"),
            "holiday_title": hol.title if hol else None,
            "start_time": av.start_time if av else "",
            "end_time": av.end_time if av else "",
            "consultation_minutes": av.consultation_minutes if av else 10,
            "max_workload": av.max_workload if av else 25,
            "total_slots": len(day_slots),
            "booked_slots": sum(1 for s in day_slots if s["status"] == SlotStatus.BOOKED.value),
            "available_slots": sum(1 for s in day_slots if s["status"] == SlotStatus.AVAILABLE.value),
            "slots": day_slots,
        })

    return {
        "hospital_name": current_doctor.hospital.name if current_doctor.hospital else "Hospital",
        "max_patients_per_slot": getattr(current_doctor, "max_patients_per_slot", 1) or 1,
        "breaks": unique_breaks,
        "holidays": [{"id": h.id, "holiday_date": h.holiday_date.isoformat(), "title": h.title, "notes": h.notes} for h in holidays],
        "leaves": [{"id": l.id, "start_date": l.start_date.isoformat(), "end_date": l.end_date.isoformat(), "reason": l.reason, "status": l.status} for l in leaves],
        "calendar_days": calendar_days,
    }


@router.post("/schedule/holidays")
def add_doctor_holiday(
    payload: HolidayCreateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    hol = DoctorHoliday(
        doctor_id=current_doctor.id,
        hospital_id=current_doctor.hospital_id,
        holiday_date=payload.holiday_date,
        title=payload.title.strip(),
        notes=payload.notes,
        created_at=datetime.now(timezone.utc),
    )
    db.add(hol)

    av = db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id == current_doctor.id,
        DoctorAvailability.available_date == payload.holiday_date,
    ).first()
    if av:
        av.status = DoctorStatus.ON_LEAVE.value
        av.is_available = False

    # Notify patients with bookings on that holiday
    day_start = datetime.combine(payload.holiday_date, time.min)
    day_end = datetime.combine(payload.holiday_date, time.max)
    affected = db.query(Appointment).filter(
        Appointment.doctor_id == current_doctor.id,
        Appointment.scheduled_at >= day_start,
        Appointment.scheduled_at <= day_end,
        Appointment.status.in_([AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value]),
    ).all()
    for a in affected:
        DoctorPortalService.notify_patient(
            db,
            a.patient_id,
            title=f"Schedule Holiday Notice ({a.appointment_code})",
            message=f"Dr. {current_doctor.full_name} marked {payload.holiday_date.isoformat()} as a holiday ({hol.title}). Please reschedule your slot.",
            category="SCHEDULE_CHANGE",
            priority="HIGH",
        )
    db.commit()
    return {"success": True, "id": hol.id, "conflicts_notified": len(affected)}


@router.delete("/schedule/holidays/{holiday_id}")
def delete_doctor_holiday(
    holiday_id: int,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    hol = db.query(DoctorHoliday).filter(DoctorHoliday.id == holiday_id, DoctorHoliday.doctor_id == current_doctor.id).first()
    if not hol:
        raise HTTPException(status_code=404, detail="Holiday entry not found.")
    db.delete(hol)
    db.commit()
    return {"success": True, "message": "Holiday removed."}


# ==============================================================================
# MODULE 5 – INTEGRATED AI WAITING-TIME PREDICTION (USES EXISTING TRAINED MODEL)
# ==============================================================================


@router.get("/ai/waiting-time")
def get_doctor_ai_waiting_time_suite(
    preferred_model: str = Query("HYBRID_ENSEMBLE"),
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    """
    Integrates the existing trained ML/DL waiting-time models (HybridWaitingTimeEngine)
    READ-ONLY without modifying saved weights. Returns individual patient predictions,
    workload metrics, emergency impact analysis, history, and actual-vs-predicted comparison.
    """
    active_apts = (
        db.query(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.queue_entry))
        .filter(
            Appointment.doctor_id == current_doctor.id,
            Appointment.status.in_([
                AppointmentStatus.CONFIRMED.value,
                AppointmentStatus.WAITING.value,
                AppointmentStatus.IN_CONSULTATION.value,
            ]),
        )
        .order_by(Appointment.scheduled_at.asc())
        .all()
    )

    patient_predictions = []
    for apt in active_apts:
        pred = HybridWaitingTimeEngine.predict(db, apt.id, preferred_model=preferred_model, persist_prediction=False)
        wait_m = float(pred.get("estimated_wait_minutes", 0))
        dur_m = float(pred.get("avg_time", 18.0))
        start_iso = pred.get("predicted_consultation_start") or datetime.now(timezone.utc).isoformat()
        try:
            start_dt = datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
        except Exception:
            start_dt = datetime.now(timezone.utc) + timedelta(minutes=wait_m)
        comp_iso = (start_dt + timedelta(minutes=dur_m)).isoformat()

        patient_predictions.append({
            "appointment_id": apt.id,
            "appointment_code": apt.appointment_code,
            "patient_name": apt.patient.full_name if apt.patient and apt.patient.full_name else "Patient",
            "token": apt.queue_entry.token if apt.queue_entry else f"T-{apt.id + 100}",
            "status": apt.status,
            "priority_level": getattr(apt, "priority_level", "NORMAL") or "NORMAL",
            "scheduled_at": apt.scheduled_at.isoformat() if apt.scheduled_at else None,
            "predicted_wait_minutes": wait_m,
            "predicted_duration_minutes": dur_m,
            "expected_start_time": start_iso,
            "expected_completion_time": comp_iso,
            "confidence_interval_low": pred.get("confidence_interval_low", 0),
            "confidence_interval_high": pred.get("confidence_interval_high", 0),
            "patients_ahead": pred.get("patients_ahead", 0),
            "model_type": pred.get("model_type"),
            "model_version": pred.get("model_version"),
            "top_factors": pred.get("top_factors", []),
        })

    # Active emergencies impacting queue
    active_emgs = db.query(EmergencyCase).filter(
        (EmergencyCase.assigned_doctor_id == current_doctor.id) | (EmergencyCase.hospital_id == current_doctor.hospital_id),
        EmergencyCase.arrival_status.in_(["Incoming", "Arrived", "Triaged", "New", "Under Triage", "Assigned", "Under Treatment"]),
    ).count()

    avg_wait = round(sum(p["predicted_wait_minutes"] for p in patient_predictions) / len(patient_predictions), 1) if patient_predictions else 0.0
    max_wait = max([p["predicted_wait_minutes"] for p in patient_predictions], default=0.0)

    # Prediction history & Actual vs Predicted comparison
    history_rows = (
        db.query(WaitingTimePrediction)
        .filter(WaitingTimePrediction.doctor_id == current_doctor.id)
        .order_by(WaitingTimePrediction.created_at.desc())
        .limit(20)
        .all()
    )
    actual_rows = (
        db.query(WaitingTimeActual)
        .filter(WaitingTimeActual.doctor_id == current_doctor.id)
        .order_by(WaitingTimeActual.actual_consultation_start.desc())
        .limit(25)
        .all()
    )

    pred_by_id = {p.id: p for p in db.query(WaitingTimePrediction).filter(WaitingTimePrediction.doctor_id == current_doctor.id).all()}
    comparisons = []
    abs_errors = []
    for a in actual_rows:
        p = pred_by_id.get(a.prediction_id) if a.prediction_id else None
        pred_val = round(float(p.predicted_wait_minutes), 1) if p else (
            round(float(a.actual_wait_minutes - a.prediction_error), 1) if a.prediction_error is not None else None
        )
        err_val = round(abs(float(a.prediction_error)), 1) if a.prediction_error is not None else None
        if err_val is not None:
            abs_errors.append(err_val)
        comparisons.append({
            "appointment_id": a.appointment_id,
            "scheduled_time": a.scheduled_time.strftime("%d %b, %I:%M %p") if a.scheduled_time else "—",
            "actual_start": a.actual_consultation_start.strftime("%I:%M %p") if a.actual_consultation_start else "—",
            "predicted_wait": pred_val,
            "actual_wait": round(float(a.actual_wait_minutes), 1),
            "absolute_error": err_val,
            "actual_duration": round(float(a.actual_consultation_duration or 0), 1),
        })

    registry = db.query(MLModelRegistry).all()

    return {
        "preferred_model": preferred_model,
        "queue_count": len(patient_predictions),
        "avg_predicted_wait": avg_wait,
        "max_predicted_wait": max_wait,
        "active_emergency_count": active_emgs,
        "emergency_impact_estimated_delay_mins": active_emgs * 15,
        "live_mae_minutes": round(sum(abs_errors) / len(abs_errors), 2) if abs_errors else None,
        "patient_predictions": patient_predictions,
        "prediction_history": [
            {
                "id": h.id,
                "appointment_id": h.appointment_id,
                "predicted_wait_minutes": round(float(h.predicted_wait_minutes), 1),
                "model_type": h.model_type,
                "model_version": h.model_version,
                "ci_low": h.confidence_interval_low,
                "ci_high": h.confidence_interval_high,
                "created_at": h.created_at.strftime("%d %b, %I:%M %p") if h.created_at else "",
            }
            for h in history_rows
        ],
        "actual_vs_predicted": comparisons,
        "registered_models": [
            {"model_name": m.model_name, "version": m.version, "mae": m.mae, "rmse": m.rmse, "r2": m.r2, "is_active": m.is_active}
            for m in registry
        ],
    }


@router.post("/ai/recalculate")
def recalculate_doctor_queue_predictions(
    reason: str = "Doctor triggered dynamic AI queue recalculation",
    notify_patients: bool = True,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    res = QueueEventProcessor.process_event(
        db=db,
        event_type="SCHEDULE_UPDATED",
        doctor_id=current_doctor.id,
        hospital_id=current_doctor.hospital_id,
        payload={"reason": reason},
    )
    notified = 0
    if notify_patients:
        notified = DoctorPortalService.notify_affected_waiting_patients(
            db, current_doctor, reason, res.get("predictions", {})
        )
        db.commit()
    return {
        "success": True,
        "recalculated_count": res.get("recalculated_count", 0),
        "patients_notified": notified,
        "message": f"Recalculated {res.get('recalculated_count', 0)} waiting time(s) using trained AI ensemble.",
    }


# ==============================================================================
# MODULE 6 – EMERGENCY MANAGEMENT + AI QUEUE SYNC
# ==============================================================================


class EmergencyIntakeRequest(BaseModel):
    patient_name: str = Field(..., min_length=2, max_length=150)
    patient_phone: str = Field(..., min_length=5, max_length=30)
    patient_symptoms: str = Field(..., min_length=2)
    priority: str = "CRITICAL"
    vital_signs: Optional[Dict[str, str]] = None
    medical_history: Optional[str] = None
    allergies: Optional[str] = None
    triage_assessment: Optional[str] = None
    specialist_coordination: Optional[str] = None
    recalculate_queue: bool = True


class EmergencyTriageUpdateRequest(BaseModel):
    arrival_status: str = Field(..., pattern="^(REQUESTED|ACKNOWLEDGED|UNDER_ASSESSMENT|ACCEPTED|IN_TREATMENT|TRANSFERRED|COMPLETED|CANCELLED|New|Under Triage|Assigned|Under Treatment|Stabilized|Transferred|Completed|Incoming|Arrived|Triaged|Admitted|Discharged)$")
    priority: Optional[str] = None
    vital_signs: Optional[Dict[str, str]] = None
    medical_history: Optional[str] = None
    allergies: Optional[str] = None
    triage_assessment: Optional[str] = None
    specialist_coordination: Optional[str] = None
    resolution_notes: Optional[str] = None
    recalculate_queue: bool = True


class DoctorEmergencyActionRequest(BaseModel):
    action: str = Field(..., pattern="^(ACKNOWLEDGE|ACCEPT|DECLINE|ASSESS|IN_TREATMENT|TRANSFER|COMPLETE)$")
    reason: Optional[str] = None
    target_doctor_id: Optional[int] = None
    triage_assessment: Optional[str] = None
    specialist_coordination: Optional[str] = None
    transfer_notes: Optional[str] = None
    resolution_notes: Optional[str] = None
    priority: Optional[str] = None
    recalculate_queue: bool = True


class DoctorUrgentReviewRequest(BaseModel):
    approve: bool
    assigned_slot_id: Optional[int] = None
    review_note: Optional[str] = None


@router.get("/emergencies/hospital-doctors")
def list_same_hospital_doctors_for_emergency(
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    """Returns ONLY doctors belonging to the SAME hospital as the current doctor (excluding self)."""
    if not current_doctor.hospital_id:
        return {"hospital_id": None, "hospital_name": None, "doctors": []}

    docs = (
        db.query(Doctor)
        .filter(
            Doctor.hospital_id == current_doctor.hospital_id,
            Doctor.id != current_doctor.id,
            Doctor.active.is_(True),
        )
        .order_by(Doctor.specialization.asc(), Doctor.full_name.asc())
        .all()
    )
    hosp = current_doctor.hospital
    return {
        "hospital_id": current_doctor.hospital_id,
        "hospital_name": hosp.name if hosp else "Current Hospital",
        "doctors": [
            {
                "id": d.id,
                "full_name": d.full_name,
                "specialization": d.specialization or "General Medicine",
                "qualification": d.qualification or "",
                "status": d.status or "ACTIVE",
                "is_available": (d.status or "ACTIVE").upper() in ("ACTIVE", "AVAILABLE", "ONLINE"),
                "experience_years": d.experience_years or 0,
            }
            for d in docs
        ],
    }


@router.get("/emergencies")
def list_doctor_emergencies(
    include_history: bool = True,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    from app.services.emergency_service import EmergencyService
    from app.models.receptionist_emergency import EmergencyStatusHistory

    query = db.query(EmergencyCase).options(joinedload(EmergencyCase.hospital), joinedload(EmergencyCase.assigned_doctor))
    if current_doctor.hospital_id:
        query = query.filter(
            (EmergencyCase.assigned_doctor_id == current_doctor.id)
            | (EmergencyCase.hospital_id == current_doctor.hospital_id)
        )
    else:
        query = query.filter(EmergencyCase.assigned_doctor_id == current_doctor.id)

    cases = query.order_by(EmergencyCase.created_at.desc()).all()
    if not include_history:
        cases = [c for c in cases if c.arrival_status not in ("Completed", "COMPLETED", "CANCELLED", "Discharged", "Transferred", "TRANSFERRED")]

    hosp = current_doctor.hospital
    same_hosp_count = 0
    if current_doctor.hospital_id:
        same_hosp_count = (
            db.query(Doctor)
            .filter(
                Doctor.hospital_id == current_doctor.hospital_id,
                Doctor.id != current_doctor.id,
                Doctor.active.is_(True),
            )
            .count()
        )

    resources = {
        "hospital_id": hosp.id if hosp else None,
        "hospital_name": hosp.name if hosp else "Partner Hospital",
        "emergency_available": bool(hosp.emergency_available) if hosp else True,
        "icu_available": bool(hosp.icu_available) if hosp else True,
        "ambulance_available": bool(hosp.ambulance_available) if hosp else True,
        "blood_bank_available": bool(hosp.blood_bank_available) if hosp else True,
        "total_beds": hosp.total_beds if hosp else 150,
        "emergency_phone": hosp.emergency_phone if hosp else "108",
        "same_hospital_doctors_count": same_hosp_count,
    }

    items = []
    for ec in cases:
        ser = EmergencyService.serialize_emergency(db, ec, include_clinical=True)
        ser["created_at"] = ec.created_at.strftime("%d %b %Y, %I:%M %p") if ec.created_at else ""
        ser["assigned_doctor_id"] = ec.assigned_doctor_id
        ser["assigned_doctor_name"] = ec.assigned_doctor.full_name if ec.assigned_doctor else None

        # Detect whether the CURRENT doctor previously declined or transferred this case out
        my_hist = (
            db.query(EmergencyStatusHistory)
            .filter(
                EmergencyStatusHistory.emergency_case_id == ec.id,
                EmergencyStatusHistory.changed_by_user_id == current_doctor.user_id,
            )
            .order_by(EmergencyStatusHistory.created_at.desc())
            .all()
        )
        declined_by_me = False
        my_decline_reason = None
        transferred_by_me = False
        my_transfer_note = None
        for h in my_hist:
            h_status = (h.status or "").upper()
            h_note = h.note or ""
            if h_status == "DECLINED_BY_DOCTOR" or "declined direct assignment" in h_note.lower():
                if ec.assigned_doctor_id != current_doctor.id:
                    declined_by_me = True
                    if not my_decline_reason:
                        my_decline_reason = h_note.split(":", 1)[-1].strip() if ":" in h_note else h_note
            if h_status == "TRANSFERRED_TO_DOCTOR" and ec.assigned_doctor_id != current_doctor.id:
                transferred_by_me = True
                if not my_transfer_note:
                    my_transfer_note = h_note

        ser["declined_by_current_doctor"] = declined_by_me
        ser["my_decline_reason"] = my_decline_reason
        ser["transferred_out_by_current_doctor"] = transferred_by_me
        ser["my_transfer_note"] = my_transfer_note
        items.append(ser)

    return {"hospital_resources": resources, "emergencies": items}


@router.post("/emergencies/{emergency_id}/action")
def perform_doctor_emergency_action(
    emergency_id: int,
    payload: DoctorEmergencyActionRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    from app.services.emergency_service import EmergencyService
    from app.models.receptionist_emergency import EmergencyStatusHistory

    ec = db.query(EmergencyCase).filter(EmergencyCase.id == emergency_id).first()
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency case not found.")
    if ec.hospital_id != current_doctor.hospital_id and ec.assigned_doctor_id != current_doctor.id:
        raise HTTPException(status_code=403, detail="Unauthorized to act on this emergency case.")

    act = payload.action.upper()
    if act == "DECLINE":
        if not payload.reason or len(payload.reason.strip()) < 3:
            raise HTTPException(status_code=422, detail="Please provide a clinical reason (at least 3 characters) when declining responsibility.")
        now = datetime.now(timezone.utc)
        reason_clean = payload.reason.strip()
        prev_status = ec.arrival_status
        ec.decline_reason = reason_clean
        if ec.assigned_doctor_id == current_doctor.id:
            ec.assigned_doctor_id = None
        ec.updated_at = now
        db.add(EmergencyStatusHistory(
            emergency_case_id=ec.id,
            status="DECLINED_BY_DOCTOR",
            previous_status=prev_status,
            changed_by_user_id=current_doctor.user_id,
            changed_by_role="doctor",
            note=f"Dr. {current_doctor.full_name} declined direct assignment: {reason_clean}",
            created_at=now,
        ))
        # Notify other active doctors in the SAME hospital to take ownership
        other_docs = (
            db.query(Doctor)
            .filter(
                Doctor.hospital_id == ec.hospital_id,
                Doctor.id != current_doctor.id,
                Doctor.active.is_(True),
            )
            .all()
        )
        for od in other_docs[:8]:
            if od.user_id:
                db.add(Notification(
                    user_id=od.user_id,
                    title=f"Emergency Reassignment Needed ({ec.case_id})",
                    message=f"Dr. {current_doctor.full_name} declined {ec.case_id}: {reason_clean}",
                    category="EMERGENCY_ALERT",
                    priority="CRITICAL",
                    related_entity_type="EmergencyCase",
                    related_entity_id=ec.id,
                ))
        DoctorPortalService.log_doctor_event(
            db, current_doctor, "EMERGENCY_DECLINED", f"Declined emergency {ec.case_id}: {reason_clean}"
        )
        db.commit()
        return {
            "success": True,
            "case_id": ec.case_id,
            "status": ec.arrival_status,
            "declined_by_current_doctor": True,
            "decline_reason": reason_clean,
            "message": f"Case {ec.case_id} declined and moved to your Declined History. Same-hospital on-call doctors have been alerted.",
        }

    # Internal same-hospital doctor transfer
    if act == "TRANSFER" and payload.target_doctor_id is not None:
        target_doc = db.query(Doctor).filter(Doctor.id == payload.target_doctor_id).first()
        if not target_doc or not target_doc.active:
            raise HTTPException(status_code=404, detail="Selected target doctor was not found or is inactive.")
        if target_doc.id == current_doctor.id:
            raise HTTPException(status_code=400, detail="Cannot transfer an emergency case to yourself.")
        if target_doc.hospital_id != current_doctor.hospital_id:
            raise HTTPException(
                status_code=403,
                detail="Transfer is strictly restricted to doctors within the SAME hospital.",
            )
        now = datetime.now(timezone.utc)
        note_clean = (payload.transfer_notes or payload.reason or "Transferred for specialist emergency care").strip()
        prev_status = ec.arrival_status
        ec.assigned_doctor_id = target_doc.id
        ec.arrival_status = "UNDER_ASSESSMENT"
        ec.transfer_notes = f"Transferred from Dr. {current_doctor.full_name} to Dr. {target_doc.full_name} ({target_doc.specialization or 'General'}): {note_clean}"
        ec.specialist_coordination = f"Handed over to Dr. {target_doc.full_name} ({target_doc.specialization or 'Specialist'})"
        ec.updated_at = now

        db.add(EmergencyStatusHistory(
            emergency_case_id=ec.id,
            status="TRANSFERRED_TO_DOCTOR",
            previous_status=prev_status,
            changed_by_user_id=current_doctor.user_id,
            changed_by_role="doctor",
            note=ec.transfer_notes,
            created_at=now,
        ))
        if target_doc.user_id:
            db.add(Notification(
                user_id=target_doc.user_id,
                title=f"Emergency Case Transferred to You ({ec.case_id})",
                message=f"Dr. {current_doctor.full_name} transferred {ec.case_id} ({ec.patient_name}) to you: {note_clean}",
                category="EMERGENCY_ALERT",
                priority="CRITICAL",
                related_entity_type="EmergencyCase",
                related_entity_id=ec.id,
            ))
        DoctorPortalService.log_doctor_event(
            db, current_doctor, "EMERGENCY_TRANSFERRED", f"Transferred {ec.case_id} to Dr. {target_doc.full_name} (same hospital)"
        )
        db.commit()
        return {
            "success": True,
            "case_id": ec.case_id,
            "status": "UNDER_ASSESSMENT",
            "assigned_doctor_id": target_doc.id,
            "assigned_doctor_name": target_doc.full_name,
            "transferred_out_by_current_doctor": True,
            "message": f"Case {ec.case_id} transferred to Dr. {target_doc.full_name} ({target_doc.specialization or 'Specialist'}) within the same hospital.",
        }

    status_map = {
        "ACKNOWLEDGE": "ACKNOWLEDGED",
        "ACCEPT": "ACCEPTED",
        "ASSESS": "UNDER_ASSESSMENT",
        "IN_TREATMENT": "IN_TREATMENT",
        "TRANSFER": "TRANSFERRED",
        "COMPLETE": "COMPLETED",
    }
    target_status = status_map[act]
    res = EmergencyService.update_emergency_lifecycle(
        db=db,
        ec=ec,
        new_status=target_status,
        actor_user_id=current_doctor.user_id,
        actor_role="doctor",
        note=payload.reason or f"Dr. {current_doctor.full_name} updated status to {target_status}",
        doctor=current_doctor,
        triage_assessment=payload.triage_assessment,
        specialist_coordination=payload.specialist_coordination,
        transfer_notes=payload.transfer_notes,
        resolution_notes=payload.resolution_notes,
        priority=payload.priority,
        recalculate_queue=payload.recalculate_queue,
    )
    return {
        "success": True,
        **res,
        "message": f"Emergency {ec.case_id} updated to {target_status}. Recalculated {res['recalculated_count']} queue wait(s).",
    }


@router.get("/urgent-requests")
def list_doctor_urgent_requests(
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    from app.models.receptionist_emergency import UrgentAppointmentRequest
    reqs = (
        db.query(UrgentAppointmentRequest)
        .options(joinedload(UrgentAppointmentRequest.patient).joinedload(Patient.user), joinedload(UrgentAppointmentRequest.assigned_appointment))
        .filter(
            (UrgentAppointmentRequest.doctor_id == current_doctor.id)
            | ((UrgentAppointmentRequest.hospital_id == current_doctor.hospital_id) & (UrgentAppointmentRequest.doctor_id.is_(None)))
        )
        .order_by(UrgentAppointmentRequest.created_at.desc())
        .all()
    )
    return {
        "requests": [
            {
                "id": r.id,
                "request_code": r.request_code,
                "patient_id": r.patient_id,
                "patient_name": r.patient.full_name if r.patient else "Patient",
                "patient_mobile": r.patient.user.mobile_number if r.patient and r.patient.user else None,
                "department": r.department,
                "reason": r.reason,
                "approval_status": r.approval_status,
                "requested_slot_id": r.requested_slot_id,
                "review_note": r.review_note,
                "assigned_appointment_code": r.assigned_appointment.appointment_code if r.assigned_appointment else None,
                "created_at": r.created_at.strftime("%d %b %Y, %I:%M %p") if r.created_at else "",
            }
            for r in reqs
        ]
    }


@router.post("/urgent-requests/{request_id}/review")
def review_urgent_appointment_request(
    request_id: int,
    payload: DoctorUrgentReviewRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    from app.models.receptionist_emergency import UrgentAppointmentRequest
    from app.models.user import Receptionist
    from app.services.unified_appointment_engine import UnifiedAppointmentEngine

    req_row = db.query(UrgentAppointmentRequest).filter(UrgentAppointmentRequest.id == request_id).first()
    if not req_row:
        raise HTTPException(status_code=404, detail="Urgent request not found.")
    if req_row.hospital_id != current_doctor.hospital_id:
        raise HTTPException(status_code=403, detail="Unauthorized to review urgent request for another hospital.")

    now = datetime.now(timezone.utc)
    req_row.reviewed_by_doctor_id = current_doctor.id
    req_row.review_note = payload.review_note
    req_row.reviewed_at = now

    if not payload.approve:
        req_row.approval_status = "REJECTED"
        if req_row.requested_by_receptionist_id:
            rec = db.query(Receptionist).filter(Receptionist.id == req_row.requested_by_receptionist_id).first()
            if rec and rec.user_id:
                db.add(Notification(
                    user_id=rec.user_id,
                    title=f"Urgent Request Declined ({req_row.request_code})",
                    message=f"Dr. {current_doctor.full_name} declined urgent request: {payload.review_note or 'Use regular slot or emergency unit.'}",
                    category="URGENT_DECISION",
                    priority="HIGH",
                ))
        db.commit()
        return {"success": True, "approval_status": "REJECTED", "message": "Urgent request rejected and reception notified."}

    # Approved: create priority URGENT appointment via UnifiedAppointmentEngine & recalculate waits
    apt = UnifiedAppointmentEngine.book_appointment(
        db=db,
        patient_id=req_row.patient_id,
        hospital_id=current_doctor.hospital_id,
        doctor_id=current_doctor.id,
        slot_id=payload.assigned_slot_id or req_row.requested_slot_id,
        appointment_type="Urgent Consultation",
        booking_source="URGENT",
        symptoms=req_row.reason,
        requirement=req_row.reason,
        created_by_user_id=current_doctor.user_id,
        created_by_role="doctor",
        priority_level="URGENT",
        urgent_reason=req_row.reason,
        urgent_approved_by_doctor_id=current_doctor.id,
        allow_emergency_override=True,
    )
    req_row.approval_status = "APPROVED"
    req_row.assigned_appointment_id = apt.id
    if req_row.requested_by_receptionist_id:
        rec = db.query(Receptionist).filter(Receptionist.id == req_row.requested_by_receptionist_id).first()
        if rec and rec.user_id:
            db.add(Notification(
                user_id=rec.user_id,
                title=f"Urgent Slot Approved ({req_row.request_code})",
                message=f"Dr. {current_doctor.full_name} approved urgent appointment {apt.appointment_code}.",
                category="URGENT_DECISION",
                priority="HIGH",
            ))
    db.commit()
    return {
        "success": True,
        "approval_status": "APPROVED",
        "appointment_code": apt.appointment_code,
        "message": f"Urgent request approved. Appointment {apt.appointment_code} queued & waiting times updated.",
    }


@router.post("/emergencies/intake")
def doctor_create_emergency_case(
    payload: EmergencyIntakeRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    case_code = f"EMG-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    ec = EmergencyCase(
        case_id=case_code,
        hospital_id=current_doctor.hospital_id or 1,
        assigned_doctor_id=current_doctor.id,
        patient_name=payload.patient_name.strip(),
        patient_phone=payload.patient_phone.strip(),
        patient_symptoms=payload.patient_symptoms.strip(),
        priority=payload.priority.upper(),
        arrival_status="Assigned",
        vital_signs_json=json.dumps(payload.vital_signs or {}),
        medical_history=payload.medical_history,
        allergies=payload.allergies,
        triage_assessment=payload.triage_assessment,
        specialist_coordination=payload.specialist_coordination,
        acknowledged_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(ec)
    db.commit()
    db.refresh(ec)

    recalculated = 0
    notified = 0
    if payload.recalculate_queue:
        res = QueueEventProcessor.process_event(
            db=db,
            event_type="EMERGENCY_PRIORITIZED",
            doctor_id=current_doctor.id,
            hospital_id=current_doctor.hospital_id,
            payload={"case_id": case_code, "priority": ec.priority},
            event_time=now,
        )
        recalculated = res.get("recalculated_count", 0)
        notified = DoctorPortalService.notify_affected_waiting_patients(
            db,
            current_doctor,
            f"Doctor attending urgent emergency ({case_code})",
            res.get("predictions", {}),
        )
        db.commit()

    return {
        "success": True,
        "case_id": case_code,
        "recalculated_count": recalculated,
        "patients_notified": notified,
        "message": f"Emergency {case_code} assigned. Recalculated {recalculated} waiting estimate(s) & notified {notified} patient(s).",
    }


@router.put("/emergencies/{emergency_id}/status")
def update_emergency_triage_status(
    emergency_id: int,
    payload: EmergencyTriageUpdateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    ec = db.query(EmergencyCase).filter(EmergencyCase.id == emergency_id).first()
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency case not found.")
    if ec.hospital_id != current_doctor.hospital_id and ec.assigned_doctor_id != current_doctor.id:
        raise HTTPException(status_code=403, detail="Unauthorized to triage this emergency case.")

    now = datetime.now(timezone.utc)
    ec.arrival_status = payload.arrival_status
    ec.assigned_doctor_id = ec.assigned_doctor_id or current_doctor.id
    if payload.priority:
        ec.priority = payload.priority.upper()
    if payload.vital_signs is not None:
        ec.vital_signs_json = json.dumps(payload.vital_signs)
    if payload.medical_history is not None:
        ec.medical_history = payload.medical_history
    if payload.allergies is not None:
        ec.allergies = payload.allergies
    if payload.triage_assessment is not None:
        ec.triage_assessment = payload.triage_assessment
    if payload.specialist_coordination is not None:
        ec.specialist_coordination = payload.specialist_coordination
    if payload.resolution_notes is not None:
        ec.resolution_notes = payload.resolution_notes
    if not ec.acknowledged_at:
        ec.acknowledged_at = now
    ec.updated_at = now
    db.commit()

    recalculated = 0
    notified = 0
    if payload.recalculate_queue:
        is_done = payload.arrival_status in ("Completed", "Discharged", "Transferred", "Stabilized")
        res = QueueEventProcessor.process_event(
            db=db,
            event_type="EMERGENCY_COMPLETED" if is_done else "EMERGENCY_PRIORITIZED",
            doctor_id=current_doctor.id,
            hospital_id=current_doctor.hospital_id,
            payload={"case_id": ec.case_id, "status": ec.arrival_status},
            event_time=now,
        )
        recalculated = res.get("recalculated_count", 0)
        notified = DoctorPortalService.notify_affected_waiting_patients(
            db,
            current_doctor,
            f"Emergency status updated ({ec.case_id}: {ec.arrival_status})",
            res.get("predictions", {}),
        )
        db.commit()

    return {
        "success": True,
        "case_id": ec.case_id,
        "arrival_status": ec.arrival_status,
        "recalculated_count": recalculated,
        "patients_notified": notified,
    }


# ==============================================================================
# MODULE 7 – PRESCRIPTION MANAGEMENT + SAFETY CHECKER + CATALOG + RENEWAL
# ==============================================================================


class SafetyValidateRequest(BaseModel):
    patient_id: Optional[int] = None
    medications: List[Dict[str, Any]] = []


class RenewPrescriptionRequest(BaseModel):
    target_appointment_id: Optional[int] = None


@router.get("/prescriptions")
def list_doctor_prescriptions(
    q: Optional[str] = Query(None),
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    apts = (
        db.query(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.hospital))
        .filter(Appointment.doctor_id == current_doctor.id)
        .order_by(Appointment.scheduled_at.desc())
        .all()
    )

    issued = []
    pending = []
    for a in apts:
        pat_name = a.patient.full_name if a.patient and a.patient.full_name else "Patient"
        base = {
            "appointment_id": a.id,
            "appointment_code": a.appointment_code,
            "patient_id": a.patient_id,
            "patient_name": pat_name,
            "hospital_name": a.hospital.name if a.hospital else "Hospital",
            "department": a.department,
            "scheduled_at": a.scheduled_at.strftime("%d %b %Y, %I:%M %p") if a.scheduled_at else "",
            "status": a.status,
            "diagnosis": a.diagnosis,
            "symptoms": a.symptoms,
        }
        if a.prescription:
            try:
                rx = json.loads(a.prescription)
            except Exception:
                rx = {"medications": []}
            row = {
                **base,
                "prescription_id": rx.get("prescription_id") or f"RX-{a.id:04d}",
                "medications": rx.get("medications") or [],
                "advice": rx.get("advice"),
                "follow_up": rx.get("follow_up"),
                "vitals": rx.get("vitals"),
                "date": rx.get("date") or base["scheduled_at"],
                "raw_prescription": a.prescription,
            }
            if q and q.strip():
                ql = q.strip().lower()
                if ql not in pat_name.lower() and ql not in (a.diagnosis or "").lower() and ql not in a.appointment_code.lower():
                    continue
            issued.append(row)
        elif a.status in (AppointmentStatus.IN_CONSULTATION.value, AppointmentStatus.COMPLETED.value, AppointmentStatus.WAITING.value):
            pending.append(base)

    catalog = [
        {
            "canonical_name": m["canonical_name"],
            "generic_name": m["generic_name"],
            "category": m["category"],
            "type": m["type"],
            "route": m["route"],
            "default_dosage": m["default_dosage"],
            "default_frequency": m["default_frequency"],
            "default_timing": m["default_timing"],
            "default_meal_relation": m["default_meal_relation"],
            "default_duration": m["default_duration"],
            "purpose": m["purpose"],
            "caution": m["caution"],
            "instructions": m["instructions"],
            "keywords": m["keywords"],
        }
        for m in MEDICINE_KNOWLEDGE_CATALOG
    ]
    return {"issued": issued, "pending": pending, "medicine_catalog": catalog}


@router.post("/prescriptions/validate")
def validate_prescription_safety_endpoint(
    payload: SafetyValidateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    return DoctorPortalService.validate_prescription_safety(
        db=db,
        doctor=current_doctor,
        patient_id=payload.patient_id,
        medications=payload.medications,
    )


@router.post("/prescriptions/renew/{appointment_id}")
def renew_doctor_prescription(
    appointment_id: int,
    payload: RenewPrescriptionRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    src = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.doctor_id == current_doctor.id,
        Appointment.prescription.isnot(None),
    ).first()
    if not src:
        raise HTTPException(status_code=404, detail="Source prescription not found.")

    try:
        rx = json.loads(src.prescription)
    except Exception:
        raise HTTPException(status_code=400, detail="Stored prescription format cannot be parsed.")

    now = datetime.now(timezone.utc)
    target = None
    if payload.target_appointment_id:
        target = db.query(Appointment).filter(
            Appointment.id == payload.target_appointment_id,
            Appointment.doctor_id == current_doctor.id,
        ).first()
    if not target:
        target = Appointment(
            appointment_code=f"RNW-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}",
            patient_id=src.patient_id,
            hospital_id=current_doctor.hospital_id or src.hospital_id,
            doctor_id=current_doctor.id,
            department=src.department,
            appointment_type="Follow-up",
            symptoms=f"Prescription renewal for {src.diagnosis or 'ongoing care'}",
            diagnosis=src.diagnosis,
            status=AppointmentStatus.COMPLETED.value,
            scheduled_at=now,
            scheduled_end=now + timedelta(minutes=10),
            created_at=now,
        )
        db.add(target)
        db.flush()

    new_code = f"RX-{target.id:04d}-{target.appointment_code[:6]}"
    rx["prescription_id"] = new_code
    rx["date"] = now.strftime("%d %b %Y")
    rx["issued_at"] = now.isoformat()
    rx["renewed_from"] = src.appointment_code

    target.diagnosis = src.diagnosis
    target.prescription = json.dumps(rx)
    DoctorPortalService.notify_patient(
        db,
        target.patient_id,
        title=f"Prescription Renewed ({new_code})",
        message=f"Dr. {current_doctor.full_name} renewed your digital prescription for {target.diagnosis or 'your care plan'}.",
        category="DIGITAL_PRESCRIPTION",
        priority="HIGH",
        entity_type="Appointment",
        entity_id=target.id,
    )
    db.commit()
    return {"success": True, "prescription_id": new_code, "message": f"Renewed prescription {new_code} shared with patient."}


# ==============================================================================
# MODULE 8 – AI MEDICAL ASSISTANT FOR DOCTORS (RAG + CITATIONS)
# ==============================================================================


class DoctorAICopilotRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2500)
    mode: str = Field("CLINICAL_QUERY", pattern="^(CLINICAL_QUERY|PATIENT_SUMMARY|DIFFERENTIAL|GUIDELINE|DRUG_INTERACTION|CONSULTATION_NOTE|DISCHARGE_SUMMARY|TERMINOLOGY)$")
    patient_id: Optional[int] = None
    appointment_id: Optional[int] = None


@router.post("/ai/assistant")
def doctor_ai_medical_assistant(
    payload: DoctorAICopilotRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    try:
        return DoctorPortalService.run_clinical_copilot(
            db=db,
            doctor=current_doctor,
            query=payload.query,
            mode=payload.mode,
            patient_id=payload.patient_id,
            appointment_id=payload.appointment_id,
        )
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))


# ==============================================================================
# MODULE 9 – REPORTS, ANALYTICS & EXPORT (CSV / EXCEL / PRINTABLE)
# ==============================================================================


@router.get("/analytics")
def get_doctor_reports_analytics(
    period: str = Query("MONTHLY", pattern="^(DAILY|WEEKLY|MONTHLY|ALL)$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    if start_date and end_date:
        since_dt = datetime.combine(start_date, time.min)
        until_dt = datetime.combine(end_date, time.max)
    elif period == "DAILY":
        since_dt = datetime.combine(now.date(), time.min)
        until_dt = datetime.combine(now.date(), time.max)
    elif period == "WEEKLY":
        since_dt = datetime.combine(now.date() - timedelta(days=6), time.min)
        until_dt = datetime.combine(now.date(), time.max)
    elif period == "MONTHLY":
        since_dt = datetime.combine(now.date() - timedelta(days=29), time.min)
        until_dt = datetime.combine(now.date(), time.max)
    else:
        since_dt = datetime(2000, 1, 1)
        until_dt = datetime(2099, 12, 31)

    apts = (
        db.query(Appointment)
        .filter(
            Appointment.doctor_id == current_doctor.id,
            Appointment.scheduled_at >= since_dt,
            Appointment.scheduled_at <= until_dt,
        )
        .order_by(Appointment.scheduled_at.asc())
        .all()
    )

    total = len(apts)
    completed = sum(1 for a in apts if a.status == AppointmentStatus.COMPLETED.value)
    cancelled = sum(1 for a in apts if a.status == AppointmentStatus.CANCELLED.value)
    no_show = sum(1 for a in apts if a.status == AppointmentStatus.NO_SHOW.value)
    follow_ups = sum(1 for a in apts if a.appointment_type == "Follow-up" or getattr(a, "follow_up_date", None))
    rx_issued = sum(1 for a in apts if a.prescription)

    waits = [float(a.actual_wait_minutes) for a in apts if a.actual_wait_minutes is not None]
    durs = [float(a.actual_duration_minutes) for a in apts if a.actual_duration_minutes is not None]

    # Daily trend series
    day_buckets: Dict[str, Dict[str, int]] = {}
    for a in apts:
        dkey = a.scheduled_at.strftime("%Y-%m-%d") if a.scheduled_at else "Unknown"
        b = day_buckets.setdefault(dkey, {"date": dkey, "total": 0, "completed": 0, "cancelled": 0, "no_show": 0})
        b["total"] += 1
        if a.status == AppointmentStatus.COMPLETED.value:
            b["completed"] += 1
        elif a.status == AppointmentStatus.CANCELLED.value:
            b["cancelled"] += 1
        elif a.status == AppointmentStatus.NO_SHOW.value:
            b["no_show"] += 1

    emg_count = db.query(EmergencyCase).filter(
        (EmergencyCase.assigned_doctor_id == current_doctor.id) | (EmergencyCase.hospital_id == current_doctor.hospital_id),
        EmergencyCase.created_at >= since_dt,
        EmergencyCase.created_at <= until_dt,
    ).count()

    feedback_stats = FeedbackSentimentService.get_single_doctor_stats(db, current_doctor.id)

    actuals = db.query(WaitingTimeActual).filter(
        WaitingTimeActual.doctor_id == current_doctor.id,
        WaitingTimeActual.scheduled_time >= since_dt,
        WaitingTimeActual.scheduled_time <= until_dt,
    ).all()
    mae_vals = [abs(float(x.prediction_error)) for x in actuals if x.prediction_error is not None]
    ai_mae = round(sum(mae_vals) / len(mae_vals), 2) if mae_vals else None

    completion_rate = round((completed / total) * 100.0, 1) if total > 0 else 0.0
    cancellation_rate = round((cancelled / total) * 100.0, 1) if total > 0 else 0.0
    noshow_rate = round((no_show / total) * 100.0, 1) if total > 0 else 0.0
    avg_wait = round(sum(waits) / len(waits), 1) if waits else 0.0
    avg_dur = round(sum(durs) / len(durs), 1) if durs else FeatureEngineeringService.get_dataset_avg_duration(current_doctor.specialization)

    ai_report_summary = (
        f"During this {period.lower()} window, Dr. {current_doctor.full_name} recorded {total} total appointment(s) "
        f"with a {completion_rate}% completion rate, {cancellation_rate}% cancellation rate, and {noshow_rate}% no-show rate. "
        f"Average observed wait was {avg_wait} min (avg consult {avg_dur} min). Issued {rx_issued} digital prescription(s), "
        f"scheduled {follow_ups} follow-up(s), and handled {emg_count} emergency event(s). Patient rating stands at {feedback_stats['rating']}/5.0 "
        f"from {feedback_stats['review_count']} verified review(s)."
    )

    return {
        "period": period,
        "summary": {
            "total_appointments": total,
            "completed": completed,
            "cancelled": cancelled,
            "no_show": no_show,
            "completion_rate": completion_rate,
            "cancellation_rate": cancellation_rate,
            "no_show_rate": noshow_rate,
            "avg_wait_minutes": avg_wait,
            "avg_consultation_minutes": avg_dur,
            "emergency_cases": emg_count,
            "prescriptions_issued": rx_issued,
            "follow_ups": follow_ups,
            "patient_rating": feedback_stats["rating"],
            "patient_reviews": feedback_stats["review_count"],
            "ai_prediction_mae": ai_mae,
            "ai_samples_evaluated": len(mae_vals),
        },
        "daily_series": list(day_buckets.values())[-14:],
        "ai_report_summary": ai_report_summary,
    }


@router.get("/analytics/export")
def export_doctor_analytics(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    period: str = Query("MONTHLY"),
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    report = get_doctor_reports_analytics(period=period, start_date=None, end_date=None, current_doctor=current_doctor, db=db)
    apts = db.query(Appointment).options(joinedload(Appointment.patient)).filter(Appointment.doctor_id == current_doctor.id).order_by(Appointment.scheduled_at.desc()).all()

    if format == "xlsx":
        try:
            import openpyxl

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Summary Analytics"
            ws.append(["Metric", "Value"])
            for k, v in report["summary"].items():
                ws.append([k.replace("_", " ").title(), v])
            ws2 = wb.create_sheet("Appointments Log")
            ws2.append(["Code", "Patient", "Type", "Department", "Scheduled", "Status", "Diagnosis", "Wait (m)", "Duration (m)"])
            for a in apts:
                ws2.append([
                    a.appointment_code,
                    a.patient.full_name if a.patient else "Patient",
                    a.appointment_type,
                    a.department,
                    a.scheduled_at.strftime("%Y-%m-%d %H:%M") if a.scheduled_at else "",
                    a.status,
                    a.diagnosis or "",
                    a.actual_wait_minutes or "",
                    a.actual_duration_minutes or "",
                ])
            buf = io.BytesIO()
            wb.save(buf)
            return Response(
                content=buf.getvalue(),
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f'attachment; filename="mednexora_doctor_report_{period.lower()}.xlsx"'},
            )
        except Exception:
            pass

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Code", "Patient", "Type", "Department", "Scheduled", "Status", "Diagnosis", "Wait Minutes", "Duration Minutes"])
    for a in apts:
        writer.writerow([
            a.appointment_code,
            a.patient.full_name if a.patient else "Patient",
            a.appointment_type,
            a.department,
            a.scheduled_at.strftime("%Y-%m-%d %H:%M") if a.scheduled_at else "",
            a.status,
            a.diagnosis or "",
            a.actual_wait_minutes or "",
            a.actual_duration_minutes or "",
        ])
    return Response(
        content=out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="mednexora_doctor_report_{period.lower()}.csv"'},
    )


# ==============================================================================
# MODULE 10 – REAL-TIME NOTIFICATIONS CENTER
# ==============================================================================


@router.get("/notifications")
def list_doctor_notifications(
    category: Optional[str] = Query("ALL"),
    unread_only: bool = False,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.user_id == current_doctor.user_id)
    if unread_only:
        q = q.filter(Notification.is_read == 0)
    if category and category.upper() != "ALL":
        q = q.filter(Notification.category == category.upper())

    rows = q.order_by(Notification.created_at.desc()).limit(100).all()
    unread_count = db.query(Notification).filter(Notification.user_id == current_doctor.user_id, Notification.is_read == 0).count()

    return {
        "unread_count": unread_count,
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "priority": getattr(n, "priority", "NORMAL") or "NORMAL",
                "is_read": bool(n.is_read),
                "created_at": n.created_at.strftime("%d %b %Y, %I:%M %p") if n.created_at else "",
            }
            for n in rows
        ],
    }


@router.put("/notifications/{notification_id}/read")
def mark_doctor_notification_read(
    notification_id: int,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_doctor.user_id,
    ).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = 1
    db.commit()
    return {"success": True}


@router.put("/notifications/read-all")
def mark_all_doctor_notifications_read(
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_doctor.user_id,
        Notification.is_read == 0,
    ).update({"is_read": 1})
    db.commit()
    return {"success": True}


# ==============================================================================
# MODULE 11 – DOCTOR PROFILE
# ==============================================================================


class DoctorProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    qualification: Optional[str] = None
    experience_years: Optional[int] = Field(None, ge=0, le=70)
    registration_number: Optional[str] = None
    department: Optional[str] = None
    consultation_fee: Optional[float] = Field(None, ge=0)
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    available_hours_summary: Optional[str] = None
    languages: Optional[str] = None
    bio: Optional[str] = None
    photo_url: Optional[str] = None


@router.get("/profile")
def get_doctor_full_profile(
    current_doctor: Doctor = Depends(get_current_doctor),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rating_info = FeedbackSentimentService.get_single_doctor_stats(db, current_doctor.id)
    return {
        "id": current_doctor.id,
        "doctor_id": current_doctor.doctor_id,
        "username": current_user.username,
        "full_name": current_doctor.full_name,
        "specialization": current_doctor.specialization,
        "hospital_id": current_doctor.hospital_id,
        "hospital_name": current_doctor.hospital.name if current_doctor.hospital else None,
        "qualification": getattr(current_doctor, "qualification", None) or "MBBS, MD",
        "experience_years": getattr(current_doctor, "experience_years", None) or 8,
        "registration_number": getattr(current_doctor, "registration_number", None) or f"TNMC-{current_doctor.doctor_id}",
        "department": getattr(current_doctor, "department", None) or current_doctor.specialization,
        "consultation_fee": getattr(current_doctor, "consultation_fee", None) or 600.0,
        "mobile_number": current_user.mobile_number,
        "email": getattr(current_doctor, "email", None) or f"{current_user.username}@mednexora.health",
        "available_hours_summary": getattr(current_doctor, "available_hours_summary", None) or "Mon–Sat · 09:00 AM – 05:00 PM",
        "languages": getattr(current_doctor, "languages", None) or "English, Tamil, Hindi",
        "bio": getattr(current_doctor, "bio", None) or f"Senior {current_doctor.specialization} specialist dedicated to evidence-based care.",
        "photo_url": getattr(current_doctor, "photo_url", None),
        "rating": rating_info["rating"],
        "review_count": rating_info["review_count"],
    }


@router.put("/profile")
def update_doctor_full_profile(
    payload: DoctorProfileUpdateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field in (
        "full_name",
        "qualification",
        "experience_years",
        "registration_number",
        "department",
        "consultation_fee",
        "email",
        "available_hours_summary",
        "languages",
        "bio",
        "photo_url",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(current_doctor, field, val)
    if payload.mobile_number is not None:
        current_user.mobile_number = payload.mobile_number.strip() or None

    DoctorPortalService.log_doctor_event(db, current_doctor, "PROFILE_UPDATED", "Doctor updated permitted profile details.")
    db.commit()
    return get_doctor_full_profile(current_doctor, current_user, db)


# ==============================================================================
# MODULE 12 – SETTINGS (ACCOUNT, NOTIFICATIONS, PRIVACY, DISPLAY, READ-ONLY AI)
# ==============================================================================


class DoctorSettingsUpdateRequest(BaseModel):
    email: Optional[str] = None
    mobile_number: Optional[str] = None
    two_factor_enabled: Optional[bool] = None
    notification_prefs: Optional[Dict[str, Any]] = None
    privacy_prefs: Optional[Dict[str, Any]] = None
    display_prefs: Optional[Dict[str, Any]] = None
    ai_prefs: Optional[Dict[str, Any]] = None


class DoctorPasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


def _json_or(raw: Optional[str], default: Dict[str, Any]) -> Dict[str, Any]:
    if not raw:
        return default
    try:
        parsed = json.loads(raw)
        return {**default, **parsed} if isinstance(parsed, dict) else default
    except Exception:
        return default


@router.get("/settings")
def get_doctor_settings(
    current_doctor: Doctor = Depends(get_current_doctor),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif_defaults = {"in_app": True, "email": True, "sms": False, "emergency_alerts": True, "appointment_updates": True, "ai_prediction_alerts": True, "lab_and_rx": True}
    privacy_defaults = {"role_access": "DOCTOR_CLINICAL_EHR", "patient_record_scope": "ASSIGNED_AND_EMERGENCY_ONLY", "session_timeout_minutes": 60, "audit_logging_enabled": True}
    display_defaults = {"theme": "light", "language": "English", "date_format": "DD MMM YYYY", "time_format": "12h"}
    ai_defaults = {"preferred_inference_view": "HYBRID_ENSEMBLE", "notify_on_delay_shift": True, "auto_recalc_on_emergency": True}

    session_logs = (
        db.query(DoctorSessionLog)
        .filter(DoctorSessionLog.doctor_id == current_doctor.id)
        .order_by(DoctorSessionLog.created_at.desc())
        .limit(15)
        .all()
    )
    models = db.query(MLModelRegistry).all()
    recent_preds = (
        db.query(WaitingTimePrediction)
        .filter(WaitingTimePrediction.doctor_id == current_doctor.id)
        .order_by(WaitingTimePrediction.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "account": {
            "username": current_user.username,
            "doctor_id": current_doctor.doctor_id,
            "email": getattr(current_doctor, "email", None) or f"{current_user.username}@mednexora.health",
            "mobile_number": current_user.mobile_number,
            "two_factor_enabled": bool(getattr(current_doctor, "two_factor_enabled", False)),
        },
        "notification_prefs": _json_or(getattr(current_doctor, "notification_prefs_json", None), notif_defaults),
        "privacy_prefs": _json_or(getattr(current_doctor, "privacy_prefs_json", None), privacy_defaults),
        "display_prefs": _json_or(getattr(current_doctor, "display_prefs_json", None), display_defaults),
        "ai_prefs": _json_or(getattr(current_doctor, "ai_prefs_json", None), ai_defaults),
        "protected_ai_models": [
            {"model_name": m.model_name, "version": m.version, "mae": m.mae, "rmse": m.rmse, "r2": m.r2, "is_active": m.is_active, "protected": True}
            for m in models
        ],
        "recent_predictions_count": len(recent_preds),
        "audit_and_login_history": [
            {
                "id": s.id,
                "event": s.event,
                "detail": s.detail,
                "client_info": s.client_info,
                "created_at": s.created_at.strftime("%d %b %Y, %I:%M %p") if s.created_at else "",
            }
            for s in session_logs
        ],
    }


@router.put("/settings")
def update_doctor_settings(
    payload: DoctorSettingsUpdateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.email is not None:
        current_doctor.email = payload.email.strip()
    if payload.mobile_number is not None:
        current_user.mobile_number = payload.mobile_number.strip() or None
    if payload.two_factor_enabled is not None:
        current_doctor.two_factor_enabled = bool(payload.two_factor_enabled)
    if payload.notification_prefs is not None:
        current_doctor.notification_prefs_json = json.dumps(payload.notification_prefs)
    if payload.privacy_prefs is not None:
        current_doctor.privacy_prefs_json = json.dumps(payload.privacy_prefs)
    if payload.display_prefs is not None:
        current_doctor.display_prefs_json = json.dumps(payload.display_prefs)
    if payload.ai_prefs is not None:
        # Strictly preferences only — never alters trained model weights or registry
        current_doctor.ai_prefs_json = json.dumps(payload.ai_prefs)

    DoctorPortalService.log_doctor_event(db, current_doctor, "SETTINGS_UPDATED", "Doctor updated portal preferences/settings.")
    db.commit()
    return {"success": True, "message": "Doctor settings updated successfully."}


@router.post("/settings/change-password")
def change_doctor_password(
    payload: DoctorPasswordChangeRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.password_hash = hash_password(payload.new_password)
    DoctorPortalService.log_doctor_event(db, current_doctor, "PASSWORD_CHANGED", "Doctor updated account password.")
    db.commit()
    return {"success": True, "message": "Password changed successfully."}
