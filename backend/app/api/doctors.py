import json
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from pydantic import BaseModel
from app.api.deps import get_current_doctor, get_current_user
from app.database.session import get_db
from app.models.appointment import (
    Appointment, AppointmentHistory, AppointmentStatus, AppointmentQueue,
    DoctorAvailability, DoctorBreak, DoctorLeave, DoctorStatus, DoctorStatusHistory,
    Notification, SlotStatus, AppointmentSlot, EmergencyCase, EmergencyArrivalStatus
)
from app.models.user import Doctor, User, Patient
from app.schemas.appointment import (
    DoctorScheduleUpdateRequest, DoctorStatusUpdateRequest, QueueActionRequest
)
from app.schemas.user import DoctorOut
from app.ai.appointment_engine.slot_optimizer import SlotOptimizer
from app.ai.appointment_engine.queue_manager import QueueManager
from app.ai.appointment_engine.wait_time import WaitTimePredictor
from app.ai.prescription_engine import DigitalPrescriptionEngine
from app.services.prescription_converter_service import PrescriptionConverterService
from app.services.event_processor import QueueEventProcessor

router = APIRouter(prefix="/doctors", tags=["Doctors"])


@router.get("/me", response_model=DoctorOut)
def get_my_doctor_profile(
    current_doctor: Doctor = Depends(get_current_doctor),
    current_user: User = Depends(get_current_user),
):
    hospital_name = current_doctor.hospital.name if current_doctor.hospital else None
    return DoctorOut(
        id=current_doctor.id,
        user_id=current_doctor.user_id,
        username=current_user.username,
        doctor_id=current_doctor.doctor_id,
        full_name=current_doctor.full_name,
        specialization=current_doctor.specialization,
        hospital_id=current_doctor.hospital_id,
        hospital_name=hospital_name,
    )


@router.get("/dashboard")
def get_doctor_dashboard_stats(
    target_date: Optional[date] = None,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    """
    Doctor Live Dashboard:
    Retrieves current duty status, live appointment queue, upcoming schedule,
    and immediate emergency alerts.
    """
    selected_date = target_date or datetime.now(timezone.utc).date()
    start_of_day = datetime.combine(selected_date, time.min)
    end_of_day = datetime.combine(selected_date, time.max)

    # 1. Doctor status & schedule
    avail = db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id == current_doctor.id,
        DoctorAvailability.available_date == selected_date
    ).first()

    status_val = avail.status if avail else DoctorStatus.AVAILABLE.value
    consult_mins = avail.consultation_minutes if avail else 20
    start_t = avail.start_time if avail else "09:00"
    end_t = avail.end_time if avail else "17:00"

    breaks = db.query(DoctorBreak).filter(
        DoctorBreak.doctor_id == current_doctor.id
    ).all()
    # Deduplicate breaks by start/end/label
    unique_breaks = {}
    for b in breaks:
        key = (b.start_time, b.end_time, b.label)
        if key not in unique_breaks:
            unique_breaks[key] = {"start_time": b.start_time, "end_time": b.end_time, "label": b.label}
    breaks_out = list(unique_breaks.values())

    # 2. Selected Date's Appointments & Queue
    appointments = db.query(Appointment).filter(
        Appointment.doctor_id == current_doctor.id,
        Appointment.scheduled_at >= start_of_day,
        Appointment.scheduled_at <= end_of_day
    ).order_by(Appointment.scheduled_at.asc()).all()

    queue_list = []
    in_consultation_apt = None

    for a in appointments:
        pat_name = a.patient.full_name if a.patient else "Patient"
        token = a.queue_entry.token if a.queue_entry else f"T-{a.id + 100}"
        q_pos = a.queue_entry.queue_position if a.queue_entry else 1
        wait_m = a.queue_entry.estimated_wait_minutes if a.queue_entry else 15

        item = {
            "id": a.id,
            "appointment_code": a.appointment_code,
            "patient_name": pat_name,
            "patient_id": a.patient_id,
            "department": a.department or current_doctor.specialization or "General Medicine",
            "appointment_type": a.appointment_type,
            "scheduled_at": a.scheduled_at.isoformat(),
            "scheduled_time": a.scheduled_at.strftime("%I:%M %p"),
            "token": token,
            "queue_position": q_pos,
            "estimated_wait_minutes": wait_m,
            "status": a.status,
            "symptoms": a.symptoms or a.requirement,
            "diagnosis": a.diagnosis,
            "prescription": a.prescription,
            "has_prescription": bool(a.prescription),
        }
        queue_list.append(item)
        if a.status == AppointmentStatus.IN_CONSULTATION.value:
            in_consultation_apt = item

    # 3. Emergency Cases for Doctor's Hospital
    emergencies = db.query(EmergencyCase).filter(
        EmergencyCase.hospital_id == current_doctor.hospital_id,
        EmergencyCase.arrival_status.in_([
            EmergencyArrivalStatus.INCOMING.value,
            EmergencyArrivalStatus.ARRIVED.value
        ])
    ).order_by(EmergencyCase.created_at.desc()).limit(5).all()

    emergencies_out = [
        {
            "id": ec.id,
            "case_id": ec.case_id,
            "patient_name": ec.patient_name,
            "patient_phone": ec.patient_phone,
            "patient_symptoms": ec.patient_symptoms,
            "arrival_status": ec.arrival_status,
            "priority": ec.priority,
            "time": ec.created_at.strftime("%I:%M %p"),
            "acknowledged": bool(ec.acknowledged_at)
        }
        for ec in emergencies
    ]

    # Summary metrics
    total_today = len(appointments)
    waiting_count = sum(1 for a in appointments if a.status in [AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value])
    completed_count = sum(1 for a in appointments if a.status == AppointmentStatus.COMPLETED.value)

    from app.models.support import HospitalFeedback
    from app.services.feedback_service import FeedbackSentimentService

    doc_rating_stats = FeedbackSentimentService.get_single_doctor_stats(db, current_doctor.id)
    doc_recent_fbs = (
        db.query(HospitalFeedback)
        .join(Appointment, HospitalFeedback.appointment_id == Appointment.id)
        .filter(
            HospitalFeedback.doctor_id == current_doctor.id,
            Appointment.status == AppointmentStatus.COMPLETED.value,
        )
        .order_by(HospitalFeedback.created_at.desc())
        .limit(5)
        .all()
    )
    doc_recent_reviews = [FeedbackSentimentService.serialize_feedback(fb) for fb in doc_recent_fbs]

    return {
        "doctor_name": current_doctor.full_name,
        "specialization": current_doctor.specialization,
        "hospital_name": current_doctor.hospital.name if current_doctor.hospital else "Hospital",
        "current_status": status_val,
        "consultation_duration_minutes": consult_mins,
        "working_hours": f"{start_t} – {end_t}",
        "breaks": breaks_out,
        "active_queue": queue_list,
        "currently_in_consultation": in_consultation_apt,
        "emergency_alerts": emergencies_out,
        "rating": doc_rating_stats["rating"],
        "review_count": doc_rating_stats["review_count"],
        "positive_percentage": doc_rating_stats["positive_percentage"],
        "recent_reviews": doc_recent_reviews,
        "stats": {
            "total_today": total_today,
            "waiting": waiting_count,
            "completed": completed_count,
            "emergency_count": len(emergencies_out)
        }
    }


@router.post("/status")
def update_doctor_status(
    payload: DoctorStatusUpdateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db)
):
    """
    Updates doctor clinical status:
    AVAILABLE | IN_CONSULTATION | EMERGENCY_DUTY | UNAVAILABLE | ON_LEAVE.
    When EMERGENCY_DUTY is active, appointment engine adapts and alerts waiting patients.
    """
    today = datetime.now(timezone.utc).date()
    avail = db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id == current_doctor.id,
        DoctorAvailability.available_date == today
    ).first()

    if not avail:
        avail = DoctorAvailability(
            doctor_id=current_doctor.id,
            available_date=today,
            day_of_week=today.strftime("%A"),
            start_time="09:00",
            end_time="17:00",
            consultation_minutes=20,
            status=payload.status,
            is_available=(payload.status not in [DoctorStatus.ON_LEAVE.value, DoctorStatus.UNAVAILABLE.value])
        )
        db.add(avail)
    else:
        avail.status = payload.status
        avail.is_available = (payload.status not in [DoctorStatus.ON_LEAVE.value, DoctorStatus.UNAVAILABLE.value])

    db.add(DoctorStatusHistory(
        doctor_id=current_doctor.id,
        status=payload.status,
        reason=payload.reason,
        recorded_at=datetime.now(timezone.utc)
    ))

    db.commit()
    return {"success": True, "new_status": payload.status, "message": f"Doctor status updated to {payload.status}."}


@router.post("/schedule")
def update_doctor_schedule(
    payload: DoctorScheduleUpdateRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db)
):
    """
    Doctor Working Hours, Custom Breaks, Durations by Type & Leave Configuration:
    Updates availability, saves custom breaks, recalculates dynamic slots, and identifies conflicts.
    """
    target_date = payload.available_date or datetime.now(timezone.utc).date()

    avail = db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id == current_doctor.id,
        DoctorAvailability.available_date == target_date
    ).first()

    durations_json = json.dumps(payload.consultation_durations) if payload.consultation_durations else None
    max_wl = payload.max_workload or 25

    if not avail:
        avail = DoctorAvailability(
            doctor_id=current_doctor.id,
            available_date=target_date,
            day_of_week=target_date.strftime("%A"),
            start_time=payload.start_time,
            end_time=payload.end_time,
            consultation_minutes=payload.consultation_minutes,
            consultation_durations_json=durations_json,
            max_workload=max_wl,
            special_notes=payload.special_notes,
            status=DoctorStatus.AVAILABLE.value,
            is_available=True
        )
        db.add(avail)
        db.flush()
    else:
        avail.start_time = payload.start_time
        avail.end_time = payload.end_time
        avail.consultation_minutes = payload.consultation_minutes
        if durations_json:
            avail.consultation_durations_json = durations_json
        avail.max_workload = max_wl
        if payload.special_notes:
            avail.special_notes = payload.special_notes

    # Leave management
    if payload.leave_start and payload.leave_end:
        leave = DoctorLeave(
            doctor_id=current_doctor.id,
            start_date=payload.leave_start,
            end_date=payload.leave_end,
            reason=payload.special_notes or "Planned Leave",
            status="APPROVED"
        )
        db.add(leave)
        avail.status = DoctorStatus.ON_LEAVE.value
        avail.is_available = False

    if payload.temporary_unavailability:
        avail.status = DoctorStatus.UNAVAILABLE.value
        avail.is_available = False
    elif payload.emergency_duty:
        avail.status = DoctorStatus.EMERGENCY_DUTY.value

    # Replace breaks
    db.query(DoctorBreak).filter(DoctorBreak.doctor_id == current_doctor.id).delete()
    for b in payload.breaks:
        db.add(DoctorBreak(
            doctor_id=current_doctor.id,
            availability_id=avail.id,
            start_time=b.start_time,
            end_time=b.end_time,
            label=b.label
        ))

    db.commit()

    # Conflict identification: check existing confirmed appointments on this date
    start_dt = datetime.combine(target_date, datetime.min.time())
    end_dt = datetime.combine(target_date, datetime.max.time())
    confirmed_apts = db.query(Appointment).filter(
        Appointment.doctor_id == current_doctor.id,
        Appointment.status.in_([AppointmentStatus.CONFIRMED.value, AppointmentStatus.WAITING.value]),
        Appointment.scheduled_at >= start_dt,
        Appointment.scheduled_at <= end_dt
    ).all()

    conflicts = []
    sh_hour, sh_min = map(int, payload.start_time.split(":"))
    eh_hour, eh_min = map(int, payload.end_time.split(":"))
    shift_start = datetime.combine(target_date, time(sh_hour, sh_min))
    shift_end = datetime.combine(target_date, time(eh_hour, eh_min))

    for apt in confirmed_apts:
        apt_time = apt.scheduled_at.replace(tzinfo=None) if apt.scheduled_at.tzinfo else apt.scheduled_at
        is_conflict = False
        conflict_reason = ""

        # Outside shift
        if apt_time < shift_start or apt_time >= shift_end:
            is_conflict = True
            conflict_reason = f"Scheduled at {apt_time.strftime('%I:%M %p')}, which is outside new shift hours ({payload.start_time}-{payload.end_time})"

        # Inside break
        for b in payload.breaks:
            b_sh, b_sm = map(int, b.start_time.split(":"))
            b_eh, b_em = map(int, b.end_time.split(":"))
            b_start = datetime.combine(target_date, time(b_sh, b_sm))
            b_end = datetime.combine(target_date, time(b_eh, b_em))
            if b_start <= apt_time < b_end:
                is_conflict = True
                conflict_reason = f"Falls during doctor's break: {b.label} ({b.start_time}-{b.end_time})"

        if is_conflict:
            conflicts.append({
                "appointment_id": apt.id,
                "appointment_code": apt.appointment_code,
                "patient_name": apt.patient.full_name if apt.patient else "Patient",
                "scheduled_at": apt.scheduled_at.isoformat(),
                "reason": conflict_reason
            })
            # Notify patient
            if apt.patient and apt.patient.user_id:
                notif = Notification(
                    user_id=apt.patient.user_id,
                    title="Schedule Conflict Detected - Reschedule Requested",
                    message=f"Your appointment {apt.appointment_code} conflicts with updated doctor hours: {conflict_reason}. Please select an alternative slot.",
                    category="SCHEDULE_CHANGE"
                )
                db.add(notif)

    db.commit()

    # Recalculate available slots
    db.query(AppointmentSlot).filter(
        AppointmentSlot.doctor_id == current_doctor.id,
        AppointmentSlot.slot_date == target_date,
        AppointmentSlot.status == SlotStatus.AVAILABLE.value
    ).delete()
    db.commit()

    slots = SlotOptimizer.generate_slots_for_doctor_day(
        db=db,
        doctor_id=current_doctor.id,
        hospital_id=current_doctor.hospital_id or 1,
        target_date=target_date,
        consultation_duration=payload.consultation_minutes
    )

    # Trigger queue event: SCHEDULE_UPDATED
    QueueEventProcessor.process_event(
        db=db,
        event_type="SCHEDULE_UPDATED",
        doctor_id=current_doctor.id,
        hospital_id=current_doctor.hospital_id,
        payload={"target_date": target_date.isoformat(), "conflicts_count": len(conflicts)}
    )

    return {
        "success": True,
        "message": f"Schedule updated. Generated {len(slots)} optimized consultation slots.",
        "slots_generated": len(slots),
        "conflicts_identified": len(conflicts),
        "conflicts": conflicts
    }


@router.post("/queue/action")
def advance_doctor_queue(
    payload: QueueActionRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db)
):
    """
    Advances the doctor's live queue with real-time transactional event logging:
    CALL_NEXT | START_CONSULTATION | COMPLETE | MARK_NO_SHOW | EMERGENCY_DELAY.
    """
    event_map = {
        "CALL_NEXT": "PATIENT_CALLED",
        "START_CONSULTATION": "CONSULTATION_STARTED",
        "COMPLETE": "CONSULTATION_COMPLETED",
        "MARK_NO_SHOW": "PATIENT_NO_SHOW",
        "EMERGENCY_DELAY": "EMERGENCY_PRIORITIZED"
    }
    event_type = event_map.get(payload.action, "CONSULTATION_STARTED")

    # If appointment_id is not provided for START_CONSULTATION / COMPLETE, locate active or next
    apt_id = payload.appointment_id
    if not apt_id:
        if payload.action in ["CALL_NEXT", "START_CONSULTATION"]:
            next_waiting = db.query(Appointment).join(AppointmentQueue).filter(
                Appointment.doctor_id == current_doctor.id,
                Appointment.status.in_([AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value])
            ).order_by(AppointmentQueue.queue_position.asc()).first()
            if next_waiting:
                apt_id = next_waiting.id
        elif payload.action == "COMPLETE":
            in_consult = db.query(Appointment).filter(
                Appointment.doctor_id == current_doctor.id,
                Appointment.status == AppointmentStatus.IN_CONSULTATION.value
            ).first()
            if in_consult:
                apt_id = in_consult.id

    if not apt_id and payload.action in ["START_CONSULTATION", "COMPLETE"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No target appointment found to perform action."
        )

    res = QueueEventProcessor.process_event(
        db=db,
        event_type=event_type,
        doctor_id=current_doctor.id,
        appointment_id=apt_id,
        hospital_id=current_doctor.hospital_id
    )

    return {
        "success": True,
        "action": payload.action,
        "event_type": event_type,
        "appointment_id": apt_id,
        "recalculated_count": res.get("recalculated_count", 0)
    }


class DoctorMedicationItem(BaseModel):
    name: str
    brand: Optional[str] = None
    type: str = "Tablet"
    route: str = "Oral (By Mouth)"
    dosage: str = "1 Tablet"
    frequency: str = "Twice daily (1-0-1)"
    duration: str = "5 Days"
    meal_relation: str = "AFTER_FOOD"
    timing: Optional[Dict[str, bool]] = None
    purpose: Optional[str] = None
    instructions: Optional[str] = None


class DoctorPrescriptionUploadRequest(BaseModel):
    diagnosis: str
    patient_plain_summary: Optional[str] = None
    clinical_advice: Optional[str] = None
    follow_up_date: Optional[str] = None
    cautions: Optional[str] = None
    when_to_seek_help: Optional[str] = None
    vitals: Optional[Dict[str, str]] = None
    medications: List[DoctorMedicationItem] = []
    mark_completed: bool = True
    source: str = "DOCTOR_PORTAL"
    uploaded_scan_name: Optional[str] = None


@router.get("/prescription-assist")
def get_doctor_prescription_assist(
    query: str,
    symptoms: Optional[str] = None,
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """Provides 433-Issue medicine category, examples, cautions, and clinician fields for the Doctor Portal."""
    return DigitalPrescriptionEngine.suggest_for_issue(
        query=query,
        extra_context=symptoms or current_doctor.specialization or "",
    )


@router.post("/appointments/{appointment_id}/prescription")
def upload_doctor_digital_prescription(
    appointment_id: int,
    payload: DoctorPrescriptionUploadRequest,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    """
    Interlinks Doctor Portal with Patient Digital Prescriptions:
    Allows the attending doctor to create/upload a structured, patient-understandable
    digital prescription directly onto the appointment record so it immediately
    appears on the Patient Portal and printable Rx sheet.
    """
    apt = db.query(Appointment).filter(
        Appointment.id == appointment_id,
        Appointment.doctor_id == current_doctor.id,
    ).first()
    if not apt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found for this doctor.",
        )

    now = datetime.now(timezone.utc)
    hosp_name = (
        apt.hospital.name
        if apt.hospital
        else (current_doctor.hospital.name if current_doctor.hospital else "MedNexora Partner Hospital")
    )
    doc_name = current_doctor.full_name or "Specialist Physician"
    if not doc_name.lower().startswith("dr."):
        doc_name = f"Dr. {doc_name}"

    rx_code = f"RX-{apt.id:04d}-{apt.appointment_code[:6]}"
    meds_dicts = [m.model_dump() for m in payload.medications]

    raw_rx = {
        "prescription_id": rx_code,
        "diagnosis": payload.diagnosis.strip(),
        "doctor": doc_name,
        "doctor_id": current_doctor.doctor_id,
        "specialization": current_doctor.specialization or apt.department or "General Medicine",
        "hospital": hosp_name,
        "date": now.strftime("%d %b %Y"),
        "issued_at": now.isoformat(),
        "vitals": payload.vitals or {
            "blood_pressure": "120/80 mmHg",
            "pulse": "76 bpm",
            "temperature": "98.6°F",
            "spo2": "99%",
        },
        "medications": meds_dicts,
        "advice": payload.clinical_advice or "Follow medication schedule strictly, stay hydrated, and attend follow-up if needed.",
        "follow_up": payload.follow_up_date or "Review in 5–7 days or sooner if symptoms worsen",
        "signed": True,
        "source": payload.source or "DOCTOR_PORTAL",
        "uploaded_scan_name": payload.uploaded_scan_name,
    }
    if payload.patient_plain_summary:
        raw_rx["patient_plain_summary"] = payload.patient_plain_summary.strip()
    if payload.cautions:
        raw_rx["cautions"] = payload.cautions.strip()
    if payload.when_to_seek_help:
        raw_rx["when_to_seek_help"] = payload.when_to_seek_help.strip()

    enriched = DigitalPrescriptionEngine.enrich_prescription_payload(
        raw_rx,
        symptoms=apt.symptoms or apt.requirement or payload.diagnosis,
    )
    scheduled_rx = PrescriptionConverterService._enrich_schedule(
        {
            **enriched,
            "doctor_name": doc_name,
            "hospital_name": hosp_name,
            "patient_name": apt.patient.full_name if apt.patient else "Patient",
        },
        now.strftime("%d %b %Y"),
    )
    enriched["daily_schedule"] = scheduled_rx.get("daily_schedule", [])
    enriched["audio_guidance_script"] = scheduled_rx.get("audio_guidance_script")

    apt.diagnosis = payload.diagnosis.strip()
    apt.prescription = json.dumps(enriched)

    if payload.mark_completed and apt.status in (
        AppointmentStatus.CONFIRMED.value,
        AppointmentStatus.WAITING.value,
        AppointmentStatus.IN_CONSULTATION.value,
    ):
        QueueEventProcessor.process_event(
            db=db,
            event_type="CONSULTATION_COMPLETED",
            doctor_id=current_doctor.id,
            appointment_id=apt.id,
            hospital_id=current_doctor.hospital_id,
            payload={"actual_duration": 20},
        )
    else:
        db.commit()

    if apt.patient and apt.patient.user_id:
        db.add(
            Notification(
                user_id=apt.patient.user_id,
                title=f"New Digital Prescription ({rx_code})",
                message=(
                    f"{doc_name} uploaded your digital prescription for '{apt.diagnosis}'. "
                    "View clear dosing timings and print your sheet in Digital Prescriptions."
                ),
                category="DIGITAL_PRESCRIPTION",
            )
        )
        db.commit()

    return {
        "success": True,
        "message": f"Digital prescription {rx_code} saved and shared with patient portal.",
        "appointment_id": apt.id,
        "prescription_id": rx_code,
        "prescription": enriched,
    }

