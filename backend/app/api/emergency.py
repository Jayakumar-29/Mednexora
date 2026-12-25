from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_patient, get_optional_patient
from app.database.session import get_db
from app.models.appointment import EmergencyArrivalStatus, EmergencyCase
from app.models.user import Patient
from app.schemas.appointment import EmergencyCaseCreateRequest, EmergencyCaseOut
from app.services.emergency_service import (
    EMERGENCY_CATEGORIES,
    EMERGENCY_STATUSES,
    EmergencyService,
)
from app.services.hospital_service import HospitalService

router = APIRouter(prefix="/emergency", tags=["Emergency Management"])


class EmergencyDocMeta(BaseModel):
    name: str
    content_type: str = "application/pdf"
    size_bytes: int = 0
    summary_note: Optional[str] = ""


class EmergencyRequestSubmitPayload(BaseModel):
    hospital_id: int
    patient_name: str = Field(..., min_length=2, max_length=150)
    patient_phone: str = Field(..., min_length=6, max_length=30)
    emergency_category: str = "Other Medical Emergency"
    patient_symptoms: str = Field(..., min_length=2, max_length=2000)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_address: Optional[str] = None
    medical_history: Optional[str] = None
    allergies: Optional[str] = None
    uploaded_documents: List[EmergencyDocMeta] = []


class EmergencyCancelPayload(BaseModel):
    reason: Optional[str] = "Cancelled by patient"


def _serialize_emergency(ec: EmergencyCase) -> dict:
    return {
        "id": ec.id,
        "case_id": ec.case_id,
        "patient_id": ec.patient_id,
        "hospital_id": ec.hospital_id,
        "hospital_name": ec.hospital.name if ec.hospital else "Emergency Trauma Center",
        "patient_name": ec.patient_name,
        "patient_phone": ec.patient_phone,
        "patient_symptoms": ec.patient_symptoms,
        "latitude": ec.latitude,
        "longitude": ec.longitude,
        "location_address": ec.location_address,
        "arrival_status": ec.arrival_status,
        "priority": ec.priority,
        "created_at": ec.created_at,
        "acknowledged_at": ec.acknowledged_at,
        "assigned_doctor_name": ec.assigned_doctor.full_name if ec.assigned_doctor else None,
    }


@router.get("/categories")
def get_emergency_categories():
    """Returns all 16 selectable emergency categories, descriptions, departments & 112 notice."""
    return {
        "helpline_national": EmergencyService.NATIONAL_HELPLINE,
        "helpline_ambulance": EmergencyService.AMBULANCE_HELPLINE,
        "disclaimer": EmergencyService.SAFETY_DISCLAIMER,
        "severity_note": "Selecting a category alerts emergency staff and relevant specialty departments, but does not alone determine clinical urgency.",
        "statuses": EMERGENCY_STATUSES,
        "categories": EMERGENCY_CATEGORIES,
    }


@router.get("/nearby-hospitals")
def discover_emergency_hospitals(
    lat: Optional[float] = Query(None, description="Patient Latitude"),
    lon: Optional[float] = Query(None, description="Patient Longitude"),
    category: Optional[str] = Query(None, description="Emergency category name or ID"),
    radius_meters: int = Query(30000, ge=1000, le=100000),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """GPS-based nearby emergency hospital discovery with verified/unverified honesty."""
    return EmergencyService.discover_nearby_emergency_hospitals(
        db=db,
        lat=lat,
        lon=lon,
        category=category,
        radius_meters=radius_meters,
        limit=limit,
    )


@router.post("/requests")
def create_emergency_request(
    payload: EmergencyRequestSubmitPayload,
    optional_patient: Optional[Patient] = Depends(get_optional_patient),
    db: Session = Depends(get_db),
):
    """Submit an Emergency Request to a chosen MedNexora hospital (starts in REQUESTED status)."""
    ec = EmergencyService.submit_emergency_request(
        db=db,
        hospital_id=payload.hospital_id,
        patient_name=payload.patient_name,
        patient_phone=payload.patient_phone,
        emergency_category=payload.emergency_category,
        patient_symptoms=payload.patient_symptoms,
        patient_id=optional_patient.id if optional_patient else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_address=payload.location_address,
        medical_history=payload.medical_history,
        allergies=payload.allergies,
        uploaded_documents=[d.model_dump() for d in payload.uploaded_documents],
        actor_user_id=optional_patient.user_id if optional_patient else None,
        actor_role="patient",
    )
    return EmergencyService.serialize_emergency(db, ec, include_clinical=True)


@router.get("/my")
def get_my_emergency_requests(
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    """Lists authenticated patient's emergency requests & timeline."""
    cases = (
        db.query(EmergencyCase)
        .options(joinedload(EmergencyCase.hospital), joinedload(EmergencyCase.assigned_doctor))
        .filter(EmergencyCase.patient_id == current_patient.id)
        .order_by(EmergencyCase.created_at.desc())
        .all()
    )
    return [EmergencyService.serialize_emergency(db, ec, include_clinical=True) for ec in cases]


@router.get("/requests/{case_id}")
def get_emergency_request_tracking(
    case_id: str,
    db: Session = Depends(get_db),
):
    """Retrieves full emergency status tracking & chronological history by Emergency ID."""
    ec = (
        db.query(EmergencyCase)
        .options(joinedload(EmergencyCase.hospital), joinedload(EmergencyCase.assigned_doctor))
        .filter(EmergencyCase.case_id == case_id)
        .first()
    )
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency request not found.")
    EmergencyService.check_and_escalate(db, ec, force=False)
    return EmergencyService.serialize_emergency(db, ec, include_clinical=False)


@router.post("/requests/{case_id}/escalate")
def escalate_emergency_request(
    case_id: str,
    db: Session = Depends(get_db),
):
    """Manually or automatically escalates an unacknowledged emergency request to on-duty hospital staff."""
    ec = db.query(EmergencyCase).filter(EmergencyCase.case_id == case_id).first()
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency request not found.")
    escalated = EmergencyService.check_and_escalate(db, ec, force=True)
    return {
        "success": True,
        "escalated": escalated,
        "escalation_level": getattr(ec, "escalation_level", 0) or 0,
        "case": EmergencyService.serialize_emergency(db, ec, include_clinical=False),
    }


@router.post("/requests/{case_id}/cancel")
def cancel_emergency_request(
    case_id: str,
    payload: EmergencyCancelPayload,
    optional_patient: Optional[Patient] = Depends(get_optional_patient),
    db: Session = Depends(get_db),
):
    """Allows a patient to cancel an open emergency request if situation changed."""
    ec = db.query(EmergencyCase).filter(EmergencyCase.case_id == case_id).first()
    if not ec:
        raise HTTPException(status_code=404, detail="Emergency request not found.")
    if ec.patient_id and optional_patient and ec.patient_id != optional_patient.id:
        raise HTTPException(status_code=403, detail="Unauthorized to cancel another patient's emergency request.")
    EmergencyService.update_emergency_lifecycle(
        db=db,
        ec=ec,
        new_status="CANCELLED",
        actor_user_id=optional_patient.user_id if optional_patient else None,
        actor_role="patient",
        note=payload.reason or "Cancelled by patient",
        recalculate_queue=True,
    )
    return EmergencyService.serialize_emergency(db, ec, include_clinical=False)


# --- Legacy backward-compatible endpoints preserved ---

@router.post("/trigger", response_model=EmergencyCaseOut)
def trigger_emergency(
    payload: EmergencyCaseCreateRequest,
    optional_patient: Optional[Patient] = Depends(get_optional_patient),
    db: Session = Depends(get_db),
):
    """Backward-compatible emergency trigger endpoint."""
    ec = EmergencyService.submit_emergency_request(
        db=db,
        hospital_id=payload.hospital_id,
        patient_name=payload.patient_name,
        patient_phone=payload.patient_phone,
        emergency_category="Other Medical Emergency",
        patient_symptoms=payload.patient_symptoms,
        patient_id=optional_patient.id if optional_patient else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_address=payload.location_address,
        actor_user_id=optional_patient.user_id if optional_patient else None,
        actor_role="patient",
    )
    return _serialize_emergency(ec)


@router.get("/active", response_model=List[EmergencyCaseOut])
def get_active_emergencies(
    hospital_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    query = db.query(EmergencyCase).filter(
        EmergencyCase.arrival_status.notin_(["COMPLETED", "Completed", "CANCELLED", "Discharged", "TRANSFERRED", "Transferred"])
    )
    if hospital_id:
        query = query.filter(EmergencyCase.hospital_id == hospital_id)
    cases = query.order_by(EmergencyCase.created_at.desc()).all()
    return [_serialize_emergency(c) for c in cases]


@router.post("/acknowledge/{case_id}")
def acknowledge_emergency(
    case_id: str,
    db: Session = Depends(get_db),
):
    ec = db.query(EmergencyCase).filter(EmergencyCase.case_id == case_id).first()
    if not ec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Emergency case not found.")
    EmergencyService.update_emergency_lifecycle(
        db=db,
        ec=ec,
        new_status="ACKNOWLEDGED",
        actor_user_id=None,
        actor_role="doctor",
        note="Emergency desk acknowledged arrival request.",
        recalculate_queue=False,
    )
    return {
        "success": True,
        "message": f"Emergency {case_id} acknowledged by trauma team.",
        "arrival_status": ec.arrival_status,
    }


@router.get("/hospitals")
def get_emergency_hospitals(
    lat: Optional[float] = Query(None, description="Patient Latitude"),
    lon: Optional[float] = Query(None, description="Patient Longitude"),
    limit: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    return HospitalService.get_nearby_hospitals(
        db=db,
        lat=lat,
        lon=lon,
        emergency_only=True,
        limit=limit,
    )
