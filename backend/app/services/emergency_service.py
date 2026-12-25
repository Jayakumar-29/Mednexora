"""
MedNexora Emergency Assistance Service.
Manages the 16 canonical emergency categories, department routing,
GPS-based nearby hospital discovery (preserving verified/unverified honesty),
emergency request lifecycle (REQUESTED -> ACKNOWLEDGED -> UNDER_ASSESSMENT ->
ACCEPTED -> IN_TREATMENT -> TRANSFERRED -> COMPLETED / CANCELLED),
escalation rules, and cross-portal notifications.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.appointment import (
    DoctorStatus,
    EmergencyCase,
    Notification,
)
from app.models.hospital import Hospital
from app.models.receptionist_emergency import EmergencyNotificationLog, EmergencyStatusHistory
from app.models.user import Doctor, Patient, Receptionist
from app.services.doctor_portal_service import DoctorPortalService
from app.services.event_processor import QueueEventProcessor
from app.services.google_places_service import GooglePlacesError, GooglePlacesService
from app.services.hospital_service import HospitalService, haversine_distance
from app.services.openstreetmap_service import OpenStreetMapError, OpenStreetMapService


EMERGENCY_CATEGORIES: List[Dict[str, Any]] = [
    {
        "id": "ROAD_ACCIDENT",
        "name": "Road Accident",
        "description": "Traffic collisions, falls, fractures, head/spinal trauma, or crush injuries.",
        "departments": ["Emergency Medicine", "Trauma Surgery", "Orthopaedics"],
        "guidance": "Keep the injured person still unless in immediate danger. Control visible bleeding with firm pressure.",
    },
    {
        "id": "HEART_ATTACK",
        "name": "Heart Attack Symptoms",
        "description": "Crushing chest pain, radiating arm/jaw pain, cold sweats, sudden dizziness.",
        "departments": ["Emergency Medicine", "Cardiology"],
        "guidance": "Call 112 immediately. Keep the person seated calmly and avoid physical exertion.",
    },
    {
        "id": "STROKE",
        "name": "Stroke Symptoms",
        "description": "Face drooping, arm weakness, slurred speech, sudden confusion, or vision loss.",
        "departments": ["Emergency Medicine", "Neurology"],
        "guidance": "Note the exact time symptoms started. Do not give food, water, or oral medication.",
    },
    {
        "id": "BREATHING_DIFFICULTY",
        "name": "Breathing Difficulty",
        "description": "Severe shortness of breath, choking, asthma crisis, or bluish lips/nails.",
        "departments": ["Emergency Medicine", "Pulmonology"],
        "guidance": "Keep the patient upright in a comfortable position and loosen tight clothing.",
    },
    {
        "id": "SEVERE_BLEEDING",
        "name": "Severe Bleeding",
        "description": "Heavy, uncontrolled external bleeding or deep lacerations.",
        "departments": ["Emergency Medicine", "Trauma Surgery"],
        "guidance": "Apply steady direct pressure using clean cloth. Do not remove soaked dressings; add layers on top.",
    },
    {
        "id": "UNCONSCIOUSNESS",
        "name": "Unconsciousness",
        "description": "Person is unresponsive, collapsed, or cannot be woken.",
        "departments": ["Emergency Medicine", "Critical Care", "Neurology"],
        "guidance": "Call 112 immediately. Check breathing and place in recovery position if breathing normally.",
    },
    {
        "id": "SEIZURES",
        "name": "Seizures",
        "description": "Convulsions, sudden loss of awareness with jerking movements, or prolonged fits.",
        "departments": ["Emergency Medicine", "Neurology"],
        "guidance": "Clear sharp objects nearby and protect the head. Never place anything inside the mouth.",
    },
    {
        "id": "BURNS",
        "name": "Burns",
        "description": "Thermal, electrical, or chemical burns covering sensitive or large body areas.",
        "departments": ["Emergency Medicine", "Plastic Surgery"],
        "guidance": "Cool thermal burns gently with running water for 15–20 minutes. Do not apply ice or ointments.",
    },
    {
        "id": "POISONING",
        "name": "Poisoning",
        "description": "Suspected chemical, medication overdose, snakebite, or toxic ingestion.",
        "departments": ["Emergency Medicine", "Toxicology"],
        "guidance": "Keep the container/substance label for clinical inspection. Do not induce vomiting unless instructed by a doctor.",
    },
    {
        "id": "ALLERGIC_REACTION",
        "name": "Severe Allergic Reaction",
        "description": "Rapid facial/throat swelling, hives, wheezing, or suspected anaphylaxis.",
        "departments": ["Emergency Medicine", "Immunology"],
        "guidance": "Watch breathing closely and seek emergency stabilization without delay.",
    },
    {
        "id": "ABDOMINAL_PAIN",
        "name": "Severe Abdominal Pain",
        "description": "Sudden unbearable abdominal pain, persistent vomiting, or abdominal rigidity.",
        "departments": ["Emergency Medicine", "Gastroenterology", "General Surgery"],
        "guidance": "Avoid painkillers or food until evaluated by emergency clinicians.",
    },
    {
        "id": "PREGNANCY_EMERGENCY",
        "name": "Pregnancy Emergency",
        "description": "Heavy bleeding, severe abdominal pain, seizures, reduced fetal movement, or premature labor.",
        "departments": ["Emergency Medicine", "Obstetrics"],
        "guidance": "Transport safely in left lateral tilt if possible and inform the obstetrics desk ahead of arrival.",
    },
    {
        "id": "CHILD_EMERGENCY",
        "name": "Child Emergency",
        "description": "High fever with lethargy, pediatric breathing distress, dehydration, or pediatric trauma.",
        "departments": ["Emergency Medicine", "Paediatrics"],
        "guidance": "Keep the child calm and monitor responsiveness and breathing continuously.",
    },
    {
        "id": "DIABETIC_EMERGENCY",
        "name": "Severe Diabetic Complications",
        "description": "Dangerously low blood sugar, confusion, fruity breath, or DKA warning signs.",
        "departments": ["Emergency Medicine", "Endocrinology"],
        "guidance": "Do not give oral fluids if drowsy or unconscious. Carry recent glucose readings or medications.",
    },
    {
        "id": "SEPSIS_INFECTION",
        "name": "Suspected Infection or Sepsis",
        "description": "High fever or hypothermia, rapid heart rate, confusion, shivering, or sudden weakness.",
        "departments": ["Emergency Medicine", "Critical Care", "Infectious Diseases"],
        "guidance": "Prompt emergency evaluation is essential; mention recent infections or surgeries.",
    },
    {
        "id": "OTHER",
        "name": "Other Medical Emergency",
        "description": "Any other urgent or potentially life-threatening medical condition needing immediate assessment.",
        "departments": ["Emergency Medicine", "General Medicine"],
        "guidance": "Contact 112/108 if symptoms worsen rapidly or patient cannot travel safely.",
    },
]

EMERGENCY_CATEGORY_BY_NAME = {c["name"].lower(): c for c in EMERGENCY_CATEGORIES}
EMERGENCY_CATEGORY_BY_ID = {c["id"].lower(): c for c in EMERGENCY_CATEGORIES}

EMERGENCY_STATUSES = [
    "REQUESTED",
    "ACKNOWLEDGED",
    "UNDER_ASSESSMENT",
    "ACCEPTED",
    "IN_TREATMENT",
    "TRANSFERRED",
    "COMPLETED",
    "CANCELLED",
]

_LEGACY_TO_CANONICAL_STATUS = {
    "INCOMING": "REQUESTED",
    "NEW": "REQUESTED",
    "ARRIVED": "ACKNOWLEDGED",
    "TRIAGED": "UNDER_ASSESSMENT",
    "UNDER TRIAGE": "UNDER_ASSESSMENT",
    "ASSIGNED": "ACCEPTED",
    "UNDER TREATMENT": "IN_TREATMENT",
    "ADMITTED": "IN_TREATMENT",
    "STABILIZED": "IN_TREATMENT",
    "DISCHARGED": "COMPLETED",
}


def normalize_emergency_status(raw: Optional[str]) -> str:
    if not raw:
        return "REQUESTED"
    up = raw.strip().upper()
    if up in EMERGENCY_STATUSES:
        return up
    return _LEGACY_TO_CANONICAL_STATUS.get(up, up)


def resolve_category_meta(category_input: Optional[str]) -> Dict[str, Any]:
    key = (category_input or "").strip().lower()
    if key in EMERGENCY_CATEGORY_BY_ID:
        return EMERGENCY_CATEGORY_BY_ID[key]
    if key in EMERGENCY_CATEGORY_BY_NAME:
        return EMERGENCY_CATEGORY_BY_NAME[key]
    return EMERGENCY_CATEGORIES[-1]


class EmergencyService:
    """Shared emergency service orchestrating Patient, Doctor, Receptionist & Admin workflows."""

    NATIONAL_HELPLINE = "112"
    AMBULANCE_HELPLINE = "108"
    SAFETY_DISCLAIMER = (
        "MedNexora Emergency Assistance coordinates notifications with participating hospitals, "
        "but does NOT replace government emergency services (112 / 108) and does NOT guarantee "
        "ambulance dispatch or acceptance. Call 112 immediately for life-threatening emergencies."
    )

    @staticmethod
    def serialize_emergency(db: Session, ec: EmergencyCase, include_clinical: bool = True) -> Dict[str, Any]:
        canonical_status = normalize_emergency_status(ec.arrival_status)
        try:
            relevant_depts = json.loads(getattr(ec, "relevant_departments_json", None) or "[]")
        except Exception:
            relevant_depts = []
        try:
            vitals = json.loads(getattr(ec, "vital_signs_json", None) or "{}")
        except Exception:
            vitals = {}
        try:
            docs = json.loads(getattr(ec, "uploaded_documents_json", None) or "[]")
        except Exception:
            docs = []

        history_rows = (
            db.query(EmergencyStatusHistory)
            .filter(EmergencyStatusHistory.emergency_case_id == ec.id)
            .order_by(EmergencyStatusHistory.created_at.asc())
            .all()
        )
        notif_rows = (
            db.query(EmergencyNotificationLog)
            .filter(EmergencyNotificationLog.emergency_case_id == ec.id)
            .order_by(EmergencyNotificationLog.created_at.desc())
            .all()
        )

        hosp = ec.hospital
        base = {
            "id": ec.id,
            "case_id": ec.case_id,
            "patient_id": ec.patient_id,
            "hospital_id": ec.hospital_id,
            "hospital_name": hosp.name if hosp else "Partner Hospital",
            "hospital_address": hosp.address if hosp else None,
            "hospital_emergency_phone": (hosp.emergency_phone or hosp.phone) if hosp else None,
            "hospital_verified": bool(hosp and hosp.verified_by_mednexora and hosp.verification_status == "VERIFIED"),
            "patient_name": ec.patient_name,
            "patient_phone": ec.patient_phone,
            "emergency_category": getattr(ec, "emergency_category", None) or "Other Medical Emergency",
            "relevant_departments": relevant_depts,
            "patient_symptoms": ec.patient_symptoms,
            "latitude": ec.latitude,
            "longitude": ec.longitude,
            "location_address": ec.location_address,
            "arrival_status": ec.arrival_status,
            "status": canonical_status,
            "priority": ec.priority,
            "assigned_doctor_id": ec.assigned_doctor_id,
            "assigned_doctor_name": ec.assigned_doctor.full_name if ec.assigned_doctor else None,
            "acknowledged": bool(ec.acknowledged_at) or canonical_status not in ("REQUESTED", "CANCELLED"),
            "acknowledged_at": ec.acknowledged_at.isoformat() if ec.acknowledged_at else None,
            "escalation_level": getattr(ec, "escalation_level", 0) or 0,
            "reception_notes": getattr(ec, "reception_notes", None),
            "transfer_notes": getattr(ec, "transfer_notes", None),
            "decline_reason": getattr(ec, "decline_reason", None),
            "created_at": ec.created_at.isoformat() if ec.created_at else None,
            "updated_at": ec.updated_at.isoformat() if getattr(ec, "updated_at", None) else None,
            "status_history": [
                {
                    "id": h.id,
                    "status": h.status,
                    "previous_status": h.previous_status,
                    "changed_by_role": h.changed_by_role,
                    "note": h.note,
                    "created_at": h.created_at.isoformat() if h.created_at else None,
                }
                for h in history_rows
            ],
            "notifications_sent": len(notif_rows),
        }

        if include_clinical:
            base.update({
                "vital_signs": vitals,
                "medical_history": getattr(ec, "medical_history", None),
                "allergies": getattr(ec, "allergies", None),
                "triage_assessment": getattr(ec, "triage_assessment", None),
                "specialist_coordination": getattr(ec, "specialist_coordination", None),
                "resolution_notes": ec.resolution_notes,
                "uploaded_documents": docs,
            })
        return base

    @classmethod
    def discover_nearby_emergency_hospitals(
        cls,
        db: Session,
        lat: Optional[float],
        lon: Optional[float],
        category: Optional[str] = None,
        radius_meters: int = 30000,
        limit: int = 20,
    ) -> Dict[str, Any]:
        """
        Finds nearby hospitals from real DB coordinates + live public directory where available.
        Strictly preserves honest verified vs unverified/unknown emergency availability.
        """
        cat_meta = resolve_category_meta(category) if category else None
        target_depts = [d.lower() for d in (cat_meta["departments"] if cat_meta else [])]

        # 1. Load MedNexora-managed hospitals (sorted by true distance)
        db_hospitals = db.query(Hospital).options(
            joinedload(Hospital.departments),
            joinedload(Hospital.facilities),
            joinedload(Hospital.images),
        ).filter(Hospital.active.is_(True), Hospital.approved_for_listing.is_(True)).all()

        results: List[Dict[str, Any]] = []
        seen_keys = set()

        for h in db_hospitals:
            serialized = HospitalService._serialize_hospital(h, lat, lon)
            dist = serialized.get("distance_km")
            if lat is not None and lon is not None and dist is not None and dist > (radius_meters / 1000.0):
                continue

            is_verified = bool(h.verified_by_mednexora and h.verification_status == "VERIFIED")
            if is_verified and h.emergency_available is True:
                emg_status_label = "VERIFIED_AVAILABLE"
                emg_status_text = "Verified 24/7 Emergency Department"
            elif is_verified and h.emergency_available is False:
                emg_status_label = "NO_EMERGENCY_UNIT"
                emg_status_text = "No dedicated 24/7 ER reported"
            else:
                emg_status_label = "UNVERIFIED"
                emg_status_text = "Emergency availability unverified — call hospital or 112 first"

            dept_names = [d.name for d in (h.departments or []) if d.available]
            dept_match = any(
                any(td in dn.lower() or dn.lower() in td for td in target_depts)
                for dn in dept_names
            ) if target_depts else False

            facilities_verified = []
            if is_verified:
                if h.icu_available:
                    facilities_verified.append("ICU")
                if h.ambulance_available:
                    facilities_verified.append("Ambulance")
                if h.blood_bank_available:
                    facilities_verified.append("Blood Bank")
                if h.diagnostic_facilities:
                    facilities_verified.append("24/7 Diagnostics")
            else:
                facilities_verified = ["Unverified — confirm on call"]

            serialized.update({
                "can_dispatch_in_app": is_verified,
                "emergency_availability_status": emg_status_label,
                "emergency_availability_text": emg_status_text,
                "verified_emergency_facilities": facilities_verified,
                "matches_category_department": dept_match,
                "directions_url": (
                    f"https://www.google.com/maps/dir/?api=1&origin={lat},{lon}&destination={h.latitude},{h.longitude}&travelmode=driving"
                    if lat is not None and lon is not None
                    else f"https://www.google.com/maps/search/?api=1&query={h.latitude},{h.longitude}"
                ),
            })
            results.append(serialized)
            if h.external_place_id:
                seen_keys.add(h.external_place_id)
            seen_keys.add(h.name.lower())

        # 2. Live OpenStreetMap / Google Places discovery when GPS coordinates provided
        live_provider = "mednexora_db"
        if lat is not None and lon is not None:
            live_places = []
            try:
                if GooglePlacesService.configured():
                    live_places = GooglePlacesService.nearby_hospitals(lat, lon, radius_meters, limit=15)
                    live_provider = "hybrid_google"
                else:
                    live_places = OpenStreetMapService.nearby_hospitals(lat, lon, radius_meters, limit=15)
                    live_provider = "hybrid_osm"
            except (GooglePlacesError, OpenStreetMapError):
                pass

            for place in live_places:
                pid = place.get("place_id")
                pname = (place.get("name") or "").lower()
                if (pid and pid in seen_keys) or pname in seen_keys:
                    continue
                seen_keys.add(pname)
                pdist = place.get("distance_km")
                if pdist is None and place.get("latitude") and place.get("longitude"):
                    pdist = haversine_distance(lat, lon, place["latitude"], place["longitude"])
                travel = max(3, int(round((pdist / 25.0) * 60)) + 3) if pdist is not None else None
                results.append({
                    "id": place.get("id") or f"ext_{uuid.uuid4().hex[:8]}",
                    "source": place.get("source", "openstreetmap"),
                    "place_id": pid,
                    "name": place.get("name"),
                    "address": place.get("address") or "Address not published",
                    "latitude": place.get("latitude"),
                    "longitude": place.get("longitude"),
                    "distance_km": pdist,
                    "travel_time_minutes": travel,
                    "phone": place.get("phone"),
                    "emergency_phone": place.get("phone"),
                    "emergency_available": None,
                    "verified_by_mednexora": False,
                    "verification_status": "EXTERNAL_DIRECTORY",
                    "departments": [],
                    "image_url": place.get("image_url"),
                    "can_dispatch_in_app": False,
                    "emergency_availability_status": "UNKNOWN",
                    "emergency_availability_text": "Public directory listing — call hospital or 112 directly",
                    "verified_emergency_facilities": ["Unknown / Unverified"],
                    "matches_category_department": False,
                    "directions_url": f"https://www.google.com/maps/dir/?api=1&origin={lat},{lon}&destination={place.get('latitude')},{place.get('longitude')}&travelmode=driving",
                })

        # Sort closest first, prioritizing MedNexora emergency-verified facilities near the user
        results.sort(
            key=lambda x: (
                not bool(x.get("can_dispatch_in_app") and x.get("emergency_available")),
                x.get("distance_km") if x.get("distance_km") is not None else 9999.0,
            )
        )

        return {
            "provider": live_provider,
            "helpline_national": cls.NATIONAL_HELPLINE,
            "helpline_ambulance": cls.AMBULANCE_HELPLINE,
            "disclaimer": cls.SAFETY_DISCLAIMER,
            "category": cat_meta,
            "total": len(results[:limit]),
            "hospitals": results[:limit],
        }

    @classmethod
    def submit_emergency_request(
        cls,
        db: Session,
        *,
        hospital_id: int,
        patient_name: str,
        patient_phone: str,
        emergency_category: str,
        patient_symptoms: str,
        patient_id: Optional[int] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        location_address: Optional[str] = None,
        medical_history: Optional[str] = None,
        allergies: Optional[str] = None,
        uploaded_documents: Optional[List[Dict[str, Any]]] = None,
        actor_user_id: Optional[int] = None,
        actor_role: str = "patient",
    ) -> EmergencyCase:
        hospital = db.query(Hospital).filter(Hospital.id == hospital_id).first()
        if not hospital:
            raise HTTPException(status_code=404, detail="Selected hospital not found in MedNexora network.")

        cat_meta = resolve_category_meta(emergency_category)
        now = datetime.now(timezone.utc)
        case_code = f"EMG-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"

        # Match relevant specialist doctor or emergency doctor at hospital (for routing only, NOT auto-accepted)
        hosp_doctors = db.query(Doctor).filter(Doctor.hospital_id == hospital.id, Doctor.active.is_(True)).all()
        target_depts = [d.lower() for d in cat_meta["departments"]]
        relevant_docs = [
            d for d in hosp_doctors
            if any(td in (d.specialization or "").lower() or (d.specialization or "").lower() in td for td in target_depts)
        ]
        emergency_docs = [
            d for d in hosp_doctors
            if "emergency" in (d.specialization or "").lower() or "trauma" in (d.specialization or "").lower()
        ]
        primary_doc = (emergency_docs[0] if emergency_docs else (relevant_docs[0] if relevant_docs else (hosp_doctors[0] if hosp_doctors else None)))

        safe_docs = []
        for doc_item in (uploaded_documents or [])[:5]:
            safe_docs.append({
                "name": str(doc_item.get("name", "medical-document"))[:120],
                "content_type": str(doc_item.get("content_type", "application/octet-stream"))[:80],
                "size_bytes": int(doc_item.get("size_bytes", 0)),
                "summary_note": str(doc_item.get("summary_note", ""))[:400],
            })

        ec = EmergencyCase(
            case_id=case_code,
            patient_id=patient_id,
            hospital_id=hospital.id,
            assigned_doctor_id=primary_doc.id if primary_doc else None,
            patient_name=patient_name.strip(),
            patient_phone=patient_phone.strip(),
            emergency_category=cat_meta["name"],
            relevant_departments_json=json.dumps(cat_meta["departments"]),
            patient_symptoms=patient_symptoms.strip(),
            latitude=latitude,
            longitude=longitude,
            location_address=location_address,
            medical_history=medical_history,
            allergies=allergies,
            uploaded_documents_json=json.dumps(safe_docs) if safe_docs else None,
            arrival_status="REQUESTED",
            priority="CRITICAL",
            escalation_level=0,
            last_notified_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(ec)
        db.flush()

        db.add(EmergencyStatusHistory(
            emergency_case_id=ec.id,
            status="REQUESTED",
            previous_status=None,
            changed_by_user_id=actor_user_id,
            changed_by_role=actor_role,
            note=f"Emergency request submitted for {cat_meta['name']}. Awaiting hospital acknowledgement (never auto-accepted).",
            created_at=now,
        ))

        # Notify emergency team doctors + relevant specialists + hospital receptionists directly (no manual forwarding needed)
        notified_users = set()
        docs_to_notify = list({d.id: d for d in (emergency_docs + relevant_docs + ([primary_doc] if primary_doc else [])) if d and d.user_id}.values())
        for d in docs_to_notify[:5]:
            notified_users.add(d.user_id)
            db.add(Notification(
                user_id=d.user_id,
                title=f"EMERGENCY REQUEST ({case_code}) · {cat_meta['name']}",
                message=f"{patient_name} ({patient_phone}) requested urgent emergency care at {hospital.name}: {patient_symptoms[:150]}",
                category="EMERGENCY_ALERT",
                priority="CRITICAL",
                related_entity_type="EmergencyCase",
                related_entity_id=ec.id,
            ))
            db.add(EmergencyNotificationLog(
                emergency_case_id=ec.id,
                recipient_user_id=d.user_id,
                recipient_role="doctor",
                status="SENT",
                detail=f"Notified Dr. {d.full_name} ({d.specialization})",
            ))

        receptionists = db.query(Receptionist).filter(Receptionist.hospital_id == hospital.id, Receptionist.active.is_(True)).all()
        for r in receptionists:
            if r.user_id and r.user_id not in notified_users:
                notified_users.add(r.user_id)
                db.add(Notification(
                    user_id=r.user_id,
                    title=f"ER Arrival Coordination ({case_code})",
                    message=f"{cat_meta['name']} request for {patient_name}. Coordinate ER bay & alert response team.",
                    category="EMERGENCY_COORDINATION",
                    priority="CRITICAL",
                    related_entity_type="EmergencyCase",
                    related_entity_id=ec.id,
                ))
                db.add(EmergencyNotificationLog(
                    emergency_case_id=ec.id,
                    recipient_user_id=r.user_id,
                    recipient_role="receptionist",
                    status="SENT",
                    detail=f"Notified front desk {r.receptionist_id}",
                ))

        db.commit()
        db.refresh(ec)
        return ec

    @classmethod
    def update_emergency_lifecycle(
        cls,
        db: Session,
        *,
        ec: EmergencyCase,
        new_status: str,
        actor_user_id: Optional[int],
        actor_role: str,
        note: Optional[str] = None,
        doctor: Optional[Doctor] = None,
        decline_reason: Optional[str] = None,
        triage_assessment: Optional[str] = None,
        specialist_coordination: Optional[str] = None,
        transfer_notes: Optional[str] = None,
        resolution_notes: Optional[str] = None,
        allergies: Optional[str] = None,
        medical_history: Optional[str] = None,
        vital_signs: Optional[Dict[str, Any]] = None,
        priority: Optional[str] = None,
        recalculate_queue: bool = True,
    ) -> Dict[str, Any]:
        canonical = normalize_emergency_status(new_status)
        if canonical not in EMERGENCY_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid emergency status: {new_status}")

        # Clinical safety enforcement: receptionists cannot accept, decline, or decide clinical emergency triage
        if actor_role == "receptionist":
            raise HTTPException(
                status_code=403,
                detail="Receptionists can coordinate arrival and notify staff, but clinical triage/acceptance requires a licensed doctor.",
            )

        prev = normalize_emergency_status(ec.arrival_status)
        now = datetime.now(timezone.utc)
        ec.arrival_status = canonical
        ec.updated_at = now
        if canonical in ("ACKNOWLEDGED", "UNDER_ASSESSMENT", "ACCEPTED", "IN_TREATMENT") and not ec.acknowledged_at:
            ec.acknowledged_at = now
        if doctor and canonical in ("ACCEPTED", "UNDER_ASSESSMENT", "IN_TREATMENT"):
            ec.assigned_doctor_id = doctor.id
        if decline_reason:
            ec.decline_reason = decline_reason
        if triage_assessment is not None:
            ec.triage_assessment = triage_assessment
        if specialist_coordination is not None:
            ec.specialist_coordination = specialist_coordination
        if transfer_notes is not None:
            ec.transfer_notes = transfer_notes
        if resolution_notes is not None:
            ec.resolution_notes = resolution_notes
        if allergies is not None:
            ec.allergies = allergies
        if medical_history is not None:
            ec.medical_history = medical_history
        if vital_signs is not None:
            ec.vital_signs_json = json.dumps(vital_signs)
        if priority:
            ec.priority = priority.upper()

        db.add(EmergencyStatusHistory(
            emergency_case_id=ec.id,
            status=canonical,
            previous_status=prev,
            changed_by_user_id=actor_user_id,
            changed_by_role=actor_role,
            note=note or decline_reason or transfer_notes or resolution_notes or f"Updated to {canonical}",
            created_at=now,
        ))

        # Notify patient on status progression
        if ec.patient_id:
            DoctorPortalService.notify_patient(
                db,
                ec.patient_id,
                title=f"Emergency Status: {canonical.replace('_', ' ')} ({ec.case_id})",
                message=(
                    f"{ec.hospital.name if ec.hospital else 'Hospital'} updated emergency {ec.case_id} to {canonical}."
                    + (f" Note: {note}" if note else "")
                ),
                category="EMERGENCY_STATUS",
                priority="CRITICAL",
                entity_type="EmergencyCase",
                entity_id=ec.id,
            )

        # Notify hospital receptionists of clinical acceptance / transfer / completion
        receptionists = db.query(Receptionist).filter(Receptionist.hospital_id == ec.hospital_id, Receptionist.active.is_(True)).all()
        for r in receptionists:
            if r.user_id:
                db.add(Notification(
                    user_id=r.user_id,
                    title=f"ER Update {ec.case_id}: {canonical}",
                    message=f"Doctor updated emergency {ec.case_id} ({ec.patient_name}) to {canonical}.",
                    category="EMERGENCY_COORDINATION",
                    priority="HIGH",
                    related_entity_type="EmergencyCase",
                    related_entity_id=ec.id,
                ))

        db.commit()

        recalculated = 0
        notified_patients = 0
        target_doc = doctor or ec.assigned_doctor
        if recalculate_queue and target_doc and canonical in ("ACCEPTED", "IN_TREATMENT", "COMPLETED", "TRANSFERRED", "CANCELLED"):
            is_done = canonical in ("COMPLETED", "TRANSFERRED", "CANCELLED")
            res = QueueEventProcessor.process_event(
                db=db,
                event_type="EMERGENCY_COMPLETED" if is_done else "EMERGENCY_PRIORITIZED",
                doctor_id=target_doc.id,
                hospital_id=target_doc.hospital_id,
                payload={"case_id": ec.case_id, "status": canonical},
                event_time=now,
            )
            recalculated = res.get("recalculated_count", 0)
            notified_patients = DoctorPortalService.notify_affected_waiting_patients(
                db,
                target_doc,
                f"Emergency response update ({ec.case_id}: {canonical})",
                res.get("predictions", {}),
            )
            db.commit()

        return {
            "case_id": ec.case_id,
            "status": canonical,
            "recalculated_count": recalculated,
            "patients_notified": notified_patients,
        }

    @classmethod
    def check_and_escalate(cls, db: Session, ec: EmergencyCase, force: bool = False) -> bool:
        """Escalates unacknowledged emergency requests according to rules."""
        canonical = normalize_emergency_status(ec.arrival_status)
        if canonical != "REQUESTED" or ec.acknowledged_at is not None:
            return False
        now = datetime.now(timezone.utc)
        created = ec.created_at.replace(tzinfo=timezone.utc) if ec.created_at and ec.created_at.tzinfo is None else (ec.created_at or now)
        if not force and (now - created) < timedelta(minutes=2):
            return False

        ec.escalation_level = (getattr(ec, "escalation_level", 0) or 0) + 1
        ec.last_notified_at = now

        # Escalate to all active doctors at that hospital + receptionists
        docs = db.query(Doctor).filter(Doctor.hospital_id == ec.hospital_id, Doctor.active.is_(True)).all()
        for d in docs:
            if d.user_id:
                db.add(Notification(
                    user_id=d.user_id,
                    title=f"ESCALATED Emergency ({ec.case_id}) L{ec.escalation_level}",
                    message=f"Unacknowledged {ec.emergency_category or 'Emergency'} from {ec.patient_name}. Immediate acknowledgement required.",
                    category="EMERGENCY_ESCALATION",
                    priority="CRITICAL",
                    related_entity_type="EmergencyCase",
                    related_entity_id=ec.id,
                ))
                db.add(EmergencyNotificationLog(
                    emergency_case_id=ec.id,
                    recipient_user_id=d.user_id,
                    recipient_role="doctor",
                    status="ESCALATED",
                    attempt_count=ec.escalation_level + 1,
                    escalated=True,
                    detail=f"Auto-escalated to Dr. {d.full_name}",
                ))
        db.commit()
        return True
