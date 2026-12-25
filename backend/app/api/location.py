from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, get_current_patient
from app.database.session import get_db
from app.models.user import User, Patient, PatientLocation
from app.schemas.hospital import HospitalOut
from app.schemas.location import LocationUpdateRequest, LocationResponse
from app.services.hospital_service import HospitalService

router = APIRouter(prefix="/location", tags=["Location"])


@router.post("", response_model=LocationResponse)
def update_patient_location(
    loc: LocationUpdateRequest,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db)
):
    """
    Save the patient's detected browser location or manually entered location.
    Updates the patient profile coordinates and address string.
    """
    location_name = loc.address or loc.city or f"{loc.latitude:.4f}, {loc.longitude:.4f}"
    
    current_patient.latitude = loc.latitude
    current_patient.longitude = loc.longitude
    current_patient.location = location_name
    db.add(PatientLocation(
        patient_id=current_patient.id, latitude=loc.latitude, longitude=loc.longitude,
        accuracy=loc.accuracy, address=location_name,
        captured_at=(datetime.fromtimestamp(loc.timestamp / 1000, tz=timezone.utc) if loc.timestamp else datetime.now(timezone.utc))
    ))

    db.commit()
    db.refresh(current_patient)

    return LocationResponse(
        success=True,
        message="Patient location successfully recorded.",
        latitude=current_patient.latitude,
        longitude=current_patient.longitude,
        location_name=location_name
    )


@router.get("/nearby-hospitals", response_model=List[HospitalOut])
def get_location_nearby_hospitals(
    lat: Optional[float] = Query(None),
    lon: Optional[float] = Query(None),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db)
):
    """
    Helper endpoint returning nearby hospitals sorted by distance from the coordinates provided.
    """
    return HospitalService.get_nearby_hospitals(
        db=db,
        lat=lat,
        lon=lon,
        emergency_only=False,
        limit=limit
    )
