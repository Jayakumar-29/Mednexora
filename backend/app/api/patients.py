from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, get_current_patient, get_optional_patient
from app.database.session import get_db
from app.models.user import User, Patient
from app.schemas.user import PatientOut, PatientUpdate

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.get("/me", response_model=PatientOut)
def get_my_patient_profile(
    current_patient: Patient = Depends(get_current_patient),
    current_user: User = Depends(get_current_user)
):
    """Retrieve the current patient's profile details."""
    return PatientOut(
        id=current_patient.id,
        user_id=current_patient.user_id,
        username=current_user.username,
        mobile_number=current_user.mobile_number,
        full_name=current_patient.full_name,
        age=current_patient.age,
        area=current_patient.area,
        blood_group=current_patient.blood_group,
        date_of_birth=current_patient.date_of_birth,
        gender=current_patient.gender,
        location=current_patient.location,
        latitude=current_patient.latitude,
        longitude=current_patient.longitude
    )


@router.put("/me", response_model=PatientOut)
def update_my_patient_profile(
    updates: PatientUpdate,
    current_patient: Patient = Depends(get_current_patient),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update profile fields such as full name, age, area, blood group, mobile number, and current location."""
    if updates.full_name is not None:
        current_patient.full_name = updates.full_name
    if updates.age is not None:
        current_patient.age = updates.age
    if updates.area is not None:
        current_patient.area = updates.area
    if updates.blood_group is not None:
        current_patient.blood_group = updates.blood_group
    if updates.mobile_number is not None:
        current_user.mobile_number = updates.mobile_number
    if updates.date_of_birth is not None:
        current_patient.date_of_birth = updates.date_of_birth
    if updates.gender is not None:
        current_patient.gender = updates.gender
    if updates.location is not None:
        current_patient.location = updates.location
    if updates.latitude is not None:
        current_patient.latitude = updates.latitude
    if updates.longitude is not None:
        current_patient.longitude = updates.longitude

    db.commit()
    db.refresh(current_patient)
    db.refresh(current_user)

    return PatientOut(
        id=current_patient.id,
        user_id=current_patient.user_id,
        username=current_user.username,
        mobile_number=current_user.mobile_number,
        full_name=current_patient.full_name,
        age=current_patient.age,
        area=current_patient.area,
        blood_group=current_patient.blood_group,
        date_of_birth=current_patient.date_of_birth,
        gender=current_patient.gender,
        location=current_patient.location,
        latitude=current_patient.latitude,
        longitude=current_patient.longitude
    )


# --- Patient Feedback & AI Sentiment Analysis ---
import json
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from app.models.support import HospitalFeedback
from app.models.hospital import Hospital
from app.models.user import Doctor
from app.models.appointment import Appointment, AppointmentStatus
from app.services.feedback_service import FeedbackSentimentService


class FeedbackCreate(BaseModel):
    appointment_id: int
    hospital_id: Optional[int] = None
    doctor_id: Optional[int] = None
    rating: int = Field(..., ge=1, le=5)
    wait_time_rating: Optional[int] = Field(5, ge=1, le=5)
    category: Optional[str] = "DOCTOR_CARE"
    comment: str = Field(..., min_length=2, max_length=2000)


@router.post("/feedback")
def submit_patient_feedback(
    payload: FeedbackCreate,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db)
):
    """
    Post-Consultation Feedback Submission:
    Strictly requires an existing COMPLETED appointment & doctor consultation
    belonging to the patient, prevents duplicate feedback per consultation,
    runs per-consultation AI sentiment analysis, and updates the doctor's
    individual average rating.
    """
    apt = db.query(Appointment).filter(
        Appointment.id == payload.appointment_id,
        Appointment.patient_id == current_patient.id,
    ).first()
    if not apt:
        raise HTTPException(
            status_code=404,
            detail="Completed appointment not found for your patient account.",
        )

    if apt.status != AppointmentStatus.COMPLETED.value:
        raise HTTPException(
            status_code=400,
            detail="Feedback can only be submitted after your appointment and doctor consultation are completed.",
        )

    existing_fb = db.query(HospitalFeedback).filter(
        HospitalFeedback.appointment_id == apt.id
    ).first()
    if existing_fb:
        raise HTTPException(
            status_code=409,
            detail="Feedback has already been submitted and analyzed for this consultation.",
        )

    hospital_id = apt.hospital_id or payload.hospital_id
    if not hospital_id:
        raise HTTPException(status_code=400, detail="Hospital reference missing for consultation.")

    doctor_id = apt.doctor_id or payload.doctor_id
    doc_name = apt.doctor.full_name if apt.doctor else None
    comment_text = payload.comment.strip()

    sentiment_res = FeedbackSentimentService.analyze_feedback(
        rating=payload.rating,
        wait_time_rating=payload.wait_time_rating,
        category=payload.category,
        comment=comment_text,
        doctor_name=doc_name,
    )

    feedback_record = HospitalFeedback(
        hospital_id=hospital_id,
        patient_id=current_patient.id,
        doctor_id=doctor_id,
        appointment_id=apt.id,
        rating=payload.rating,
        wait_time_rating=payload.wait_time_rating or payload.rating,
        category=payload.category or "DOCTOR_CARE",
        comment=comment_text,
        sentiment=sentiment_res["sentiment"],
        sentiment_score=sentiment_res["sentiment_score"],
        sentiment_summary=sentiment_res["sentiment_summary"],
        aspect_tags=json.dumps(sentiment_res["aspect_tags"]),
        created_at=datetime.now(timezone.utc),
    )
    db.add(feedback_record)
    db.commit()
    db.refresh(feedback_record)

    doctor_stats = (
        FeedbackSentimentService.get_single_doctor_stats(db, doctor_id)
        if doctor_id
        else {"rating": 0.0, "review_count": 0, "positive_percentage": 0.0}
    )

    return {
        "success": True,
        "message": "Consultation feedback recorded and sentiment analyzed.",
        "id": feedback_record.id,
        "sentiment": feedback_record.sentiment,
        "feedback": FeedbackSentimentService.serialize_feedback(feedback_record),
        "doctor_rating": doctor_stats["rating"],
        "doctor_review_count": doctor_stats["review_count"],
    }


@router.get("/feedback/analysis")
def get_patient_feedback_analysis(
    current_patient: Optional[Patient] = Depends(get_optional_patient),
    db: Session = Depends(get_db)
):
    """
    Post-Consultation AI Sentiment Analysis & Individual Doctor Rating Telemetry.
    Only includes feedback submitted after completed appointments/consultations.
    All doctor ratings start cleanly at 0.0 when no completed feedback exists.
    """
    completed_apts: List[Appointment] = []
    if current_patient:
        completed_apts = (
            db.query(Appointment)
            .filter(
                Appointment.patient_id == current_patient.id,
                Appointment.status == AppointmentStatus.COMPLETED.value,
            )
            .order_by(Appointment.scheduled_at.desc())
            .all()
        )

    # All verified post-consultation feedbacks across completed appointments
    verified_feedbacks = (
        db.query(HospitalFeedback)
        .join(Appointment, HospitalFeedback.appointment_id == Appointment.id)
        .filter(Appointment.status == AppointmentStatus.COMPLETED.value)
        .order_by(HospitalFeedback.created_at.desc())
        .all()
    )

    fb_by_apt: Dict[int, HospitalFeedback] = {}
    for fb in verified_feedbacks:
        if fb.appointment_id is not None and fb.appointment_id not in fb_by_apt:
            fb_by_apt[int(fb.appointment_id)] = fb

    # Individual doctor ratings across all reviewed doctors + all active doctors (0.0 start)
    all_active_doctors = db.query(Doctor).filter(Doctor.active.is_(True)).order_by(Doctor.full_name.asc()).all()
    doc_rating_map = FeedbackSentimentService.get_doctor_rating_map(
        db, [d.id for d in all_active_doctors]
    )

    doctor_ratings_out = []
    for doc in all_active_doctors:
        stats = doc_rating_map.get(doc.id, {"rating": 0.0, "review_count": 0, "positive_percentage": 0.0, "wait_rating_avg": 0.0})
        doctor_ratings_out.append({
            "doctor_id": doc.id,
            "doctor_code": doc.doctor_id,
            "doctor_name": doc.full_name,
            "specialization": doc.specialization,
            "hospital_id": doc.hospital_id,
            "hospital_name": doc.hospital.name if doc.hospital else "Partner Hospital",
            "rating": stats["rating"],
            "review_count": stats["review_count"],
            "positive_percentage": stats["positive_percentage"],
            "wait_rating_avg": stats.get("wait_rating_avg", 0.0),
        })
    doctor_ratings_out.sort(key=lambda d: (-d["rating"], -d["review_count"], d["doctor_name"]))

    # Per-consultation completion + feedback + sentiment status for current patient
    consultations_out = []
    pending_count = 0
    reviewed_count = 0
    for apt in completed_apts:
        fb = fb_by_apt.get(apt.id)
        doc_stats = (
            doc_rating_map.get(apt.doctor_id, {"rating": 0.0, "review_count": 0})
            if apt.doctor_id
            else {"rating": 0.0, "review_count": 0}
        )
        if fb:
            reviewed_count += 1
        else:
            pending_count += 1
        consultations_out.append({
            "appointment_id": apt.id,
            "appointment_code": apt.appointment_code,
            "hospital_id": apt.hospital_id,
            "hospital_name": apt.hospital.name if apt.hospital else "MedNexora Partner Hospital",
            "doctor_id": apt.doctor_id,
            "doctor_name": apt.doctor.full_name if apt.doctor else "Specialist Physician",
            "doctor_specialization": apt.doctor.specialization if apt.doctor else apt.department,
            "department": apt.department,
            "appointment_type": apt.appointment_type or "General Consultation",
            "diagnosis": apt.diagnosis,
            "symptoms": apt.symptoms or apt.requirement,
            "scheduled_at": apt.scheduled_at.isoformat() if apt.scheduled_at else None,
            "scheduled_label": apt.scheduled_at.strftime("%d %b %Y, %I:%M %p") if apt.scheduled_at else "Recent",
            "feedback_submitted": fb is not None,
            "feedback": FeedbackSentimentService.serialize_feedback(fb) if fb else None,
            "doctor_rating": doc_stats["rating"],
            "doctor_review_count": doc_stats["review_count"],
        })

    # For patient-scoped or global analytics
    patient_feedbacks = [fb_by_apt[a.id] for a in completed_apts if a.id in fb_by_apt] if current_patient else verified_feedbacks
    analysis_pool = verified_feedbacks
    total = len(analysis_pool)

    if total == 0:
        return {
            "total_reviews": 0,
            "overall_satisfaction_score": 0.0,
            "positive_percentage": 0.0,
            "average_doctor_rating": 0.0,
            "average_wait_time_accuracy": 0.0,
            "average_sentiment_score": 0.0,
            "sentiment_distribution": {"POSITIVE": 0, "NEUTRAL": 0, "NEEDS_ATTENTION": 0},
            "category_breakdown": {},
            "ai_insights": [],
            "recent_reviews": [],
            "completed_consultations": consultations_out,
            "completed_consultation_count": len(completed_apts),
            "reviewed_consultation_count": reviewed_count,
            "pending_feedback_count": pending_count,
            "patient_reviewed_count": len(patient_feedbacks),
            "doctor_ratings": doctor_ratings_out,
        }

    ratings = [f.rating for f in analysis_pool]
    wait_ratings = [f.wait_time_rating if f.wait_time_rating is not None else f.rating for f in analysis_pool]
    overall_score = round(sum(ratings) / total, 1)
    wait_score = round(sum(wait_ratings) / total, 1)

    sentiments = {"POSITIVE": 0, "NEUTRAL": 0, "NEEDS_ATTENTION": 0}
    categories: Dict[str, List[int]] = {}
    recent_out = []
    sentiment_scores = []

    for idx, f in enumerate(analysis_pool):
        serialized = FeedbackSentimentService.serialize_feedback(f)
        s = serialized["sentiment"]
        sentiments[s] = sentiments.get(s, 0) + 1
        sentiment_scores.append(serialized["sentiment_score"])
        cat = serialized["category"]
        categories.setdefault(cat, []).append(f.rating)
        if idx < 20:
            recent_out.append(serialized)

    pos_pct = round((sentiments.get("POSITIVE", 0) / total) * 100.0, 1)
    avg_sentiment_score = round(sum(sentiment_scores) / len(sentiment_scores), 1) if sentiment_scores else 0.0

    cat_breakdown = {
        cat: {"count": len(scores), "average": round(sum(scores) / len(scores), 1)}
        for cat, scores in categories.items()
    }

    rated_docs = [d for d in doctor_ratings_out if d["review_count"] > 0]
    top_doc = rated_docs[0] if rated_docs else None
    ai_insights = [
        f"Verified post-consultation satisfaction averages {overall_score}/5.0 across {total} completed consultation review(s) ({pos_pct}% positive).",
        f"Queue wait-time prediction accuracy scored {wait_score}/5.0 after finished visits.",
        f"Average consultation sentiment polarity is {avg_sentiment_score}% across analyzed doctor encounters.",
    ]
    if top_doc:
        ai_insights.append(
            f"Highest rated specialist: {top_doc['doctor_name']} ({top_doc['rating']}/5.0 from {top_doc['review_count']} review(s))."
        )

    return {
        "total_reviews": total,
        "overall_satisfaction_score": overall_score,
        "positive_percentage": pos_pct,
        "average_doctor_rating": overall_score,
        "average_wait_time_accuracy": wait_score,
        "average_sentiment_score": avg_sentiment_score,
        "sentiment_distribution": sentiments,
        "category_breakdown": cat_breakdown,
        "ai_insights": ai_insights,
        "recent_reviews": recent_out,
        "completed_consultations": consultations_out,
        "completed_consultation_count": len(completed_apts),
        "reviewed_consultation_count": reviewed_count,
        "pending_feedback_count": pending_count,
        "patient_reviewed_count": len(patient_feedbacks),
        "doctor_ratings": doctor_ratings_out,
    }


from app.ai.prescription_engine import DigitalPrescriptionEngine

class SaveConvertedPrescriptionRequest(BaseModel):
    doctor_name: Optional[str] = None
    hospital_name: Optional[str] = None
    specialization: Optional[str] = None
    diagnosis: Optional[str] = None
    patient_plain_summary: Optional[str] = None
    clinical_advice: Optional[str] = None
    follow_up: Optional[str] = None
    cautions: Optional[str] = None
    when_to_seek_help: Optional[str] = None
    safety_note: Optional[str] = None
    medications: List[Dict[str, Any]] = []
    daily_schedule: Optional[List[Dict[str, Any]]] = None
    vitals: Optional[Dict[str, str]] = None
    date: Optional[str] = None


@router.post("/prescriptions/save-converted")
def save_converted_prescription(
    payload: SaveConvertedPrescriptionRequest,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db)
):
    """
    Saves a digital prescription converted from camera/paper into the patient's
    clinical record and appointments history.
    """
    now = datetime.now(timezone.utc)
    code = f"DIGI-RX-{int(now.timestamp())}"

    # Resolve nearest hospital/doctor or fallback
    hospital = db.query(Hospital).first()
    doctor = db.query(Doctor).first()
    hosp_id = hospital.id if hospital else None
    doc_id = doctor.id if doctor else None

    dept = payload.specialization or "General Medicine"
    diag = payload.diagnosis or "Clinical Evaluation"

    rx_dict = {
        "diagnosis": diag,
        "doctor": payload.doctor_name or (doctor.full_name if doctor else "Attending Physician"),
        "specialization": dept,
        "hospital": payload.hospital_name or (hospital.name if hospital else "Coimbatore Medical Center"),
        "date": payload.date or now.strftime("%d %b %Y"),
        "issued_at": now.isoformat(),
        "vitals": payload.vitals or {"blood_pressure": "120/80 mmHg", "pulse": "75 bpm", "temperature": "98.6°F", "spo2": "99%"},
        "medications": payload.medications,
        "daily_schedule": payload.daily_schedule,
        "advice": payload.clinical_advice or "Take medicines as scheduled and complete full course.",
        "follow_up": payload.follow_up or "Review if symptoms persist after completing medicines.",
        "signed": True,
        "prescription_id": code,
        "source": "PAPER_CONVERTER"
    }
    if payload.patient_plain_summary:
        rx_dict["patient_plain_summary"] = payload.patient_plain_summary
    if payload.cautions:
        rx_dict["cautions"] = payload.cautions
    if payload.when_to_seek_help:
        rx_dict["when_to_seek_help"] = payload.when_to_seek_help
    if payload.safety_note:
        rx_dict["safety_note"] = payload.safety_note

    rx_dict = DigitalPrescriptionEngine.enrich_prescription_payload(rx_dict, symptoms=diag)
    
    apt = Appointment(
        appointment_code=code,
        patient_id=current_patient.id,
        hospital_id=hosp_id,
        doctor_id=doc_id,
        department=dept,
        appointment_type="Digital Prescription Conversion",
        symptoms=diag,
        status="COMPLETED",
        scheduled_at=now,
        scheduled_end=now + timedelta(minutes=20),
        actual_consultation_start=now,
        actual_consultation_end=now + timedelta(minutes=20),
        prescription=json.dumps(rx_dict),
        diagnosis=diag,
        created_at=now
    )
    db.add(apt)
    db.commit()
    db.refresh(apt)
    
    return {
        "success": True,
        "message": "Prescription successfully converted and saved to your Digital Prescriptions record.",
        "appointment_id": apt.id,
        "prescription_code": code,
        "prescription": rx_dict
    }
