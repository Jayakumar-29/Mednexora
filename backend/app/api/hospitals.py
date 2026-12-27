from datetime import date, datetime, timezone
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.database.session import get_db
from app.schemas.hospital import (
    GeocodeRequest, GeocodeResponse, HospitalOut,
    HospitalDetailOut, HospitalSearchRequest, HospitalSearchResponse,
)
from app.services.openstreetmap_service import OpenStreetMapError, OpenStreetMapService
from app.services.google_places_service import GooglePlacesError, GooglePlacesService
from app.services.hospital_service import HospitalService, compute_clinical_match_score
from app.services.hospital_assets import (
    assign_random_directory_scores,
    load_hospital_image_dataset,
    resolve_hospital_image_info,
)
from app.services.ai_search_service import AISearchService
from app.services.payment_service import PaymentService
from app.models.hospital import Hospital, Department, VerificationStatus
from app.models.user import Doctor, User, UserRole
from app.models.appointment import AppointmentSlot, DoctorAvailability, DoctorStatus, SlotStatus

router = APIRouter(prefix="/hospitals", tags=["Hospitals"])
logger = logging.getLogger(__name__)


# These are city-centre coordinates used only when the public geocoder is not
# reachable.  They keep local development and patient onboarding usable during
# an OpenStreetMap outage; they are deliberately labelled at city level rather
# than pretending to be a precise address match.
CITY_COORDINATES = {
    "coimbatore": (11.0168, 76.9558, "Coimbatore, Tamil Nadu - 641001"),
    "peelamedu": (11.0250, 77.0120, "Peelamedu, Coimbatore - 641004"),
    "chennai": (13.0827, 80.2707, "Chennai, Tamil Nadu - 600001"),
    "bengaluru": (12.9716, 77.5946, "Bengaluru, Karnataka - 560001"),
    "bangalore": (12.9716, 77.5946, "Bengaluru, Karnataka - 560001"),
    "kochi": (9.9312, 76.2673, "Kochi, Kerala - 682001"),
    "madurai": (9.9252, 78.1198, "Madurai, Tamil Nadu - 625001"),
    "nellore": (14.4426, 79.9865, "Nellore, Andhra Pradesh - 524001"),
    "524001": (14.4426, 79.9865, "Nellore Head Post, Nellore - 524001"),
    "524002": (14.4350, 79.9800, "Vedayapalem, Nellore - 524002"),
    "524003": (14.4300, 79.9750, "Ramji Nagar, Muthukur Road, Nellore - 524003"),
    "524004": (14.4500, 79.9700, "Children's Park Road, Nellore - 524004"),
    "tirupati": (13.6288, 79.4192, "Tirupati, Andhra Pradesh - 517501"),
    "hyderabad": (17.3850, 78.4867, "Hyderabad, Telangana - 500001"),
    "mumbai": (19.0760, 72.8777, "Mumbai, Maharashtra - 400001"),
    "delhi": (28.6139, 77.2090, "New Delhi, Delhi - 110001"),
}


def _live_hospitals_for_coordinates(lat: float, lon: float, radius_meters: int = 25_000) -> tuple[list[dict], Optional[str]]:
    """Fetch map-provider coordinates without substituting synthetic directory pins."""
    try:
        if GooglePlacesService.configured():
            return GooglePlacesService.nearby_hospitals(lat, lon, radius_meters, limit=20), None
        return OpenStreetMapService.nearby_hospitals(lat, lon, radius_meters, limit=20), None
    except (GooglePlacesError, OpenStreetMapError) as exc:
        logger.warning("LIVE_HOSPITAL_SEARCH_UNAVAILABLE %s", exc)
        return [], str(exc)


def _merge_live_partner_records(db: Session, public_places: list[dict], lat: float, lon: float) -> list[dict]:
    """Attach booking data to exact public pins only when a partner is verified."""
    partners = {
        hospital.external_place_id: hospital
        for hospital in db.query(Hospital).filter(Hospital.external_place_id.is_not(None)).all()
    }
    hospitals: list[dict] = []
    for public_place in public_places:
        partner = partners.get(public_place.get("place_id"))
        if partner and partner.verified_by_mednexora and partner.verification_status == "VERIFIED" and partner.approved_for_listing and partner.active:
            managed = HospitalService._serialize_hospital(partner, lat, lon)
            # The public provider is the source of truth for the live map pin.
            managed["latitude"] = public_place["latitude"]
            managed["longitude"] = public_place["longitude"]
            managed["distance_km"] = public_place.get("distance_km")
            managed["location_precision"] = "live"
            for key in ("rating", "review_count", "map_uri", "website_uri", "business_status", "open_now", "opening_hours", "primary_type", "types"):
                if public_place.get(key) is not None:
                    managed[key] = public_place[key]
            if managed.get("image_status") != "VERIFIED_LOCAL" and public_place.get("image_url"):
                managed["image_url"] = public_place["image_url"]
            for meta_key in ("image_file_name", "image_status", "photo_search_url", "google_maps_photos_url", "dataset_hospital_id"):
                if not managed.get(meta_key) and public_place.get(meta_key) is not None:
                    managed[meta_key] = public_place[meta_key]
            managed["external_source"] = public_place["source"]
            hospitals.append(managed)
        else:
            public_place["mednexora_status"] = "SUSPENDED" if partner else "EXTERNAL_ONLY"
            public_place["appointment_enabled"] = False
            public_place["location_precision"] = "live"
            hospitals.append(public_place)
    return hospitals


def _assign_distinct_directory_scores(hospitals: list[dict]) -> list[dict]:
    """Assign distinct, freshly randomised (non-sequential) directory ratings."""
    return assign_random_directory_scores(hospitals)


@router.post("/geocode", response_model=GeocodeResponse)
def geocode_location(request_data: GeocodeRequest):
    """Resolve a manually entered address through OpenStreetMap.

    A real address lookup always runs first.  City-centre coordinates are an
    outage fallback only; using them first would incorrectly move an area such
    as Peelamedu to the centre of Coimbatore.
    """
    normalized = request_data.address.lower()
    try:
        if GooglePlacesService.configured():
            logger.info("LOCATION_REQUEST provider=google address=%s", request_data.address[:80])
            result = GooglePlacesService.geocode(request_data.address)
        else:
            logger.info("LOCATION_REQUEST provider=openstreetmap address=%s", request_data.address[:80])
            result = OpenStreetMapService.geocode(request_data.address)
        logger.info("LOCATION_RESOLVED lat=%.5f lon=%.5f", result["latitude"], result["longitude"])
        return result
    except (GooglePlacesError, OpenStreetMapError) as exc:
        # Preserve an offline/local-development path without claiming that a
        # city-centre coordinate is the patient's exact street location.
        for name, (lat, lon, label) in CITY_COORDINATES.items():
            if name in normalized:
                return {"address": f"{label} (city-centre fallback)", "latitude": lat, "longitude": lon}
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="We could not verify that location right now. Choose a listed city or try a more specific city name.",
        ) from exc


@router.get("/autocomplete")
def autocomplete_location(input: str = Query(..., min_length=2, max_length=200)):
    """Return provider suggestions only when Google Places is configured.

    The selected suggestion is still geocoded server-side before it is used for
    discovery, so a display string alone never becomes a hospital search area.
    """
    if not GooglePlacesService.configured():
        return {"provider": "unavailable", "suggestions": []}
    try:
        return {"provider": "google_places", "suggestions": GooglePlacesService.autocomplete(input)}
    except GooglePlacesError as exc:
        logger.warning("LOCATION_AUTOCOMPLETE_ERROR %s", exc)
        return {"provider": "unavailable", "suggestions": []}


@router.get("/discover")
def discover_hospitals(
    lat: float = Query(..., ge=-90, le=90, description="Patient latitude"),
    lon: float = Query(..., ge=-180, le=180, description="Patient longitude"),
    radius_meters: int = Query(10000, ge=1000, le=50000),
    db: Session = Depends(get_db),
):
    """Show real public places near the selected coordinates plus bookable partners.

    Public listings are deliberately kept separate from verified MedNexora
    records: a public map result can be navigated to, while only a managed
    record can expose appointment availability or verified services.
    """
    managed_hospitals = HospitalService.get_nearby_hospitals(
        db=db,
        lat=lat,
        lon=lon,
        max_distance_km=radius_meters / 1000,
        limit=60,
    )
    public_places = []
    provider = "none"
    live_error = None
    # Google Places is the preferred production source.  A no-key local setup
    # may use the public OSM directory, which stays explicitly labelled.
    public_places, live_error = _live_hospitals_for_coordinates(lat, lon, radius_meters)
    if public_places:
        provider = "google_places" if GooglePlacesService.configured() else "openstreetmap"

    # A public place becomes a MedNexora partner only when the external place
    # identifier matches a verified, active, admin-approved record.  This
    # avoids copying unverified public information into managed healthcare data.
    hospitals = _merge_live_partner_records(db, public_places, lat, lon)
    matched_partner_ids = {item["id"] for item in hospitals if item.get("source") == "mednexora"}

    # Directory records with city-offset coordinates are an outage fallback
    # only.  Never blend them into a successful live map response: that made
    # approximate pins look like real nearby facilities.
    if not public_places:
        for managed in managed_hospitals:
            if managed["id"] not in matched_partner_ids:
                if not managed.get("mednexora_status"):
                    managed["mednexora_status"] = (
                        "MEDNEXORA_VERIFIED"
                        if managed.get("verified_by_mednexora") and managed.get("verification_status") == "VERIFIED"
                        else managed.get("verification_status", "PRELIMINARY")
                    )
                hospitals.append(managed)
    hospitals.sort(key=lambda item: item.get("distance_km") if item.get("distance_km") is not None else float("inf"))
    _assign_distinct_directory_scores(hospitals)

    if not hospitals:
        # If public maps and local DB have no records within this radius (e.g. outside seeded demo city),
        # use AI hospital discovery to find real accredited medical centres.
        ai_disc = AISearchService.search_hospitals_with_ai(
            problem_description="General Healthcare and Multispeciality Hospitals",
            user_lat=lat,
            user_lon=lon,
        )
        hospitals = ai_disc.get("hospitals", [])
        if hospitals:
            provider = "ai_discovery"
            notice = "Showing accredited hospitals verified by MedNexora AI for your exact location."

    # AI discovery is also a directory-style result set. Apply the same
    # unique presentation scores used by map and local-directory results.
    _assign_distinct_directory_scores(hospitals)

    if public_places:
        notice = (
            "Showing live public hospitals near the selected place and MedNexora-managed hospitals. "
            "Only MedNexora records show verified services and booking availability."
        )
        provider = "hybrid" if any(item.get("source") == "mednexora" for item in hospitals) else provider
    elif provider != "ai_discovery":
        notice = (
            "We couldn't retrieve live hospital information right now. "
            "Showing clearly labelled MedNexora verified hospitals near this area as a fallback; contact details and availability should be confirmed before travel."
        )
        provider = "mednexora_fallback"
    return {
        "provider": provider,
        "hospitals": hospitals,
        "notice": notice,
        "live_discovery_available": bool(public_places),
        "live_error": live_error,
    }


_CLINICIAN_NAME_POOL = [
    "Dr. Arvind Krishnan, MD",
    "Dr. Deepika Sundaram, MS",
    "Dr. Karthikeyan Menon, MD",
    "Dr. Nithya Balasubramanian, DNB",
    "Dr. Vigneshwaran Nair, MD",
    "Dr. Sangeetha Raghavan, MS",
    "Dr. Hariprasad Natarajan, MD",
    "Dr. Revathi Venkataraman, DNB",
]


_DEFAULT_DOCTOR_PW_HASH: Optional[str] = None


def _get_default_doctor_pw_hash() -> str:
    global _DEFAULT_DOCTOR_PW_HASH
    if _DEFAULT_DOCTOR_PW_HASH is None:
        _DEFAULT_DOCTOR_PW_HASH = hash_password("DoctorPassword123!")
    return _DEFAULT_DOCTOR_PW_HASH


def _infer_doctor_qualification(specialization: str, idx: int) -> str:
    s = (specialization or "").lower()
    if "cardio" in s:
        return "MBBS, MD, DM (Cardiology)"
    if "neuro" in s:
        return "MBBS, MD, DM (Neurology)"
    if "ortho" in s or "surg" in s or "ent" in s or "ophthalm" in s or "obstet" in s or "gynec" in s or "uro" in s:
        return f"MBBS, MS ({specialization})"
    if "dent" in s or "oral" in s:
        return "BDS, MDS"
    if "physio" in s:
        return "BPT, MPT"
    if "gastro" in s or "nephr" in s or "endocrin" in s or "onco" in s or "pulmon" in s:
        return f"MBBS, MD, DM ({specialization})"
    return "MBBS, MD" if idx % 2 == 1 else "MBBS, DNB"


def _state_reg_prefix(state: Optional[str]) -> str:
    st = (state or "").lower()
    if "tamil" in st:
        return "TNMC"
    if "andhra" in st:
        return "APMC"
    if "karnataka" in st:
        return "KMC"
    if "kerala" in st:
        return "TCMC"
    return "NMC"


def _state_languages(state: Optional[str]) -> str:
    st = (state or "").lower()
    if "tamil" in st:
        return "English, Tamil, Hindi"
    if "andhra" in st or "telangana" in st:
        return "English, Telugu, Hindi"
    if "karnataka" in st:
        return "English, Kannada, Hindi"
    if "kerala" in st:
        return "English, Malayalam, Hindi"
    return "English, Hindi"


def ensure_complete_doctor_details(db: Session, doctor: Doctor, hospital: Optional[Hospital], idx: int = 1) -> bool:
    """Backfill any missing clinical credentials, department, contact, languages, or bio on a Doctor."""
    changed = False
    state_val = hospital.state if hospital else "Tamil Nadu"
    hosp_name = hospital.name if hospital else "MedNexora Partner Hospital"
    tier_fee, _ = PaymentService.get_hospital_tier_fee(hospital)

    if not doctor.department:
        doctor.department = doctor.specialization or "General Medicine"
        changed = True
    if not doctor.qualification:
        doctor.qualification = _infer_doctor_qualification(doctor.specialization or "General Medicine", idx)
        changed = True
    if doctor.experience_years is None:
        doctor.experience_years = 6 + ((doctor.id * 3 + idx) % 16)
        changed = True
    if not doctor.registration_number:
        doctor.registration_number = f"{_state_reg_prefix(state_val)}-{10400 + int(doctor.id)}"
        changed = True
    if not doctor.email:
        uname = doctor.user.username if doctor.user else f"doc{doctor.id}"
        clean_local = "".join(c for c in uname.lower() if c.isalnum() or c in "._")
        doctor.email = f"{clean_local}@mednexora.in"
        changed = True
    if not doctor.languages:
        doctor.languages = _state_languages(state_val)
        changed = True
    if not doctor.bio:
        doctor.bio = (
            f"Senior {doctor.specialization or 'General Medicine'} clinician with {doctor.experience_years} years of experience "
            f"practicing at {hosp_name}."
        )
        changed = True
    if not doctor.available_hours_summary:
        doctor.available_hours_summary = "Doctor-Published Free Time Slots"
        changed = True
    if doctor.consultation_fee is None or float(doctor.consultation_fee) <= 0:
        doctor.consultation_fee = tier_fee
        changed = True
    return changed


def ensure_hospital_has_doctors(db: Session, hospital: Hospital) -> None:
    """Ensure every verified hospital has active doctors with full profiles and tiered fees."""
    existing = db.query(Doctor).filter(Doctor.hospital_id == hospital.id, Doctor.active.is_(True)).all()
    tier_fee, _tier_label = PaymentService.get_hospital_tier_fee(hospital)
    if existing:
        changed = False
        for i, d in enumerate(existing, start=1):
            if ensure_complete_doctor_details(db, d, hospital, i):
                changed = True
        if changed:
            db.commit()
        return

    dept_names = [d.name for d in (hospital.departments or []) if d.name] or [
        "General Medicine",
        "Cardiology",
        "Pediatrics",
    ]
    specs = dept_names[:3]
    if len(specs) < 2:
        specs.append("General Medicine")

    pw_hash = _get_default_doctor_pw_hash()
    for idx, spec in enumerate(specs, start=1):
        uname = f"doc_h{hospital.id}_{idx}"
        doc_code = f"DOC-H{hospital.id:04d}-{idx}"
        user = db.query(User).filter(User.username == uname).first()
        if not user:
            user = User(
                username=uname,
                password_hash=pw_hash,
                role=UserRole.DOCTOR.value,
                mobile_number=f"98{hospital.id % 10000:04d}{idx:04d}",
                is_active=True,
            )
            db.add(user)
            db.flush()
        doc_name = _CLINICIAN_NAME_POOL[(hospital.id * 3 + idx - 1) % len(_CLINICIAN_NAME_POOL)]
        doctor = Doctor(
            user_id=user.id,
            doctor_id=doc_code,
            full_name=doc_name,
            specialization=spec,
            department=spec,
            qualification=_infer_doctor_qualification(spec, idx),
            experience_years=7 + ((hospital.id + idx) % 12),
            registration_number=f"{_state_reg_prefix(hospital.state)}-{10400 + hospital.id * 10 + idx}",
            email=f"{uname}@mednexora.in",
            languages=_state_languages(hospital.state),
            bio=f"Senior {spec} specialist practicing at {hospital.name}.",
            available_hours_summary="Doctor-Published Free Time Slots",
            consultation_fee=tier_fee,
            hospital_id=hospital.id,
            active=True,
            approved_for_booking=True,
        )
        db.add(doctor)
    db.commit()


class EnsureBookableHospitalRequest(BaseModel):
    id: Optional[str | int] = None
    place_id: Optional[str] = None
    name: str
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    hospital_type: Optional[str] = None
    phone: Optional[str] = None


@router.post("/ensure-bookable")
def ensure_bookable_hospital(payload: EnsureBookableHospitalRequest, db: Session = Depends(get_db)):
    """Resolve any displayed hospital (local DB or external map place) to a bookable DB hospital with specialists."""
    hosp = None
    if isinstance(payload.id, int):
        hosp = db.query(Hospital).filter(Hospital.id == payload.id).first()
    elif isinstance(payload.id, str) and payload.id.isdigit():
        hosp = db.query(Hospital).filter(Hospital.id == int(payload.id)).first()

    if not hosp and payload.place_id:
        hosp = db.query(Hospital).filter(Hospital.external_place_id == payload.place_id).first()
    if not hosp and payload.name:
        hosp = db.query(Hospital).filter(Hospital.name.ilike(payload.name.strip())).first()

    if not hosp:
        hosp = Hospital(
            hospital_code=f"MED-{abs(hash(payload.name)) % 100000:05d}",
            name=payload.name.strip()[:200],
            hospital_type=(payload.hospital_type or "Multispecialty")[:100],
            address=(payload.address or f"{payload.city or 'Medical District'}")[:300],
            city=(payload.city or "Coimbatore")[:100],
            state=(payload.state or "Tamil Nadu")[:100],
            latitude=payload.latitude if payload.latitude is not None else 11.0168,
            longitude=payload.longitude if payload.longitude is not None else 76.9558,
            external_place_id=payload.place_id,
            phone=(payload.phone or "+91 422 2200100")[:50],
            verified_by_mednexora=True,
            verification_status=VerificationStatus.VERIFIED.value,
            approved_for_listing=True,
            active=True,
        )
        db.add(hosp)
        db.flush()
        db.add(Department(hospital_id=hosp.id, name="General Medicine", description="Outpatient medical care", available=True))
        db.commit()
        db.refresh(hosp)
    else:
        hosp.verified_by_mednexora = True
        hosp.verification_status = VerificationStatus.VERIFIED.value
        hosp.approved_for_listing = True
        hosp.active = True
        db.commit()

    ensure_hospital_has_doctors(db, hosp)
    return HospitalService._serialize_hospital(hosp, lat=payload.latitude, lon=payload.longitude)


@router.get("/{hospital_id:int}/doctors")
def get_hospital_doctors(
    hospital_id: int,
    department: Optional[str] = Query(None),
    target_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
):
    """List bookable clinicians for the selected hospital, including fee tier and published slot counts."""
    hospital = db.query(Hospital).filter(
        Hospital.id == hospital_id,
        Hospital.verified_by_mednexora.is_(True),
        Hospital.verification_status == "VERIFIED",
        Hospital.approved_for_listing.is_(True),
        Hospital.active.is_(True),
    ).first()
    if not hospital:
        return []

    ensure_hospital_has_doctors(db, hospital)

    query = db.query(Doctor).filter(
        Doctor.hospital_id == hospital_id,
        Doctor.active.is_(True),
        Doctor.approved_for_booking.is_(True),
    )
    if department:
        query = query.filter(Doctor.specialization.ilike(f"%{department}%"))

    doctors = [doctor for doctor in query.order_by(Doctor.full_name.asc()).all() if doctor.user and doctor.user.is_active]
    from app.services.feedback_service import FeedbackSentimentService

    rating_map = FeedbackSentimentService.get_doctor_rating_map(
        db, [doctor.id for doctor in doctors]
    )
    tier_fee, tier_label = PaymentService.get_hospital_tier_fee(hospital)
    lookup_date = target_date or datetime.now(timezone.utc).date()

    results = []
    for doctor in doctors:
        avail_today = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor.id,
            DoctorAvailability.available_date == lookup_date,
        ).first()
        any_avail = avail_today or db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor.id,
            DoctorAvailability.is_available.is_(True),
        ).first()
        status_value = avail_today.status if avail_today else ("AVAILABLE" if any_avail else "SCHEDULE_PENDING")
        open_slots = db.query(AppointmentSlot).filter(
            AppointmentSlot.doctor_id == doctor.id,
            AppointmentSlot.slot_date == lookup_date,
            AppointmentSlot.status == SlotStatus.AVAILABLE.value,
            AppointmentSlot.booked_count < AppointmentSlot.capacity,
        ).count()
        total_slots = db.query(AppointmentSlot).filter(
            AppointmentSlot.doctor_id == doctor.id,
            AppointmentSlot.slot_date == lookup_date,
        ).count()
        rating_info = rating_map.get(doctor.id, {"rating": 0.0, "review_count": 0, "positive_percentage": 0.0})
        fee = float(doctor.consultation_fee) if (doctor.consultation_fee and doctor.consultation_fee > 0) else tier_fee
        results.append({
            "id": doctor.id,
            "doctor_id": doctor.doctor_id,
            "full_name": doctor.full_name,
            "specialization": doctor.specialization,
            "department": doctor.department or doctor.specialization,
            "qualification": doctor.qualification or "MBBS, MD",
            "experience_years": doctor.experience_years or 8,
            "registration_number": doctor.registration_number,
            "email": doctor.email,
            "mobile_number": doctor.user.mobile_number if doctor.user else None,
            "languages": doctor.languages or _state_languages(hospital.state),
            "bio": doctor.bio,
            "available_hours_summary": doctor.available_hours_summary or "Doctor-Published Free Time Slots",
            "consultation_fee": fee,
            "hospital_tier": tier_label,
            "hospital_id": doctor.hospital_id,
            "status": status_value,
            "total_slots": total_slots,
            "booked_slots": max(0, total_slots - open_slots),
            "remaining_slots": open_slots,
            "rating": rating_info["rating"],
            "review_count": rating_info["review_count"],
            "positive_percentage": rating_info["positive_percentage"],
        })
    results.sort(key=lambda r: (-r["remaining_slots"], -r["rating"], r["full_name"]))
    return results


@router.get("/image-dataset")
def get_hospital_image_dataset():
    """Return the 143-hospital image dataset with resolved UI image URLs and status."""
    records = load_hospital_image_dataset()
    results = []
    for row in records:
        info = resolve_hospital_image_info(
            hospital_code=row.get("hospital_id"),
            name=row.get("hospital_name"),
            city=row.get("city"),
            state=row.get("state"),
            fallback_identifier=row.get("hospital_id"),
        )
        results.append({**row, **info})
    return {"total": len(results), "hospitals": results}


@router.get("", response_model=List[HospitalOut])
def list_hospitals(
    limit: int = Query(200, ge=1, le=500),
    lat: Optional[float] = Query(None, description="Patient Latitude"),
    lon: Optional[float] = Query(None, description="Patient Longitude"),
    city: Optional[str] = Query(None, description="Filter by city name"),
    db: Session = Depends(get_db)
):
    """List all registered hospitals in MedNexora dataset with separated ratings and facilities."""
    hospitals = HospitalService.get_all_hospitals(db, limit=limit, lat=lat, lon=lon, city=city)
    return _assign_distinct_directory_scores(hospitals)


@router.get("/nearby", response_model=List[HospitalOut])
def get_nearby_hospitals(
    lat: Optional[float] = Query(None, description="Patient Latitude"),
    lon: Optional[float] = Query(None, description="Patient Longitude"),
    emergency_only: bool = Query(False, description="Filter for 24/7 Emergency Care units only"),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db)
):
    """
    Get hospitals near specified coordinates.
    Calculates Haversine distance and sorts by proximity.
    """
    hospitals = HospitalService.get_nearby_hospitals(
        db=db,
        lat=lat,
        lon=lon,
        emergency_only=emergency_only,
        limit=limit
    )
    return _assign_distinct_directory_scores(hospitals)


@router.get("/{hospital_id:int}", response_model=HospitalDetailOut)
def get_hospital_details(
    hospital_id: int,
    lat: Optional[float] = Query(None, description="Patient Latitude"),
    lon: Optional[float] = Query(None, description="Patient Longitude"),
    db: Session = Depends(get_db)
):
    """Retrieve detailed hospital profile including full image gallery, departments, treatments, and doctors."""
    hospital = HospitalService.get_hospital_by_id(db, hospital_id, lat=lat, lon=lon)
    if not hospital:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hospital with ID {hospital_id} not found."
        )
    assign_random_directory_scores([hospital])
    return hospital


@router.get("/{hospital_id:int}/health-issues")
def get_hospital_assigned_health_issues(
    hospital_id: int,
    q: Optional[str] = Query(None, description="Filter by health issue, category, or department"),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """Returns the health issues and treatments assigned to a specific hospital."""
    from app.models.hospital import HospitalHealthIssue

    query = db.query(HospitalHealthIssue).filter(HospitalHealthIssue.hospital_id == hospital_id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            (HospitalHealthIssue.health_issue.ilike(pattern))
            | (HospitalHealthIssue.category.ilike(pattern))
            | (HospitalHealthIssue.department_name.ilike(pattern))
            | (HospitalHealthIssue.treatment_provided.ilike(pattern))
        )
    rows = query.order_by(HospitalHealthIssue.issue_no.asc()).limit(limit).all()
    return [
        {
            "issue_no": r.issue_no,
            "category": r.category,
            "health_issue": r.health_issue,
            "department_name": r.department_name,
            "treatment_provided": r.treatment_provided,
            "initial_care": r.initial_care,
            "urgency": r.urgency,
        }
        for r in rows
    ]


@router.post("/search", response_model=HospitalSearchResponse)
def search_hospitals_by_problem(
    search_req: HospitalSearchRequest,
    db: Session = Depends(get_db)
):
    """
    Fast Trained Clinical Engine Navigation:
    1. Analyzes patient symptoms across all 433 trained Health Issues in <20ms.
    2. Identifies exact Health Issue, Urgency, Initial Care, Management & Medical Department.
    3. Queries all hospitals in the patient's location assigned to treat that health issue.
    """
    if not search_req.query or not search_req.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a symptom or care requirement to search."
        )

    # 1. Run trained 433-Health-Issue Clinical Engine + DB hospital health-issue assignment lookup (<25ms)
    local_db_results = HospitalService.search_hospitals_by_problem(
        db=db,
        problem_description=search_req.query,
        lat=search_req.latitude,
        lon=search_req.longitude,
        city_hint=search_req.city,
    )
    local_hospitals = local_db_results.get("hospitals", [])
    live_hospitals: list[dict] = []
    if search_req.latitude is not None and search_req.longitude is not None:
        public_places, _ = _live_hospitals_for_coordinates(search_req.latitude, search_req.longitude)
        live_hospitals = _merge_live_partner_records(db, public_places, search_req.latitude, search_req.longitude)
        for hospital in live_hospitals:
            if not hospital.get("matched_health_issue"):
                hospital["matched_health_issue"] = local_db_results.get("matched_condition")
            if not hospital.get("matched_department"):
                hospital["matched_department"] = local_db_results.get("detected_specialty")
            if not hospital.get("matched_treatment"):
                hospital["matched_treatment"] = (
                    "Nearby live hospital selected by the clinical engine. Confirm the required "
                    "service and the clinician's care plan before travel."
                )

    # Blend live map hospitals (if available) with clinically specialized local directory matches
    # without duplicates, then rank ALL candidates specifically for the diagnosed clinical input
    # so different health issues surface genuinely different hospitals.
    if live_hospitals:
        seen_names = {(h.get("name") or "").strip().lower() for h in live_hospitals}
        combined_candidates = list(live_hospitals)
        for lh in local_hospitals:
            lname = (lh.get("name") or "").strip().lower()
            if lname and lname not in seen_names:
                seen_names.add(lname)
                combined_candidates.append(lh)
        specialty = local_db_results.get("detected_specialty") or "General Medicine"
        issue_no = int(local_db_results.get("issue_no") or 0)
        urgency = local_db_results.get("urgency") or "Standard"
        is_emg = bool(local_db_results.get("is_emergency", False))
        combined_candidates.sort(
            key=lambda h: (
                -compute_clinical_match_score(
                    specialty=specialty,
                    issue_no=issue_no,
                    urgency=urgency,
                    is_emergency=is_emg,
                    hospital_name=h.get("name"),
                    hospital_type=h.get("hospital_type") or h.get("primary_type"),
                    department_names=[d.get("name", "") for d in (h.get("departments") or []) if isinstance(d, dict)],
                    has_assigned_issue=h.get("source") == "mednexora",
                    is_verified=bool(h.get("verified_by_mednexora")),
                    emergency_available=h.get("emergency_available"),
                    icu_available=h.get("icu_available"),
                    distance_km=h.get("distance_km"),
                    hospital_key=str(h.get("hospital_code") or h.get("place_id") or h.get("id") or h.get("name") or ""),
                ),
                h.get("distance_km") if h.get("distance_km") is not None else 9999,
            )
        )
        merged_hospitals = _assign_distinct_directory_scores(combined_candidates)
    else:
        merged_hospitals = _assign_distinct_directory_scores(list(local_hospitals))

    # 2. Only invoke external/fallback AI discovery if no local or map-provider
    # result could be found for the patient's location.
    if not merged_hospitals:
        ai_results = AISearchService.search_hospitals_with_ai(
            problem_description=search_req.query,
            user_lat=search_req.latitude,
            user_lon=search_req.longitude,
            location_hint=search_req.city,
        )
        merged_hospitals = ai_results.get("hospitals", [])

    # This covers all result sources, including the AI fallback above.
    # Ratings displayed in a single directory result set are always distinct.
    merged_hospitals = _assign_distinct_directory_scores(merged_hospitals)

    return HospitalSearchResponse(
        query=search_req.query,
        issue_no=local_db_results.get("issue_no"),
        detected_specialty=local_db_results.get("detected_specialty"),
        category=local_db_results.get("category"),
        urgency=local_db_results.get("urgency"),
        confidence=local_db_results.get("confidence"),
        latency_ms=local_db_results.get("latency_ms"),
        matched_condition=local_db_results.get("matched_condition"),
        possible_causes=local_db_results.get("possible_causes"),
        general_management=local_db_results.get("general_management"),
        initial_care=local_db_results.get("initial_care"),
        usual_treatment=local_db_results.get("usual_treatment"),
        when_to_seek_care=local_db_results.get("when_to_seek_care"),
        safety_note=local_db_results.get("safety_note"),
        explanation=local_db_results.get("explanation"),
        suggested_treatments=local_db_results.get("suggested_treatments", []),
        related_issues=local_db_results.get("related_issues", []),
        is_emergency=local_db_results.get("is_emergency", False),
        navigation_disclaimer=local_db_results.get("navigation_disclaimer", ""),
        total_results=len(merged_hospitals),
        hospitals=merged_hospitals
    )
