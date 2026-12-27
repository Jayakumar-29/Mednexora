import hashlib
import math
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session, selectinload
from app.ai.clinical_engine import ClinicalIntelligenceEngine
from app.ai.problem_analyzer import ProblemAnalyzer
from app.services.hospital_assets import (
    random_directory_rating,
    resolve_hospital_image_info,
)
from app.models.hospital import Hospital, Department, HospitalHealthIssue, HospitalImage, Treatment
from app.models.user import Doctor
from app.models.appointment import AppointmentSlot, DoctorAvailability, SlotStatus, DoctorStatus


_SPECIALTY_AFFINITY_KEYWORDS: Dict[str, tuple[str, ...]] = {
    "Ophthalmology": ("eye", "nethralaya", "ophthalm", "vision", "opti"),
    "Orthopedics": ("orthop", "ortho", "trauma", "spine", "bone", "joint", "birrd", "ganga"),
    "Cardiology": ("cardiac", "heart", "cardio", "jayadeva", "madras medical mission", "meditrina", "vascular"),
    "Gastroenterology": ("gastro", "liver", "rela", "digest", "hepat", "bowel", "endoscop"),
    "Nephrology & Urology": ("kidney", "renal", "nephr", "uro", "dialysis"),
    "Urology & Andrology": ("kidney", "renal", "uro", "androlog", "prostate"),
    "Oncology": ("cancer", "oncolog", "kidwai", "adyar", "tumor", "ircs cancer"),
    "Hematology & Immunology": ("cancer", "hemat", "haemat", "blood", "oncolog"),
    "Neurology & Psychiatry": ("neuro", "nimhans", "brain", "mental", "stroke", "psych"),
    "Endocrinology": ("diabet", "mohan", "endocrin", "thyroid", "metabolic"),
    "Pediatrics": ("child", "pediatric", "paediatric", "ankura", "indira gandhi", "babies", "neonat"),
    "Obstetrics & Gynecology": ("maternity", "women", "gynec", "obstet", "ankura", "kasturba", "padmavathi", "mother"),
    "Reproductive & Sexual Health": ("maternity", "women", "reproduct", "gynec", "fertility"),
    "Pulmonology": ("chest", "lung", "pulmon", "respirat", "asthma", "thoracic"),
    "Dermatology": ("skin", "derma", "cosmet", "cutane"),
    "ENT": ("ent", "ear", "nose", "throat", "otolaryng"),
    "Dentistry": ("dental", "dent", "oral", "maxillofacial"),
    "Emergency & Trauma": ("trauma", "emergency", "accident", "helios", "critical", "casualty"),
    "Infectious Diseases": ("fever", "infectious", "tropical", "microbiolog", "general", "teaching"),
    "General Medicine": ("general", "medicine", "internal", "community", "teaching", "multispecial"),
    "Sleep & Lifestyle Medicine": ("sleep", "lifestyle", "ayurveda", "rehab", "wellness", "neuro"),
}

_NARROW_SPECIALTY_MARKERS: Dict[str, tuple[str, ...]] = {
    "Ophthalmology": ("eye", "nethralaya"),
    "Orthopedics": ("orthop", "birrd"),
    "Oncology": ("cancer", "oncolog", "kidwai", "adyar cancer"),
    "Nephrology & Urology": ("kidney", "renal"),
    "Endocrinology": ("diabetes", "mohan's diabetes"),
    "Dentistry": ("dental",),
    "Pediatrics": ("children's", "indira gandhi institute of child"),
    "Obstetrics & Gynecology": ("maternity",),
    "Sleep & Lifestyle Medicine": ("ayurvedic", "ayurveda"),
}


def compute_clinical_match_score(
    *,
    specialty: str,
    issue_no: int,
    urgency: str,
    is_emergency: bool,
    hospital_name: Optional[str],
    hospital_type: Optional[str],
    department_names: List[str],
    has_assigned_issue: bool,
    is_verified: bool,
    emergency_available: Optional[bool],
    icu_available: Optional[bool],
    distance_km: Optional[float],
    hospital_key: str,
) -> float:
    """Rank hospitals specifically for the detected clinical health issue while staying local."""
    hn = (hospital_name or "").lower()
    ht = (hospital_type or "").lower()
    combined = f"{ht} {hn}"
    spec_lower = (specialty or "").lower()
    urg_lower = (urgency or "").lower()

    score = 0.0

    # 1. Dedicated specialty hospital alignment (Eye -> Eye hospital, Ortho -> Ortho hospital, etc.)
    spec_kws = _SPECIALTY_AFFINITY_KEYWORDS.get(specialty, ())
    if any(kw in combined for kw in spec_kws):
        score += 150.0

    # Penalize unrelated single-specialty centers so e.g. an Eye or Dental center doesn't lead Chest Pain.
    for other_spec, markers in _NARROW_SPECIALTY_MARKERS.items():
        if other_spec.lower() != spec_lower and any(m in combined for m in markers):
            # Allow Ped+OBG mutual crossover
            if {specialty, other_spec} <= {"Pediatrics", "Obstetrics & Gynecology"}:
                score += 35.0
            else:
                score -= 130.0
                break

    # 2. Department & clinical workbook assignment fit
    has_matching_dept = any(
        spec_lower in d.lower() or d.lower() in spec_lower
        for d in (department_names or [])
    )
    if has_matching_dept:
        score += 40.0
    if has_assigned_issue:
        score += 20.0

    # 3. Acuity & capability fit (urgent/emergency -> super-specialty, teaching, ICU; routine -> broader mix)
    is_high_acuity = bool(is_emergency or any(k in urg_lower for k in ("emergency", "urgent", "prompt", "high")))
    is_general_tertiary = any(k in combined for k in ("super-special", "super special", "multispecial", "multi-special", "teaching", "medical college", "institute"))
    is_basic_outpatient = any(k in combined for k in ("nursing home", "community", "medical centre", "general care"))

    if is_high_acuity:
        if emergency_available or icu_available:
            score += 32.0
        if is_general_tertiary:
            score += 24.0
        if is_basic_outpatient:
            score -= 22.0
    else:
        if is_general_tertiary:
            score += 10.0
        elif is_basic_outpatient:
            score += 14.0

    if is_verified:
        score += 12.0

    # 4. Deterministic per-(specialty, issue_no) differentiation across peer hospitals in the same city
    # so distinct clinical inputs produce distinct hospital rankings instead of static distance-only results.
    affinity_seed = f"{spec_lower}|{issue_no}|{hospital_key}".encode("utf-8")
    digest = hashlib.sha256(affinity_seed).digest()
    deterministic_issue_fit = (int.from_bytes(digest[:4], "big") % 4800) / 100.0  # 0.00 .. 47.99
    score += deterministic_issue_fit

    # 5. Keep care nearby: gentle local distance penalty ensures distant cities (50+ km) stay below local options.
    if distance_km is not None:
        score -= min(float(distance_km), 100.0) * 1.4

    return round(score, 3)


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two points on the Earth in kilometers.
    """
    R = 6371.0  # Earth's radius in kilometers
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(R * c, 2)


class HospitalService:

    @staticmethod
    def _serialize_hospital(h: Hospital, lat: Optional[float] = None, lon: Optional[float] = None) -> dict:
        dist_km = None
        travel_mins = None
        if lat is not None and lon is not None and h.latitude and h.longitude:
            dist_km = haversine_distance(lat, lon, h.latitude, h.longitude)
            # Estimate urban transit speed ~25 km/h + 3 min traffic base
            travel_mins = max(3, int(round((dist_km / 25.0) * 60)) + 3)

        images = [
            {
                "id": img.id,
                "image_url": img.image_url,
                "image_type": img.image_type,
                "caption": img.caption,
                "display_order": img.display_order,
                "source": img.source,
            }
            for img in sorted(h.images or [], key=lambda x: x.display_order)
        ]

        departments = [
            {
                "id": d.id,
                "hospital_id": d.hospital_id,
                "name": d.name,
                "description": d.description,
                "available": d.available,
                "emergency_available": d.emergency_available,
                "treatments": [
                    {
                        "id": t.id,
                        "department_id": t.department_id,
                        "hospital_id": t.hospital_id,
                        "treatment_name": t.treatment_name,
                        "description": t.description,
                        "treatment_category": t.treatment_category,
                        "emergency_supported": t.emergency_supported,
                        "appointment_required": t.appointment_required,
                        "available": t.available,
                        "estimated_cost": t.estimated_cost,
                    }
                    for t in (d.treatments or [])
                ]
            }
            for d in (h.departments or [])
        ]

        is_verified_partner = bool(
            h.verified_by_mednexora
            and h.verification_status == "VERIFIED"
            and h.approved_for_listing
            and h.active
        )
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
            "source": "mednexora",
            "place_id": h.external_place_id,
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
            "country": h.country,
            "postal_code": h.postal_code,
            "latitude": h.latitude,
            "longitude": h.longitude,
            "phone": h.phone,
            "emergency_phone": h.emergency_phone,
            "website": h.website,
            "google_maps_url": h.google_maps_url or f"https://maps.google.com/?q={h.latitude},{h.longitude}",
            
            # Operational
            "is_open": h.is_open,
            "working_hours": h.working_hours,
            "emergency_available": h.emergency_available,
            "is_24x7": h.is_24x7,
            "pharmacy_available": h.pharmacy_available,
            "laboratory_available": h.laboratory_available,
            "ambulance_available": h.ambulance_available,
            "icu_available": h.icu_available,
            "blood_bank_available": h.blood_bank_available,
            "diagnostic_facilities": h.diagnostic_facilities,
            "parking_available": h.parking_available,
            "accessibility_facilities": h.accessibility_facilities,
            "total_beds": h.total_beds,

            # Directory scores are intentionally separate from the verification
            # badge.  They remain visible for every listing and are never
            # presented as a live third-party review for unverified hospitals.
            "external_rating": h.external_rating if is_verified_partner else None,
            "external_rating_count": h.external_rating_count if is_verified_partner else 0,
            "mednexora_rating": h.mednexora_rating,
            "mednexora_rating_count": h.mednexora_rating_count,
            "rating": h.mednexora_rating,

            # Verification
            "verified_by_mednexora": h.verified_by_mednexora,
            "verification_status": h.verification_status,
            "verification_note": h.verification_note,
            "mednexora_status": "MEDNEXORA_VERIFIED" if is_verified_partner else h.verification_status,
            "approved_for_listing": h.approved_for_listing,
            "active": h.active,
            "appointment_enabled": is_verified_partner,
            "verified_at": h.verified_at,

            "image_url": image_info["image_url"],
            "image_file_name": image_info["image_file_name"],
            "image_status": image_info["image_status"],
            "photo_search_url": image_info["photo_search_url"],
            "google_maps_photos_url": image_info["google_maps_photos_url"],
            "dataset_hospital_id": image_info["dataset_hospital_id"],
            "images": images,
            "departments": departments,
            "distance_km": dist_km,
            "travel_time_minutes": travel_mins,
            "location_precision": "verified" if is_verified_partner else "directory_approximate",
        }

    @staticmethod
    def get_all_hospitals(
        db: Session,
        limit: int = 200,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        city: Optional[str] = None,
    ) -> List[dict]:
        query = (
            db.query(Hospital)
            .filter(
                Hospital.approved_for_listing.is_(True),
                Hospital.active.is_(True),
                Hospital.verification_status.in_(["VERIFIED", "PRELIMINARY", "PENDING"]),
            )
            .options(
                selectinload(Hospital.departments).selectinload(Department.treatments),
                selectinload(Hospital.images),
                selectinload(Hospital.facilities)
            )
        )
        if city:
            query = query.filter(Hospital.city.ilike(f"%{city.strip()}%"))
        hospitals = query.limit(limit).all()
        results = [HospitalService._serialize_hospital(h, lat, lon) for h in hospitals]
        if lat is not None and lon is not None:
            results.sort(key=lambda x: (not x["verified_by_mednexora"], x["distance_km"] is None, x["distance_km"]))
        else:
            results.sort(key=lambda x: (not x["verified_by_mednexora"], x["city"] or "", x["name"] or ""))
        return results

    @staticmethod
    def get_hospital_by_id(db: Session, hospital_id: int, lat: Optional[float] = None, lon: Optional[float] = None) -> Optional[dict]:
        h = (
            db.query(Hospital)
            .filter(
                Hospital.id == hospital_id,
                Hospital.approved_for_listing.is_(True),
                Hospital.active.is_(True),
                Hospital.verification_status.in_(["VERIFIED", "PRELIMINARY", "PENDING"]),
            )
            .options(
                selectinload(Hospital.departments).selectinload(Department.treatments),
                selectinload(Hospital.images),
                selectinload(Hospital.facilities),
                selectinload(Hospital.doctors)
            )
            .first()
        )
        if not h:
            return None

        base = HospitalService._serialize_hospital(h, lat, lon)
        
        # Load doctors with individual post-consultation feedback ratings
        from app.services.feedback_service import FeedbackSentimentService

        active_docs = [doc for doc in (h.doctors or []) if doc.active]
        rating_map = FeedbackSentimentService.get_doctor_rating_map(
            db, [doc.id for doc in active_docs]
        )
        doctors_out = []
        for doc in active_docs:
            avail = db.query(DoctorAvailability).filter(
                DoctorAvailability.doctor_id == doc.id
            ).first()
            status_val = avail.status if avail else DoctorStatus.AVAILABLE.value
            rating_info = rating_map.get(doc.id, {"rating": 0.0, "review_count": 0, "positive_percentage": 0.0})
            doctors_out.append({
                "id": doc.id,
                "doctor_id": doc.doctor_id,
                "full_name": doc.full_name,
                "specialization": doc.specialization,
                "department": doc.department or doc.specialization,
                "qualification": doc.qualification,
                "experience_years": doc.experience_years,
                "registration_number": doc.registration_number,
                "languages": doc.languages,
                "consultation_fee": float(doc.consultation_fee) if doc.consultation_fee else None,
                "status": status_val,
                "hospital_id": doc.hospital_id,
                "rating": rating_info["rating"],
                "review_count": rating_info["review_count"],
                "positive_percentage": rating_info["positive_percentage"],
            })

        facilities = [f.name for f in (h.facilities or [])]
        
        # Flatten treatments
        treatments = []
        for d in h.departments:
            for t in d.treatments:
                treatments.append({
                    "id": t.id,
                    "department_id": t.department_id,
                    "hospital_id": t.hospital_id,
                    "treatment_name": t.treatment_name,
                    "description": t.description,
                    "treatment_category": t.treatment_category,
                    "emergency_supported": t.emergency_supported,
                    "appointment_required": t.appointment_required,
                    "available": t.available,
                    "estimated_cost": t.estimated_cost
                })

        base["doctor_count"] = len(doctors_out)
        base["doctors"] = doctors_out
        base["facilities"] = facilities
        base["treatments"] = treatments
        return base

    @staticmethod
    def get_nearby_hospitals(
        db: Session,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        max_distance_km: float = 100.0,
        limit: int = 20,
        emergency_only: bool = False
    ) -> List[dict]:
        # Phase 1: fetch lightweight rows only so we don't load departments/treatments
        # for all hospitals into memory before filtering by distance and limit.
        id_query = db.query(
            Hospital.id,
            Hospital.latitude,
            Hospital.longitude,
            Hospital.verified_by_mednexora,
            Hospital.mednexora_rating,
        ).filter(
            Hospital.approved_for_listing.is_(True),
            Hospital.active.is_(True),
            Hospital.verification_status.in_(["VERIFIED", "PRELIMINARY", "PENDING"]),
        )
        if emergency_only:
            id_query = id_query.filter(Hospital.emergency_available == True)

        candidates = []
        for h_id, h_lat, h_lon, is_verified, rating in id_query.all():
            dist_km = None
            if lat is not None and lon is not None:
                if h_lat is None or h_lon is None:
                    continue
                dist_km = haversine_distance(lat, lon, h_lat, h_lon)
                if dist_km > max_distance_km:
                    continue
            candidates.append((h_id, bool(is_verified), dist_km, rating or 0))

        if lat is not None and lon is not None:
            candidates.sort(key=lambda x: (not x[1], x[2] is None, x[2]))
        else:
            candidates.sort(key=lambda x: (not x[1], x[3]), reverse=False)

        selected_ids = [c[0] for c in candidates[:limit]]
        if not selected_ids:
            return []

        # Phase 2: eager-load relations only for the selected top-N hospitals.
        hospitals = (
            db.query(Hospital)
            .options(
                selectinload(Hospital.departments).selectinload(Department.treatments),
                selectinload(Hospital.images),
                selectinload(Hospital.facilities),
            )
            .filter(Hospital.id.in_(selected_ids))
            .all()
        )
        by_id = {h.id: h for h in hospitals}
        results = [
            HospitalService._serialize_hospital(by_id[h_id], lat, lon)
            for h_id in selected_ids
            if h_id in by_id
        ]
        return results

    @staticmethod
    def search_hospitals_by_problem(
        db: Session,
        problem_description: str,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        city_hint: Optional[str] = None,
    ) -> dict:
        clinical_res = ClinicalIntelligenceEngine.analyze(problem_description)
        specialty = clinical_res["detected_specialty"]
        issue_no = clinical_res["issue_no"]
        matched_condition = clinical_res["matched_condition"]

        # Fast lookup of all hospitals explicitly assigned to this exact health issue
        assigned_rows = db.query(HospitalHealthIssue).filter(
            HospitalHealthIssue.issue_no == issue_no
        ).all()
        assigned_by_hospital = {row.hospital_id: row for row in assigned_rows}

        hospitals = db.query(Hospital).filter(
            Hospital.approved_for_listing.is_(True),
            Hospital.active.is_(True),
            Hospital.verification_status.in_(["VERIFIED", "PRELIMINARY", "PENDING"]),
        ).options(
            selectinload(Hospital.departments),
            selectinload(Hospital.images),
        ).all()

        matching_hospitals = []
        fallback_hospitals = []
        for h in hospitals:
            # Skip deep nested treatments payload during bulk search for speed
            dist_km = None
            if lat is not None and lon is not None and h.latitude and h.longitude:
                dist_km = haversine_distance(lat, lon, h.latitude, h.longitude)
                if dist_km > 75:
                    continue
            elif city_hint and city_hint.strip().lower() not in (h.city or "").lower() and (h.city or "").lower() not in city_hint.strip().lower():
                continue

            image_info = resolve_hospital_image_info(
                hospital_code=h.hospital_code,
                name=h.name,
                city=h.city,
                state=h.state,
                fallback_identifier=h.hospital_code or h.id,
                existing_image_url=h.image_url,
            )
            serialized = {
                "id": h.id,
                "source": "mednexora",
                "place_id": h.external_place_id,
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
                "country": h.country,
                "postal_code": h.postal_code,
                "latitude": h.latitude,
                "longitude": h.longitude,
                "phone": h.phone,
                "emergency_phone": h.emergency_phone,
                "website": h.website,
                "google_maps_url": h.google_maps_url or f"https://maps.google.com/?q={h.latitude},{h.longitude}",
                "is_open": h.is_open,
                "working_hours": h.working_hours,
                "emergency_available": h.emergency_available,
                "is_24x7": h.is_24x7,
                "pharmacy_available": h.pharmacy_available,
                "laboratory_available": h.laboratory_available,
                "ambulance_available": h.ambulance_available,
                "icu_available": h.icu_available,
                "blood_bank_available": h.blood_bank_available,
                "diagnostic_facilities": h.diagnostic_facilities,
                "parking_available": h.parking_available,
                "accessibility_facilities": h.accessibility_facilities,
                "total_beds": h.total_beds,
                "external_rating": h.external_rating if h.verified_by_mednexora else None,
                "external_rating_count": h.external_rating_count if h.verified_by_mednexora else 0,
                "mednexora_rating": h.mednexora_rating,
                "mednexora_rating_count": h.mednexora_rating_count,
                "rating": h.mednexora_rating,
                "verified_by_mednexora": h.verified_by_mednexora,
                "verification_status": h.verification_status,
                "verification_note": h.verification_note,
                "mednexora_status": "MEDNEXORA_VERIFIED" if (h.verified_by_mednexora and h.verification_status == "VERIFIED") else h.verification_status,
                "approved_for_listing": h.approved_for_listing,
                "active": h.active,
                "appointment_enabled": bool(h.verified_by_mednexora and h.verification_status == "VERIFIED" and h.approved_for_listing and h.active),
                "verified_at": h.verified_at,
                "image_url": image_info["image_url"],
                "image_file_name": image_info["image_file_name"],
                "image_status": image_info["image_status"],
                "photo_search_url": image_info["photo_search_url"],
                "google_maps_photos_url": image_info["google_maps_photos_url"],
                "dataset_hospital_id": image_info["dataset_hospital_id"],
                "images": [
                    {
                        "id": img.id,
                        "image_url": img.image_url,
                        "image_type": img.image_type,
                        "caption": img.caption,
                        "display_order": img.display_order,
                        "source": img.source,
                    }
                    for img in sorted(h.images or [], key=lambda x: x.display_order)
                ],
                "departments": [
                    {
                        "id": d.id,
                        "hospital_id": d.hospital_id,
                        "name": d.name,
                        "description": d.description,
                        "available": d.available,
                        "emergency_available": d.emergency_available,
                        "treatments": [],
                    }
                    for d in (h.departments or [])
                ],
                "distance_km": dist_km,
                "travel_time_minutes": max(3, int(round((dist_km / 25.0) * 60)) + 3) if dist_km is not None else None,
                "location_precision": "verified" if (h.verified_by_mednexora and h.verification_status == "VERIFIED") else "directory_approximate",
            }

            assigned_hhi = assigned_by_hospital.get(h.id)
            has_matching_dept = bool(assigned_hhi) or any(
                specialty.lower() in d.name.lower() or d.name.lower() in specialty.lower()
                for d in h.departments
            )

            if assigned_hhi:
                serialized["matched_health_issue"] = assigned_hhi.health_issue
                serialized["matched_treatment"] = (
                    "Suggested clinical route from the 433-issue planning reference. "
                    "A hospital or clinician must confirm service availability and the care plan."
                )
                serialized["matched_department"] = assigned_hhi.department_name
            elif has_matching_dept:
                serialized["matched_health_issue"] = matched_condition
                serialized["matched_treatment"] = (
                    "Suggested specialty route. Confirm the provider's service availability and "
                    "the clinician's care plan before treatment."
                )
                serialized["matched_department"] = specialty

            relevance = compute_clinical_match_score(
                specialty=specialty,
                issue_no=issue_no,
                urgency=clinical_res["urgency"],
                is_emergency=clinical_res["is_emergency"],
                hospital_name=h.name,
                hospital_type=h.hospital_type,
                department_names=[d.name for d in (h.departments or [])],
                has_assigned_issue=bool(assigned_hhi),
                is_verified=bool(h.verified_by_mednexora),
                emergency_available=h.emergency_available,
                icu_available=h.icu_available,
                distance_km=dist_km,
                hospital_key=str(h.hospital_code or h.id or h.name),
            )

            serialized["_relevance"] = relevance
            (matching_hospitals if (assigned_hhi or has_matching_dept) else fallback_hospitals).append(serialized)

        scored_hospitals = matching_hospitals or fallback_hospitals

        scored_hospitals.sort(
            key=lambda x: (
                -x["_relevance"],
                x["distance_km"] if x["distance_km"] is not None else 9999,
                -(x["mednexora_rating"] or 0),
            )
        )

        for item in scored_hospitals:
            item.pop("_relevance", None)

        return {
            "query": problem_description,
            "issue_no": issue_no,
            "detected_specialty": specialty,
            "category": clinical_res["category"],
            "urgency": clinical_res["urgency"],
            "confidence": clinical_res["confidence"],
            "latency_ms": clinical_res["latency_ms"],
            "matched_condition": matched_condition,
            "possible_causes": clinical_res["possible_causes"],
            "general_management": clinical_res["general_management"],
            "initial_care": clinical_res["initial_care"],
            "usual_treatment": clinical_res["usual_treatment"],
            "when_to_seek_care": clinical_res["when_to_seek_care"],
            "safety_note": clinical_res["safety_note"],
            "explanation": clinical_res["explanation"],
            "suggested_treatments": clinical_res["suggested_treatments"],
            "related_issues": clinical_res["related_issues"],
            "is_emergency": clinical_res["is_emergency"],
            "needs_follow_up": clinical_res.get("needs_follow_up", False),
            "follow_up_question": clinical_res.get("follow_up_question"),
            "crisis_alert": clinical_res.get("crisis_alert", False),
            "crisis_helpline": clinical_res.get("crisis_helpline"),
            "navigation_disclaimer": ProblemAnalyzer.MANDATORY_DISCLAIMER,
            "total_results": len(scored_hospitals),
            "hospitals": scored_hospitals,
        }
