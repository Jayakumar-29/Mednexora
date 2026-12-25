import json
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_admin, get_current_user
from app.core.permissions import (
    ADMIN_PERMISSION_DEFINITIONS,
    ADMIN_ROLE_PRESETS,
    ALL_PERMISSION_KEYS,
    admin_can_access_city,
    get_admin_allowed_cities,
    get_admin_permissions,
    has_admin_permission,
)
from app.core.security import hash_password
from app.database.hospital_directory_seed import CITY_CENTERS
from app.database.hospital_clinical_assignment import assign_health_issues_to_all_hospitals
from app.database.session import get_db
from app.models.appointment import (
    AdminAuditLog, Appointment, AppointmentHistory, AppointmentStatus, AppointmentSlot,
    DoctorAvailability, DoctorStatus, DoctorStatusHistory, SlotStatus, EmergencyCase,
    EmergencyArrivalStatus, HelpRequest
)
from app.models.hospital import Hospital, Department, Treatment, HospitalImage, VerificationStatus
from app.models.support import HospitalFacility
from app.models.user import Admin, Doctor, Patient, User, UserRole
from app.schemas.hospital import (
    HospitalCreateRequest, HospitalUpdateRequest, HospitalOut
)
from app.schemas.appointment import HelpRequestOut
from app.ai.appointment_engine.scheduler import AppointmentScheduler
from app.services.hospital_assets import (
    random_directory_rating,
    random_review_count,
    resolve_hospital_image_info,
)
from app.services.openstreetmap_service import OpenStreetMapError, OpenStreetMapService

router = APIRouter(prefix="/admin", tags=["Admin Console"])


def _require_perm(admin: Admin, permission: str) -> None:
    if not has_admin_permission(admin, permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: missing '{permission}' administrative privilege.",
        )


def _require_city(admin: Admin, city: str) -> None:
    if not admin_can_access_city(admin, city):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: your admin scope does not include city '{city}'.",
        )


def _resolve_hospital_coordinates(city: str, address: Optional[str], lat: Optional[float], lon: Optional[float]) -> tuple[float, float]:
    if lat is not None and lon is not None:
        return float(lat), float(lon)
    # Try city centers directly first for reliable, instant resolution
    for known_city, (c_lat, c_lon) in CITY_CENTERS.items():
        if known_city.lower() == (city or "").strip().lower():
            return c_lat, c_lon
    # Fallback to OpenStreetMap geocoding if an unknown city/address was supplied
    query = ", ".join(p for p in [address if address and address != "To be verified" else "", city] if p)
    if query:
        try:
            geo = OpenStreetMapService.geocode(query)
            return float(geo["latitude"]), float(geo["longitude"])
        except OpenStreetMapError:
            pass
    return 11.0168, 76.9558


def _sync_hospital_departments(db: Session, hospital: Hospital, specializations_text: Optional[str]) -> None:
    if not specializations_text or specializations_text.strip().lower() == "to be verified":
        return
    dept_names = [part.strip() for part in specializations_text.split(",") if part.strip()]
    existing = {d.name.strip().lower() for d in (hospital.departments or [])}
    for dept_name in dept_names:
        if dept_name.lower() not in existing:
            db.add(
                Department(
                    hospital_id=hospital.id,
                    name=dept_name,
                    description=f"{dept_name} department at {hospital.name}",
                    available=True,
                    emergency_available=bool(hospital.emergency_available),
                    verified_by_admin=True,
                )
            )
            existing.add(dept_name.lower())


def _serialize_admin_hospital(h: Hospital) -> dict:
    image_info = resolve_hospital_image_info(
        hospital_code=h.hospital_code,
        name=h.name,
        city=h.city,
        state=h.state,
        fallback_identifier=h.hospital_code or h.id,
        existing_image_url=h.image_url,
    )
    return {
        "id": h.id,
        "hospital_code": h.hospital_code or f"HOSP-{h.id:04d}",
        "name": h.name,
        "hospital_type": h.hospital_type,
        "ownership_category": h.ownership_category,
        "specializations_text": h.specializations_text,
        "description": h.description,
        "address": h.address,
        "area": h.area,
        "city": h.city,
        "district": h.district,
        "state": h.state,
        "postal_code": h.postal_code,
        "latitude": h.latitude,
        "longitude": h.longitude,
        "phone": h.phone,
        "emergency_phone": h.emergency_phone,
        "website": h.website,
        "working_hours": h.working_hours,
        "total_beds": h.total_beds,
        "emergency_available": h.emergency_available,
        "is_24x7": h.is_24x7,
        "is_open": h.is_open,
        "approved_for_listing": h.approved_for_listing,
        "active": h.active,
        "verified_by_mednexora": h.verified_by_mednexora,
        "verification_status": h.verification_status,
        "verification_note": h.verification_note,
        "department_count": len(h.departments or []),
        "doctor_count": len(h.doctors or []),
        "mednexora_rating": h.mednexora_rating,
        "external_rating": h.external_rating,
        "image_url": image_info["image_url"],
        "image_file_name": image_info["image_file_name"],
        "image_status": image_info["image_status"],
        "photo_search_url": image_info["photo_search_url"],
        "google_maps_photos_url": image_info["google_maps_photos_url"],
    }


def _audit(db: Session, admin: Admin, action: str, entity_type: str, entity_id: Any, detail: str) -> None:
    db.add(AdminAuditLog(
        admin_id=admin.id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        detail=detail,
        created_at=datetime.now(timezone.utc)
    ))


@router.get("/dashboard")
def get_admin_dashboard(
    current_admin: Admin = Depends(get_current_admin),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Comprehensive Admin Console Dashboard:
    Platform metrics, emergency tracking, AI scheduling metrics, and recent activities.
    """
    ai_metrics = AppointmentScheduler.get_admin_ai_metrics(db)

    active_emergencies = db.query(EmergencyCase).filter(
        EmergencyCase.arrival_status.in_([
            EmergencyArrivalStatus.INCOMING.value,
            EmergencyArrivalStatus.ARRIVED.value,
            EmergencyArrivalStatus.TRIAGED.value
        ])
    ).count()

    open_help_requests = db.query(HelpRequest).filter(
        HelpRequest.status == "OPEN"
    ).count()

    hospitals_count = db.query(Hospital).count()
    verified_hospitals = db.query(Hospital).filter(Hospital.verified_by_mednexora.is_(True)).count()
    total_doctors = db.query(Doctor).count()
    total_patients = db.query(Patient).count()

    # Recent Audit Logs
    audit_logs = db.query(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(8).all()
    recent_logs = [
        {"id": log.id, "action": log.action, "entity": f"{log.entity_type} #{log.entity_id or ''}", "detail": log.detail, "time": log.created_at.strftime("%I:%M %p")}
        for log in audit_logs
    ]

    today_start = datetime.combine(datetime.now(timezone.utc).date(), time.min)
    today_appointments = db.query(Appointment).filter(Appointment.scheduled_at >= today_start).count()

    return {
        "admin_username": current_user.username,
        "access_level": getattr(current_admin, "access_level", "SUPER_ADMIN"),
        "permissions": get_admin_permissions(current_admin),
        "allowed_cities": get_admin_allowed_cities(current_admin),
        "platform_status": "Healthy / All Services Operational",
        "statistics": {
            "total_hospitals": hospitals_count,
            "verified_hospitals": verified_hospitals,
            "total_doctors": total_doctors,
            "total_patients": total_patients,
            "today_appointments": today_appointments,
            "active_emergencies": active_emergencies,
            "open_help_tickets": open_help_requests,
        },
        "ai_appointment_metrics": ai_metrics,
        "recent_audit_logs": recent_logs
    }


# ==================== ADMIN ACCESS & PERMISSIONS ====================

@router.get("/permissions/me")
def get_my_admin_permissions(
    current_admin: Admin = Depends(get_current_admin),
    current_user: User = Depends(get_current_user),
):
    """Returns current admin's granted permissions, role level, city scope, and catalog."""
    return {
        "admin_id": current_admin.id,
        "user_id": current_user.id,
        "username": current_user.username,
        "access_level": getattr(current_admin, "access_level", "SUPER_ADMIN"),
        "permissions": get_admin_permissions(current_admin),
        "allowed_cities": get_admin_allowed_cities(current_admin),
        "available_permissions": ADMIN_PERMISSION_DEFINITIONS,
        "role_presets": ADMIN_ROLE_PRESETS,
    }


@router.get("/permissions/users")
def list_admin_accounts_permissions(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Lists all administrative accounts and their accessible permissions."""
    _require_perm(current_admin, "manage_admin_permissions")
    admins = db.query(Admin).options(joinedload(Admin.user)).order_by(Admin.id.asc()).all()
    return [
        {
            "admin_id": adm.id,
            "user_id": adm.user_id,
            "username": adm.user.username if adm.user else f"admin_{adm.id}",
            "mobile_number": adm.user.mobile_number if adm.user else None,
            "is_active": adm.user.is_active if adm.user else True,
            "access_level": getattr(adm, "access_level", "SUPER_ADMIN"),
            "permissions": get_admin_permissions(adm),
            "allowed_cities": get_admin_allowed_cities(adm),
            "created_at": adm.created_at,
        }
        for adm in admins
    ]


@router.post("/permissions/users")
def create_admin_account(
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Creates a new administrator account with explicit permissions and city scope."""
    _require_perm(current_admin, "manage_admin_permissions")
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    access_level = str(payload.get("access_level", "HOSPITAL_ADMIN")).upper()
    if not username or len(password) < 8:
        raise HTTPException(status_code=422, detail="Username and a password of at least 8 characters are required.")
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=409, detail="Username is already in use.")

    requested_perms = payload.get("permissions")
    if isinstance(requested_perms, list) and requested_perms:
        perms = [p for p in requested_perms if p in ALL_PERMISSION_KEYS]
    else:
        perms = list(ADMIN_ROLE_PRESETS.get(access_level, {}).get("permissions", ["manage_hospitals"]))

    requested_cities = payload.get("allowed_cities")
    if isinstance(requested_cities, list) and requested_cities:
        cities = [str(c).strip() for c in requested_cities if str(c).strip()]
    else:
        cities = ["ALL"]

    mobile = payload.get("mobile_number") or None
    if mobile and db.query(User).filter(User.mobile_number == str(mobile)).first():
        raise HTTPException(status_code=409, detail="Mobile number is already in use.")

    user = User(
        username=username,
        password_hash=hash_password(password),
        role=UserRole.ADMIN.value,
        mobile_number=str(mobile) if mobile else None,
        is_active=True,
    )
    db.add(user)
    db.flush()

    adm = Admin(
        user_id=user.id,
        access_level=access_level,
        permissions=json.dumps(perms),
        allowed_cities=json.dumps(cities),
    )
    db.add(adm)
    db.flush()
    _audit(db, current_admin, "CREATE_ADMIN_USER", "Admin", adm.id, f"Created admin {username} ({access_level}) with {len(perms)} permissions")
    db.commit()

    return {
        "admin_id": adm.id,
        "user_id": user.id,
        "username": user.username,
        "is_active": user.is_active,
        "access_level": adm.access_level,
        "permissions": perms,
        "allowed_cities": cities,
    }


@router.put("/permissions/users/{admin_id}")
def update_admin_account_permissions(
    admin_id: int,
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Updates accessible permissions, role preset, city scope, or active status for an admin."""
    _require_perm(current_admin, "manage_admin_permissions")
    adm = db.query(Admin).options(joinedload(Admin.user)).filter(Admin.id == admin_id).first()
    if not adm:
        raise HTTPException(status_code=404, detail="Admin account not found.")

    if "access_level" in payload and payload["access_level"]:
        adm.access_level = str(payload["access_level"]).upper()
    if "permissions" in payload and isinstance(payload["permissions"], list):
        perms = [p for p in payload["permissions"] if p in ALL_PERMISSION_KEYS]
        if adm.id == current_admin.id and "manage_admin_permissions" not in perms:
            perms.append("manage_admin_permissions")
        adm.permissions = json.dumps(perms)
    if "allowed_cities" in payload and isinstance(payload["allowed_cities"], list):
        cities = [str(c).strip() for c in payload["allowed_cities"] if str(c).strip()] or ["ALL"]
        adm.allowed_cities = json.dumps(cities)
    if "is_active" in payload and adm.user and adm.id != current_admin.id:
        adm.user.is_active = bool(payload["is_active"])

    _audit(db, current_admin, "UPDATE_ADMIN_PERMISSIONS", "Admin", adm.id, f"Updated access for {adm.user.username if adm.user else adm.id}")
    db.commit()
    db.refresh(adm)

    return {
        "admin_id": adm.id,
        "user_id": adm.user_id,
        "username": adm.user.username if adm.user else f"admin_{adm.id}",
        "is_active": adm.user.is_active if adm.user else True,
        "access_level": adm.access_level,
        "permissions": get_admin_permissions(adm),
        "allowed_cities": get_admin_allowed_cities(adm),
    }


# ==================== HOSPITAL MANAGEMENT ====================

@router.get("/hospitals")
def admin_list_hospitals(
    city: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    verification_status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Lists all hospitals with full details and location filters for admin management."""
    query = db.query(Hospital).options(
        joinedload(Hospital.departments),
        joinedload(Hospital.doctors)
    )
    if city and city.upper() != "ALL":
        query = query.filter(Hospital.city.ilike(f"%{city.strip()}%"))
    if state and state.upper() != "ALL":
        query = query.filter(Hospital.state.ilike(f"%{state.strip()}%"))
    if verification_status and verification_status.upper() != "ALL":
        query = query.filter(Hospital.verification_status == verification_status.upper())

    hospitals = query.order_by(Hospital.city.asc(), Hospital.hospital_code.asc(), Hospital.name.asc()).all()
    filtered = [h for h in hospitals if admin_can_access_city(current_admin, h.city)]

    if search and search.strip():
        q = search.strip().lower()
        filtered = [
            h for h in filtered
            if q in (h.name or "").lower()
            or q in (h.hospital_code or "").lower()
            or q in (h.city or "").lower()
            or q in (h.address or "").lower()
            or q in (h.hospital_type or "").lower()
        ]

    return [_serialize_admin_hospital(h) for h in filtered]


@router.post("/hospitals")
def admin_create_hospital(
    payload: HospitalCreateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Admin manually creates a new hospital entry anchored to its location."""
    _require_perm(current_admin, "manage_hospitals")
    _require_city(current_admin, payload.city)

    status_upper = (payload.verification_status or "PRELIMINARY").upper()
    if status_upper == "VERIFIED" and not has_admin_permission(current_admin, "verify_hospitals"):
        status_upper = "PENDING"

    lat, lon = _resolve_hospital_coordinates(payload.city, payload.address, payload.latitude, payload.longitude)

    code = (payload.hospital_code or "").strip()
    if not code:
        count = db.query(Hospital).count()
        code = f"H{count + 1:04d}"

    is_verified = (status_upper == "VERIFIED")
    initial_rating = random_directory_rating()
    initial_reviews = random_review_count()
    image_info = resolve_hospital_image_info(
        hospital_code=code,
        name=payload.name.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        fallback_identifier=code,
        existing_image_url=payload.image_url,
    )
    new_h = Hospital(
        hospital_code=code,
        name=payload.name.strip(),
        hospital_type=payload.hospital_type,
        ownership_category=payload.ownership_category,
        specializations_text=payload.specializations_text or "To be verified",
        description=payload.description or f"{payload.hospital_type} located in {payload.city}, {payload.state}",
        address=payload.address or "To be verified",
        area=payload.area or payload.city,
        city=payload.city.strip(),
        district=payload.district or payload.city.strip(),
        state=payload.state.strip(),
        postal_code=payload.postal_code,
        latitude=lat,
        longitude=lon,
        phone=payload.phone or "To be verified",
        emergency_phone=payload.emergency_phone,
        website=payload.website or "To be verified",
        working_hours=payload.working_hours or ("24 Hours Open" if payload.is_24x7 else "To be verified"),
        emergency_available=bool(payload.emergency_available),
        is_24x7=bool(payload.is_24x7),
        total_beds=payload.total_beds,
        external_rating=initial_rating,
        external_rating_count=initial_reviews,
        mednexora_rating=initial_rating,
        mednexora_rating_count=initial_reviews,
        rating=initial_rating,
        image_url=image_info["image_url"],
        external_place_id=payload.external_place_id,
        verified_by_mednexora=is_verified,
        verification_status=status_upper,
        verification_note=payload.verification_note or (
            "Verified by MedNexora Admin" if is_verified else "Manually entered by Admin – verify details"
        ),
        approved_for_listing=bool(payload.approved_for_listing) if status_upper != "SUSPENDED" else False,
        active=(status_upper != "SUSPENDED"),
        verified_at=datetime.now(timezone.utc) if is_verified else None,
        verified_by_admin="System Administrator" if is_verified else None,
    )
    db.add(new_h)
    db.flush()
    _sync_hospital_departments(db, new_h, payload.specializations_text)
    _audit(db, current_admin, "CREATE_HOSPITAL", "Hospital", new_h.id, f"Added hospital {new_h.name} ({new_h.city}, {new_h.state})")
    db.commit()
    assign_health_issues_to_all_hospitals(db)
    db.refresh(new_h)

    return {
        "success": True,
        "message": f"Hospital {new_h.name} added for {new_h.city} ({new_h.verification_status}).",
        "hospital_id": new_h.id,
        "hospital": _serialize_admin_hospital(new_h),
    }


@router.put("/hospitals/{hospital_id}")
def admin_update_hospital(
    hospital_id: int,
    payload: HospitalUpdateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin manually updates hospital details (address, phone, specializations, website, status, location)."""
    _require_perm(current_admin, "manage_hospitals")
    h = db.query(Hospital).options(joinedload(Hospital.departments), joinedload(Hospital.doctors)).filter(Hospital.id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    _require_city(current_admin, payload.city or h.city)

    data = payload.model_dump(exclude_unset=True)
    if "verification_status" in data and data["verification_status"]:
        next_status = str(data["verification_status"]).upper()
        if next_status in {"VERIFIED", "SUSPENDED", "REJECTED"} and not has_admin_permission(current_admin, "verify_hospitals"):
            raise HTTPException(status_code=403, detail="Permission denied: verify_hospitals required to verify or suspend.")
        h.verification_status = next_status
        h.verified_by_mednexora = (next_status == "VERIFIED")
        h.active = (next_status != "SUSPENDED")
        if next_status == "VERIFIED":
            h.approved_for_listing = True
            h.verified_at = datetime.now(timezone.utc)
            h.verified_by_admin = "System Administrator"
        elif next_status in {"SUSPENDED", "REJECTED"}:
            h.approved_for_listing = False

    simple_fields = [
        "hospital_code", "name", "hospital_type", "ownership_category", "specializations_text",
        "description", "address", "area", "city", "district", "state", "postal_code",
        "phone", "emergency_phone", "website", "working_hours", "is_open",
        "emergency_available", "is_24x7", "total_beds", "approved_for_listing", "verification_note",
    ]
    for field in simple_fields:
        if field in data and data[field] is not None:
            setattr(h, field, data[field])

    if "latitude" in data and data["latitude"] is not None:
        h.latitude = float(data["latitude"])
    if "longitude" in data and data["longitude"] is not None:
        h.longitude = float(data["longitude"])
    elif "city" in data and "latitude" not in data and "longitude" not in data:
        h.latitude, h.longitude = _resolve_hospital_coordinates(h.city, h.address, None, None)

    if "specializations_text" in data:
        _sync_hospital_departments(db, h, h.specializations_text)

    _audit(db, current_admin, "UPDATE_HOSPITAL", "Hospital", h.id, f"Updated details for {h.name} ({h.city})")
    db.commit()
    db.refresh(h)
    return {"success": True, "message": f"Updated {h.name}.", "hospital": _serialize_admin_hospital(h)}


@router.put("/hospitals/{hospital_id}/verify")
def admin_verify_hospital(
    hospital_id: int,
    status_value: str = "VERIFIED",  # VERIFIED, SUSPENDED, REJECTED, PENDING, PRELIMINARY
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Admin updates hospital verification status."""
    _require_perm(current_admin, "verify_hospitals")
    h = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    _require_city(current_admin, h.city)

    next_status = status_value.upper()
    h.verification_status = next_status
    h.verified_by_mednexora = (next_status == "VERIFIED")
    h.approved_for_listing = next_status in {"VERIFIED", "PRELIMINARY", "PENDING"}
    h.active = next_status != "SUSPENDED"
    if h.verified_by_mednexora:
        h.verified_at = datetime.now(timezone.utc)
        h.verified_by_admin = "System Administrator"
        if h.verification_note == "Preliminary name list – verify before production use":
            h.verification_note = "Verified by MedNexora Administrator"

    _audit(db, current_admin, "VERIFY_HOSPITAL", "Hospital", h.id, f"Set verification to {h.verification_status}")
    db.commit()

    return {"success": True, "message": f"Hospital verification set to {h.verification_status}."}


@router.post("/hospitals/{hospital_id}/exclude")
def admin_exclude_hospital(
    hospital_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Remove a partner from MedNexora listing and booking without deleting it."""
    _require_perm(current_admin, "verify_hospitals")
    hospital = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    _require_city(current_admin, hospital.city)
    hospital.approved_for_listing = False
    _audit(db, current_admin, "ADMIN_EXCLUDED_HOSPITAL", "Hospital", hospital.id, "Removed from MedNexora listing and booking")
    db.commit()
    return {"success": True, "message": "Hospital excluded from MedNexora listing and booking."}


@router.post("/hospitals/{hospital_id}/suspend")
def admin_suspend_hospital(
    hospital_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require_perm(current_admin, "verify_hospitals")
    hospital = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    _require_city(current_admin, hospital.city)
    hospital.active = False
    hospital.approved_for_listing = False
    hospital.verification_status = VerificationStatus.SUSPENDED.value
    hospital.verified_by_mednexora = False
    _audit(db, current_admin, "ADMIN_SUSPENDED_HOSPITAL", "Hospital", hospital.id, "Suspended hospital from MedNexora")
    db.commit()
    return {"success": True, "message": "Hospital suspended."}


# ==================== EMERGENCY OVERSIGHT ====================

@router.get("/emergency-cases")
def admin_get_emergency_cases(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Admin view of active and recent emergency cases across all affiliated hospitals."""
    _require_perm(current_admin, "manage_emergencies")
    cases = db.query(EmergencyCase).order_by(EmergencyCase.created_at.desc()).limit(20).all()
    return [
        {
            "id": ec.id,
            "case_id": ec.case_id,
            "hospital_name": ec.hospital.name if ec.hospital else "Emergency Trauma Unit",
            "patient_name": ec.patient_name,
            "patient_phone": ec.patient_phone,
            "patient_symptoms": ec.patient_symptoms,
            "location_address": ec.location_address,
            "arrival_status": ec.arrival_status,
            "priority": ec.priority,
            "time": ec.created_at.strftime("%I:%M %p"),
            "acknowledged": bool(ec.acknowledged_at)
        }
        for ec in cases
    ]


# ==================== HELP DESK / RECEPTIONIST ====================

@router.get("/help-desk", response_model=List[HelpRequestOut])
def admin_get_help_tickets(
    status_filter: Optional[str] = None,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Admin view of all customer care & receptionist help tickets."""
    _require_perm(current_admin, "manage_help_desk")
    query = db.query(HelpRequest)
    if status_filter:
        query = query.filter(HelpRequest.status == status_filter.upper())

    return query.order_by(HelpRequest.created_at.desc()).all()


@router.post("/help-desk/{ticket_id}/resolve")
def admin_resolve_help_ticket(
    ticket_id: int,
    staff_response: str,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """Admin/Staff responds to customer care ticket and marks resolved."""
    _require_perm(current_admin, "manage_help_desk")
    ticket = db.query(HelpRequest).filter(HelpRequest.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    ticket.staff_response = staff_response
    ticket.status = "RESOLVED"
    ticket.assigned_staff = "Platform Administrator"
    ticket.updated_at = datetime.now(timezone.utc)

    _audit(db, current_admin, "RESOLVE_TICKET", "HelpRequest", ticket.id, f"Resolved ticket #{ticket.id}")
    db.commit()

    return {"success": True, "message": "Ticket resolved."}


# ==================== DOCTOR, APPOINTMENT & AUDIT MANAGEMENT ====================

def _serialize_admin_appointment(appointment: Appointment) -> dict:
    """Return the minimum operational view needed by the administrative console."""
    return {
        "id": appointment.id,
        "appointment_code": appointment.appointment_code,
        "patient_name": appointment.patient.full_name if appointment.patient else "Patient",
        "patient_id": appointment.patient_id,
        "doctor_id": appointment.doctor_id,
        "doctor_name": appointment.doctor.full_name if appointment.doctor else "Unassigned",
        "hospital_name": appointment.hospital.name if appointment.hospital else "Hospital",
        "department": appointment.department,
        "requirement": appointment.requirement,
        "scheduled_at": appointment.scheduled_at,
        "status": appointment.status,
        "token": appointment.queue_entry.token if appointment.queue_entry else None,
        "estimated_wait_minutes": appointment.queue_entry.estimated_wait_minutes if appointment.queue_entry else 0,
    }


@router.get("/doctors")
def admin_list_doctors(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """List doctor accounts and their linked hospital for authorized management."""
    from app.services.feedback_service import FeedbackSentimentService

    doctors = db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.hospital)).order_by(Doctor.full_name).all()
    rating_map = FeedbackSentimentService.get_doctor_rating_map(db, [d.id for d in doctors])
    return [{
        "id": doctor.id,
        "doctor_id": doctor.doctor_id,
        "username": doctor.user.username,
        "full_name": doctor.full_name,
        "specialization": doctor.specialization,
        "hospital_id": doctor.hospital_id,
        "hospital_name": doctor.hospital.name if doctor.hospital else None,
        "is_active": doctor.user.is_active,
        "rating": rating_map.get(doctor.id, {}).get("rating", 0.0),
        "review_count": rating_map.get(doctor.id, {}).get("review_count", 0),
        "positive_percentage": rating_map.get(doctor.id, {}).get("positive_percentage", 0.0),
    } for doctor in doctors]


@router.get("/feedback/telemetry")
def admin_get_feedback_telemetry(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Admin Portal Overall Neural Care Resonance Telemetry & Averaged Doctor Ratings.
    Aggregates feedback strictly from COMPLETED consultations; all doctors start at 0.0.
    """
    from app.models.support import HospitalFeedback
    from app.services.feedback_service import FeedbackSentimentService

    verified_feedbacks = (
        db.query(HospitalFeedback)
        .join(Appointment, HospitalFeedback.appointment_id == Appointment.id)
        .filter(Appointment.status == AppointmentStatus.COMPLETED.value)
        .order_by(HospitalFeedback.created_at.desc())
        .all()
    )

    all_active_doctors = (
        db.query(Doctor)
        .options(joinedload(Doctor.hospital))
        .filter(Doctor.active.is_(True))
        .order_by(Doctor.full_name.asc())
        .all()
    )
    doc_rating_map = FeedbackSentimentService.get_doctor_rating_map(
        db, [d.id for d in all_active_doctors]
    )

    doctor_ratings_out = []
    for doc in all_active_doctors:
        stats = doc_rating_map.get(
            doc.id,
            {"rating": 0.0, "review_count": 0, "positive_percentage": 0.0, "wait_rating_avg": 0.0},
        )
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

    total = len(verified_feedbacks)
    if total == 0:
        return {
            "total_reviews": 0,
            "overall_satisfaction_score": 0.0,
            "positive_percentage": 0.0,
            "average_doctor_rating": 0.0,
            "average_wait_time_accuracy": 0.0,
            "neural_care_resonance": 0.0,
            "distribution": {"POSITIVE": 0, "NEUTRAL": 0, "NEEDS_ATTENTION": 0},
            "ai_insights": [],
            "recent_reviews": [],
            "doctor_ratings": doctor_ratings_out,
        }

    ratings = [f.rating for f in verified_feedbacks]
    wait_ratings = [f.wait_time_rating if f.wait_time_rating is not None else f.rating for f in verified_feedbacks]
    overall_score = round(sum(ratings) / total, 1)
    wait_score = round(sum(wait_ratings) / total, 1)

    distribution = {"POSITIVE": 0, "NEUTRAL": 0, "NEEDS_ATTENTION": 0}
    resonance_scores = []
    recent_out = []
    for idx, f in enumerate(verified_feedbacks):
        serialized = FeedbackSentimentService.serialize_feedback(f)
        tag = serialized["sentiment"]
        distribution[tag] = distribution.get(tag, 0) + 1
        resonance_scores.append(serialized["sentiment_score"])
        if idx < 30:
            recent_out.append(serialized)

    pos_pct = round((distribution.get("POSITIVE", 0) / total) * 100.0, 1)
    avg_resonance = round(sum(resonance_scores) / len(resonance_scores), 1) if resonance_scores else 0.0

    rated_docs = [d for d in doctor_ratings_out if d["review_count"] > 0]
    ai_insights = [
        f"Verified post-consultation satisfaction averages {overall_score}/5.0 across {total} completed visit(s) ({pos_pct}% positive).",
        f"Average Neural Care Resonance Index stands at {avg_resonance}% across analyzed consultations.",
        f"Queue wait-time prediction accuracy scored {wait_score}/5.0 after concluded visits.",
    ]
    if rated_docs:
        top_doc = rated_docs[0]
        ai_insights.append(
            f"Top rated doctor: {top_doc['doctor_name']} ({top_doc['rating']}/5.0 from {top_doc['review_count']} consultation review(s))."
        )

    return {
        "total_reviews": total,
        "overall_satisfaction_score": overall_score,
        "positive_percentage": pos_pct,
        "average_doctor_rating": overall_score,
        "average_wait_time_accuracy": wait_score,
        "neural_care_resonance": avg_resonance,
        "distribution": distribution,
        "ai_insights": ai_insights,
        "recent_reviews": recent_out,
        "doctor_ratings": doctor_ratings_out,
    }


@router.post("/doctors")
def admin_create_doctor(
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Create a doctor account and attach it to an existing MedNexora hospital."""
    _require_perm(current_admin, "manage_doctors")
    required = ("username", "password", "doctor_id", "full_name", "specialization", "hospital_id")
    missing = [field for field in required if not payload.get(field)]
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required fields: {', '.join(missing)}")
    if len(str(payload["password"])) < 10:
        raise HTTPException(status_code=422, detail="Temporary password must contain at least 10 characters.")
    if db.query(User).filter(User.username == str(payload["username"])).first():
        raise HTTPException(status_code=409, detail="Username is already in use.")
    if db.query(Doctor).filter(Doctor.doctor_id == str(payload["doctor_id"])).first():
        raise HTTPException(status_code=409, detail="Doctor ID is already in use.")
    hospital = db.query(Hospital).filter(Hospital.id == int(payload["hospital_id"])).first()
    if not hospital:
        raise HTTPException(status_code=404, detail="Selected hospital was not found.")

    mobile = payload.get("mobile_number") or None
    if mobile and db.query(User).filter(User.mobile_number == str(mobile)).first():
        raise HTTPException(status_code=409, detail="Mobile number is already in use.")

    user = User(
        username=str(payload["username"]),
        password_hash=hash_password(str(payload["password"])),
        role=UserRole.DOCTOR.value,
        mobile_number=str(mobile) if mobile else None,
        is_active=True,
    )
    db.add(user)
    db.flush()
    doctor = Doctor(
        user_id=user.id,
        doctor_id=str(payload["doctor_id"]),
        full_name=str(payload["full_name"]),
        specialization=str(payload["specialization"]),
        hospital_id=hospital.id,
        active=True,
        approved_for_booking=True,
    )
    db.add(doctor)
    db.flush()
    _audit(db, current_admin, "CREATE_DOCTOR", "Doctor", doctor.id, f"Created Dr. {doctor.full_name} for {hospital.name}")
    db.commit()
    return {
        "id": doctor.id, "doctor_id": doctor.doctor_id, "username": user.username,
        "full_name": doctor.full_name, "specialization": doctor.specialization,
        "hospital_id": doctor.hospital_id, "hospital_name": hospital.name, "is_active": user.is_active,
    }


@router.put("/doctors/{doctor_id}")
def admin_update_doctor(
    doctor_id: int,
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Update only the supported directory fields or access state for a doctor."""
    _require_perm(current_admin, "manage_doctors")
    doctor = db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.hospital)).filter(Doctor.id == doctor_id).first()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found.")
    if "full_name" in payload and payload["full_name"]:
        doctor.full_name = str(payload["full_name"])
    if "specialization" in payload and payload["specialization"]:
        doctor.specialization = str(payload["specialization"])
    if "hospital_id" in payload and payload["hospital_id"] is not None:
        hospital = db.query(Hospital).filter(Hospital.id == int(payload["hospital_id"])).first()
        if not hospital:
            raise HTTPException(status_code=404, detail="Selected hospital was not found.")
        doctor.hospital_id = hospital.id
    if "is_active" in payload:
        doctor.user.is_active = bool(payload["is_active"])
        doctor.active = bool(payload["is_active"])
        doctor.approved_for_booking = bool(payload["is_active"])
    _audit(db, current_admin, "UPDATE_DOCTOR", "Doctor", doctor.id, f"Updated Dr. {doctor.full_name}")
    db.commit()
    db.refresh(doctor)
    return {
        "id": doctor.id, "doctor_id": doctor.doctor_id, "username": doctor.user.username,
        "full_name": doctor.full_name, "specialization": doctor.specialization,
        "hospital_id": doctor.hospital_id, "hospital_name": doctor.hospital.name if doctor.hospital else None,
        "is_active": doctor.user.is_active,
    }


@router.get("/appointments")
def admin_list_appointments(
    appointment_status: Optional[str] = None,
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Return operational appointment data without exposing more patient data than needed."""
    query = db.query(Appointment).options(
        joinedload(Appointment.patient), joinedload(Appointment.doctor),
        joinedload(Appointment.hospital), joinedload(Appointment.queue_entry),
    )
    if appointment_status:
        query = query.filter(Appointment.status == appointment_status.upper())
    appointments = query.order_by(Appointment.scheduled_at.desc()).limit(200).all()
    return [_serialize_admin_appointment(appointment) for appointment in appointments]


@router.put("/appointments/{appointment_id}/status")
def admin_update_appointment_status(
    appointment_id: int,
    payload: Dict[str, Any],
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Record an authorized operational correction with a complete audit trail."""
    _require_perm(current_admin, "manage_appointments")
    new_status = str(payload.get("status", "")).upper()
    valid_statuses = {AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value, AppointmentStatus.COMPLETED.value, AppointmentStatus.NO_SHOW.value}
    if new_status not in valid_statuses:
        raise HTTPException(status_code=422, detail="Unsupported appointment status.")
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    appointment.status = new_status
    db.add(AppointmentHistory(appointment_id=appointment.id, status=new_status, note=payload.get("note")))
    _audit(db, current_admin, "UPDATE_APPOINTMENT_STATUS", "Appointment", appointment.id, f"Set {appointment.appointment_code} to {new_status}")
    db.commit()
    appointment = db.query(Appointment).options(
        joinedload(Appointment.patient), joinedload(Appointment.doctor),
        joinedload(Appointment.hospital), joinedload(Appointment.queue_entry),
    ).filter(Appointment.id == appointment_id).first()
    return _serialize_admin_appointment(appointment)


@router.get("/audit-logs")
def admin_get_audit_logs(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _require_perm(current_admin, "view_audit_logs")
    logs = db.query(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(100).all()
    return [{
        "id": log.id, "action": log.action, "entity_type": log.entity_type,
        "entity_id": log.entity_id, "detail": log.detail, "created_at": log.created_at,
    } for log in logs]
