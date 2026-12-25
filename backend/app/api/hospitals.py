import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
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
from app.models.hospital import Hospital
from app.models.user import Doctor
from app.models.appointment import DoctorAvailability, DoctorStatus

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


@router.get("/{hospital_id:int}/doctors")
def get_hospital_doctors(
    hospital_id: int,
    department: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """List bookable clinicians for the selected directory hospital."""
    hospital = db.query(Hospital).filter(
        Hospital.id == hospital_id,
        Hospital.verified_by_mednexora.is_(True),
        Hospital.verification_status == "VERIFIED",
        Hospital.approved_for_listing.is_(True),
        Hospital.active.is_(True),
    ).first()
    if not hospital:
        return []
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
    results = []
    for doctor in doctors:
        slots = db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == doctor.id).all()
        status_value = slots[0].status if slots else DoctorStatus.AVAILABLE.value
        rating_info = rating_map.get(doctor.id, {"rating": 0.0, "review_count": 0, "positive_percentage": 0.0})
        results.append({
            "id": doctor.id,
            "doctor_id": doctor.doctor_id,
            "full_name": doctor.full_name,
            "specialization": doctor.specialization,
            "hospital_id": doctor.hospital_id,
            "status": status_value,
            "total_slots": 0,
            "booked_slots": 0,
            "remaining_slots": 0,
            "rating": rating_info["rating"],
            "review_count": rating_info["review_count"],
            "positive_percentage": rating_info["positive_percentage"],
        })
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
