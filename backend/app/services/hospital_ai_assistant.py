"""Complete DB-grounded ChatGPT Hospital & Medical Assistance Engine.

Provides concise, medical-grade conversational triage, tablet/medicine guidance,
hospital directory & facility details, real-time appointment slot lookup, Hybrid
ML/DL waiting-time explanations, and booking guidance across 29 languages of India.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session, joinedload, selectinload

from app.ai.clinical_engine import ClinicalIntelligenceEngine
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine
from app.core.config import settings
from app.llm.safety import ClinicalSafetyInterceptor
from app.models.appointment import (
    Appointment,
    AppointmentSlot,
    AppointmentStatus,
    DoctorAvailability,
    DoctorStatus,
    SlotStatus,
)
from app.models.hospital import Department, Hospital
from app.models.user import Doctor, Patient
from app.services.indian_languages import (
    INDIAN_LANGUAGES,
    resolve_language,
    translate_markdown_text,
)
from app.services.open_medical_knowledge import OpenMedicalKnowledge

logger = logging.getLogger(__name__)

_EMERGENCY_KEYWORDS = (
    "chest pain", "heart attack", "can't breathe", "cannot breathe",
    "shortness of breath", "difficulty breathing", "breathless",
    "unconscious", "fainted", "heavy bleeding", "severe bleeding",
    "stroke", "paralysis", "seizure", "convulsion", "trauma", "accident",
    "cardiac arrest", "choking", "poisoning", "critical emergency",
)

_OPENAI_FAIL_CACHE: Dict[str, Tuple[str, float]] = {}

_SYMPTOM_VERBS_OR_TERMS = (
    "pain", "fever", "cough", "cold", "headache", "migraine", "rash", "itch",
    "allergy", "vomit", "nausea", "diarrhea", "stomach", "acidity", "burn",
    "fracture", "swelling", "dizziness", "vertigo", "blur", "blurred vision",
    "eye", "ear", "tooth", "throat", "breathing", "asthma", "diabetes",
    "blood pressure", "bp", "sugar", "thyroid", "infection", "chills",
    "fatigue", "weakness", "pregnancy", "joint", "knee", "backache", "symptom",
    "sick", "ill", "hurt", "injury", "wound", "bleeding",
)

_MEDICINE_QUERY_TERMS = (
    "tablet", "tablets", "pill", "pills", "medicine", "medicines", "medication",
    "syrup", "capsule", "ointment", "inhaler", "drops", "antibiotic", "painkiller",
    "paracetamol", "acetaminophen", "dolo", "crocin", "calpol", "ibuprofen",
    "combiflam", "aceclofenac", "diclofenac", "pantoprazole", "pan 40", "pan40",
    "omeprazole", "rabeprazole", "antacid", "gelusil", "digene", "amoxicillin",
    "augmentin", "azithromycin", "cefixime", "ciprofloxacin", "cetirizine", "levocetirizine",
    "montelukast", "metformin", "amlodipine", "atorvastatin", "rosuvastatin",
    "aspirin", "ecosprin", "ors", "zinc", "multivitamin", "side effect", "dosage",
)


class HospitalAIAssistant:
    """Conversational ChatGPT + DB-Grounded Hospital & Clinical Care Concierge."""

    @classmethod
    def chat(
        cls,
        message: str,
        db: Optional[Session] = None,
        patient: Optional[Patient] = None,
        history: Optional[List[Dict[str, str]]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        ctx = context or {}
        lang_meta = resolve_language(ctx.get("language"), message)

        # 1. Clinical safety & emergency check (including pre-classifier red-flag & self-harm crisis)
        safety_emg, safety_symptom = ClinicalSafetyInterceptor.evaluate(message)
        msg_lower = message.lower()
        keyword_emg = any(term in msg_lower for term in _EMERGENCY_KEYWORDS)
        from app.ai.clinical_engine import detect_red_flag_emergency
        red_flag_hit = detect_red_flag_emergency(message)
        is_emergency = bool(safety_emg or keyword_emg or red_flag_hit)

        # 2. Gather live DB facts (hospitals, doctors, free slots, patient appointments/waits, clinical engine)
        live_facts = cls._gather_live_context(
            db=db,
            patient=patient,
            message=message,
            history=history,
            context=ctx,
            is_emergency=is_emergency,
        )

        # 3. Try live GenAI providers (OpenAI -> Groq -> Gemini) with full MedNexora + open-source RAG context
        ai_reply, llm_provider, openai_status = cls._call_live_llm_providers(
            message=message,
            history=history,
            lang_meta=lang_meta,
            live_facts=live_facts,
            is_emergency=is_emergency,
            safety_symptom=safety_symptom,
        )
        if ai_reply:
            return {
                "reply": ai_reply,
                "is_emergency": is_emergency or live_facts.get("clinical_is_emergency", False),
                "suggested_actions": cls._build_suggested_actions(live_facts, is_emergency),
                "detected_intent": "EMERGENCY_TRIAGE" if is_emergency else live_facts.get("primary_intent", "HOSPITAL_ASSISTANCE"),
                "language": lang_meta["code"],
                "language_name": lang_meta["name"],
                "language_native": lang_meta["native_name"],
                "provider": llm_provider,
                "openai_status": "ok",
            }

        # 4. Full DB-grounded conversational response + 29-language translation + Key Points in English
        english_body, key_points_en = cls._build_grounded_hospital_response(
            message=message,
            live_facts=live_facts,
            is_emergency=is_emergency,
            safety_symptom=safety_symptom,
        )

        final_reply = cls._format_multilingual_reply(
            english_body=english_body,
            key_points_en=key_points_en,
            lang_meta=lang_meta,
        )

        return {
            "reply": final_reply,
            "is_emergency": is_emergency or live_facts.get("clinical_is_emergency", False),
            "suggested_actions": cls._build_suggested_actions(live_facts, is_emergency),
            "detected_intent": "EMERGENCY_TRIAGE" if is_emergency else live_facts.get("primary_intent", "HOSPITAL_ASSISTANCE"),
            "language": lang_meta["code"],
            "language_name": lang_meta["name"],
            "language_native": lang_meta["native_name"],
            "provider": "mednexora_grounded_engine",
            "openai_status": openai_status,
        }

    @staticmethod
    def _has_any_term(text: str, terms: Tuple[str, ...]) -> bool:
        for k in terms:
            if k in ("₹", "24/7"):
                if k in text:
                    return True
            elif re.search(rf"\b{re.escape(k)}\b", text):
                return True
        return False

    @classmethod
    def _detect_topics(cls, message: str, history: Optional[List[Dict[str, str]]] = None) -> Dict[str, bool]:
        q = message.lower()
        recent_user = " ".join(
            h.get("content", "").lower() for h in (history or [])[-4:] if h.get("role") == "user"
        )
        combined = f"{q} {recent_user}"
        has_any = cls._has_any_term

        has_wait = has_any(q, (
            "wait", "waiting", "delay", "late", "queue", "turn",
            "how long", "how much time", "minutes", "ahead", "eta", "timetrix",
        ))
        has_slots = has_any(q, (
            "slot", "slots", "free slot", "available slot", "free time", "availability",
            "when will", "when is", "openings", "today", "tomorrow", "timing", "schedule",
            "10 min", "5 min", "15 min", "10min", "5min", "15min",
        ))
        has_booking = has_any(q, (
            "book", "booking", "appointment", "appointments", "consult", "visit doctor", "how to book",
            "make an appointment", "schedule an appointment", "step",
        ))
        has_payment_fees = has_any(q, (
            "fee", "fees", "cost", "price", "charge", "rupee", "rupees", "rs", "₹", "pay", "payment",
            "upi", "gpay", "phonepe", "paytm", "net banking", "netbanking", "card",
            "wallet", "offline", "online", "receptionist", "counter", "cash",
        ))
        has_token_card = has_any(q, (
            "token", "digital card", "pass", "receipt", "appointment code", "check in", "check-in",
        ))
        has_reschedule = has_any(q, (
            "reschedule", "cancel", "postpone", "change date", "change time", "refund",
        ))
        has_medicine = has_any(q, _MEDICINE_QUERY_TERMS)
        has_prescription = has_any(q, (
            "nexoralens", "converter", "convert prescription", "paper prescription",
            "digital prescription", "prescription sheet", "scan prescription", "upload prescription",
        ))
        has_doctors = has_any(q, (
            "doctor", "doctors", "specialist", "physician", "qualification", "experience",
            "language", "languages", "speak", "dr", "dr.", "registration",
        ))
        has_general_faq = has_any(q, (
            "document", "id proof", "bring", "how early", "family",
            "someone else", "mother", "father", "child", "elderly", "wheelchair",
        ))
        has_hospital_info = has_any(q, (
            "hospital", "hospitals", "facility", "facilities", "icu", "bed", "beds",
            "pharmacy", "lab", "ambulance", "blood bank", "parking", "department",
            "departments", "treatment", "address", "phone", "contact", "24/7",
            "hours", "near me", "kmch", "apollo", "psg", "gknm",
        ))
        has_symptom = (
            not has_medicine
            and has_any(q, _SYMPTOM_VERBS_OR_TERMS)
        ) or (
            not (
                has_medicine or has_wait or has_slots or has_booking
                or has_payment_fees or has_token_card or has_reschedule
                or has_prescription or has_general_faq or has_hospital_info
            )
            and any(k in combined for k in ("symptom", "feel", "suffering", "diagnos", "health issue"))
        )

        return {
            "wait_time": has_wait,
            "free_slots": has_slots,
            "booking": has_booking,
            "payment_fees": has_payment_fees,
            "token_card": has_token_card,
            "reschedule_cancel": has_reschedule,
            "medicine_tablet": has_medicine,
            "prescription": has_prescription,
            "doctors": has_doctors,
            "general_faq": has_general_faq,
            "hospital_info": has_hospital_info,
            "symptom": has_symptom,
        }

    @classmethod
    def _gather_live_context(
        cls,
        db: Optional[Session],
        patient: Optional[Patient],
        message: str,
        history: Optional[List[Dict[str, str]]],
        context: Dict[str, Any],
        is_emergency: bool,
    ) -> Dict[str, Any]:
        topics = cls._detect_topics(message, history)
        location_hint = str(context.get("location") or "").strip()
        city_hint = location_hint.split(",")[0].strip() if location_hint else ""

        facts: Dict[str, Any] = {
            "topics": topics,
            "location": location_hint or "your selected city",
            "city_hint": city_hint,
            "patient_appointments": [],
            "verified_hospitals": [],
            "matched_hospitals": [],
            "free_slots": [],
            "emergency_hospitals": [],
            "clinical_analysis": None,
            "clinical_is_emergency": False,
            "primary_intent": "HOSPITAL_ASSISTANCE",
        }

        if is_emergency:
            facts["primary_intent"] = "EMERGENCY_TRIAGE"
        elif topics["medicine_tablet"]:
            facts["primary_intent"] = "MEDICINE_INFO"
        elif topics["wait_time"]:
            facts["primary_intent"] = "WAITING_TIME"
        elif topics["free_slots"]:
            facts["primary_intent"] = "FREE_SLOTS"
        elif topics["reschedule_cancel"]:
            facts["primary_intent"] = "RESCHEDULE_CANCEL"
        elif topics["booking"]:
            facts["primary_intent"] = "BOOK_APPOINTMENT"
        elif topics["symptom"]:
            facts["primary_intent"] = "CLINICAL_TRIAGE"

        # Fast clinical analysis only when symptom or emergency triage is relevant
        if topics["symptom"] or is_emergency:
            try:
                ClinicalIntelligenceEngine.initialize()
                clinical = ClinicalIntelligenceEngine.analyze(message)
                facts["clinical_analysis"] = clinical
                facts["clinical_is_emergency"] = bool(clinical.get("is_emergency"))
            except Exception as exc:
                logger.warning("Clinical engine analysis skipped: %s", exc)

        # Agentic live open-source medical RAG (OpenFDA, NIH MedlinePlus, Wikipedia — zero API key required)
        is_pure_ops = bool(
            (topics["booking"] or topics["free_slots"] or topics["wait_time"] or topics["payment_fees"] or topics["reschedule_cancel"] or topics["hospital_info"] or topics["doctors"])
            and not (topics["medicine_tablet"] or topics["symptom"])
        )
        if not is_pure_ops and (topics["medicine_tablet"] or topics["symptom"]):
            try:
                ext = OpenMedicalKnowledge.retrieve(message, is_medicine=bool(topics["medicine_tablet"]))
                if ext.get("sources"):
                    facts["open_source_medical"] = ext["sources"]
            except Exception as exc:
                logger.debug("External open-source RAG skipped: %s", exc)

        if db is None:
            return facts

        needs_apts = bool(
            patient is not None and (
                topics["wait_time"] or topics["token_card"] or topics["reschedule_cancel"] or topics["booking"]
            )
        )
        # 1. Patient's active appointments + Hybrid ML/DL wait prediction (only when appointment/queue/booking asked)
        if needs_apts:
            apts = (
                db.query(Appointment)
                .options(
                    joinedload(Appointment.hospital),
                    joinedload(Appointment.doctor),
                    joinedload(Appointment.queue_entry),
                )
                .filter(Appointment.patient_id == patient.id)
                .order_by(Appointment.scheduled_at.desc())
                .limit(5)
                .all()
            )
            for apt in apts:
                pred = None
                if topics["wait_time"] and apt.status in (
                    AppointmentStatus.CONFIRMED.value,
                    AppointmentStatus.WAITING.value,
                    AppointmentStatus.IN_CONSULTATION.value,
                ):
                    try:
                        pred = HybridWaitingTimeEngine.predict(db, apt.id, persist_prediction=False)
                    except Exception:
                        pred = None
                facts["patient_appointments"].append({
                    "id": apt.id,
                    "appointment_code": apt.appointment_code,
                    "status": apt.status,
                    "department": apt.department,
                    "hospital_id": apt.hospital_id,
                    "hospital_name": apt.hospital.name if apt.hospital else "Hospital",
                    "doctor_name": apt.doctor.full_name if apt.doctor else "Doctor",
                    "scheduled_at": apt.scheduled_at.strftime("%b %d, %Y at %I:%M %p") if apt.scheduled_at else "Scheduled",
                    "token": apt.queue_entry.token if apt.queue_entry else None,
                    "queue_position": apt.queue_entry.queue_position if apt.queue_entry else None,
                    "estimated_wait_minutes": (
                        int(round(pred["estimated_wait_minutes"]))
                        if pred and pred.get("estimated_wait_minutes") is not None
                        else (apt.queue_entry.estimated_wait_minutes if apt.queue_entry else None)
                    ),
                    "patients_ahead": pred.get("patients_ahead") if pred else None,
                    "predicted_start": pred.get("predicted_consultation_start") if pred else None,
                    "top_factors": pred.get("top_factors", []) if pred else [],
                })

        needs_hospitals = bool(
            is_emergency
            or topics["hospital_info"]
            or topics["booking"]
            or topics["payment_fees"]
            or topics["doctors"]
            or topics["free_slots"]
        )
        if not needs_hospitals:
            return facts

        # 2. Fast two-step hospital lookup (lightweight score pass -> eager load ONLY top matches)
        all_hospitals = (
            db.query(Hospital)
            .filter(Hospital.active.is_(True), Hospital.approved_for_listing.is_(True))
            .all()
        )

        msg_tokens = [tok for tok in re.split(r"[^a-z0-9]+", message.lower()) if len(tok) >= 3]
        stop_words = {
            "the", "and", "for", "with", "how", "when", "what", "where", "which", "about",
            "hospital", "hospitals", "appointment", "appointments", "slot", "slots",
            "wait", "waiting", "time", "free", "book", "booking", "doctor", "doctors",
            "care", "help", "can", "you", "tell", "give", "near", "me", "my", "please",
            "india", "medical", "center", "centre", "clinic",
        }
        meaningful_tokens = [t for t in msg_tokens if t not in stop_words]

        hospital_id_ctx = context.get("hospital_id")
        matched: List[Tuple[int, Hospital]] = []
        verified_list: List[Hospital] = []
        emergency_list: List[Hospital] = []

        for h in all_hospitals:
            is_verified = bool(h.verified_by_mednexora and h.verification_status == "VERIFIED")
            if is_verified:
                verified_list.append(h)
            if h.emergency_available:
                emergency_list.append(h)

            score = 0
            h_name_l = (h.name or "").lower()
            h_city_l = (h.city or "").lower()
            h_code_l = (h.hospital_code or "").lower()

            if hospital_id_ctx and h.id == hospital_id_ctx:
                score += 100
            if h_code_l and h_code_l in message.lower():
                score += 90
            for tok in meaningful_tokens:
                if tok in h_name_l:
                    score += 30
                elif tok in h_city_l:
                    score += 15
            if city_hint and city_hint.lower() in h_city_l:
                score += 5
            if is_verified:
                score += 4

            if score >= 15:
                matched.append((score, h))

        matched.sort(key=lambda item: (-item[0], item[1].name or ""))
        selected_ids = [h.id for _, h in matched[:5]]
        if not selected_ids:
            city_verified = [h for h in verified_list if city_hint and city_hint.lower() in (h.city or "").lower()]
            selected_ids = [h.id for h in (city_verified or verified_list or all_hospitals)[:5]]

        selected_hospitals = (
            db.query(Hospital)
            .filter(Hospital.id.in_(selected_ids))
            .options(
                selectinload(Hospital.departments).selectinload(Department.treatments),
                selectinload(Hospital.doctors),
                selectinload(Hospital.facilities),
            )
            .all()
            if selected_ids
            else []
        )
        # Batch availability lookup to prevent N+1 queries
        doc_ids = [doc.id for h in selected_hospitals for doc in (h.doctors or [])[:8]]
        avail_map: Dict[int, str] = {}
        if doc_ids:
            for av in db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id.in_(doc_ids)).all():
                if av.doctor_id not in avail_map:
                    avail_map[av.doctor_id] = av.status

        def _serialize_hospital_for_ai(h: Hospital) -> Dict[str, Any]:
            from app.services.payment_service import PaymentService

            tier_fee, tier_label = PaymentService.get_hospital_tier_fee(h)
            depts = []
            for d in (h.departments or [])[:8]:
                tx = [
                    f"{t.treatment_name} ({t.estimated_cost})" if t.estimated_cost else t.treatment_name
                    for t in (d.treatments or [])[:4]
                ]
                depts.append({"name": d.name, "treatments": tx})
            docs = []
            for doc in (h.doctors or [])[:8]:
                docs.append({
                    "id": doc.id,
                    "name": doc.full_name,
                    "specialization": doc.specialization,
                    "qualification": doc.qualification,
                    "experience_years": doc.experience_years,
                    "registration_number": doc.registration_number,
                    "languages": doc.languages,
                    "consultation_fee": float(doc.consultation_fee) if doc.consultation_fee else tier_fee,
                    "status": avail_map.get(doc.id, "AWAITING_DOCTOR_SLOTS"),
                })
            return {
                "id": h.id,
                "hospital_code": h.hospital_code,
                "name": h.name,
                "hospital_type": h.hospital_type,
                "hospital_tier": tier_label,
                "tier_fee_inr": tier_fee,
                "ownership_category": h.ownership_category,
                "verified_by_mednexora": True,
                "address": h.address,
                "city": h.city,
                "state": h.state,
                "postal_code": h.postal_code,
                "phone": h.phone,
                "emergency_phone": h.emergency_phone,
                "website": h.website,
                "working_hours": h.working_hours,
                "is_24x7": h.is_24x7,
                "emergency_available": h.emergency_available,
                "icu_available": h.icu_available,
                "pharmacy_available": h.pharmacy_available,
                "laboratory_available": h.laboratory_available,
                "ambulance_available": h.ambulance_available,
                "blood_bank_available": h.blood_bank_available,
                "parking_available": h.parking_available,
                "accessibility_facilities": h.accessibility_facilities,
                "total_beds": h.total_beds,
                "departments": depts,
                "doctors": docs,
                "facilities": [f.name for f in (h.facilities or [])[:8]],
            }

        facts["matched_hospitals"] = [_serialize_hospital_for_ai(h) for h in selected_hospitals]
        facts["verified_hospitals"] = [
            {"id": h.id, "name": h.name, "city": h.city, "hospital_code": h.hospital_code}
            for h in verified_list[:12]
        ]
        facts["emergency_hospitals"] = [
            {
                "name": h.name,
                "city": h.city,
                "phone": h.phone,
                "emergency_phone": h.emergency_phone or "108",
                "address": h.address,
            }
            for h in emergency_list[:5]
        ]

        # 3. Live upcoming free appointment slots (only fetched when booking/slot questions asked)
        if not (topics["free_slots"] or topics["booking"]):
            return facts

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        slot_query = (
            db.query(AppointmentSlot)
            .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
            .join(Hospital, Doctor.hospital_id == Hospital.id)
            .options(joinedload(AppointmentSlot.doctor).joinedload(Doctor.hospital))
            .filter(
                AppointmentSlot.status == SlotStatus.AVAILABLE.value,
                AppointmentSlot.booked_count < AppointmentSlot.capacity,
                AppointmentSlot.starts_at >= now_utc,
                Hospital.verified_by_mednexora.is_(True),
                Hospital.active.is_(True),
            )
            .order_by(AppointmentSlot.starts_at.asc())
        )
        matched_ids = {h.id for h in selected_hospitals if h.verified_by_mednexora}
        all_open_slots = slot_query.limit(40).all()

        prioritized_slots = [
            s for s in all_open_slots
            if s.doctor and s.doctor.hospital_id in matched_ids
        ] or all_open_slots

        # Filter by specialty if detected or mentioned
        detected_spec = (facts["clinical_analysis"] or {}).get("detected_specialty", "")
        if detected_spec:
            spec_slots = [
                s for s in prioritized_slots
                if s.doctor and detected_spec.lower() in (s.doctor.specialization or "").lower()
            ]
            if spec_slots:
                prioritized_slots = spec_slots

        seen_slot_keys = set()
        formatted_slots = []
        for s in prioritized_slots:
            if not s.doctor or not s.doctor.hospital:
                continue
            key = (s.doctor.hospital.name, s.doctor.full_name, s.starts_at.strftime("%Y-%m-%d %H:%M"))
            if key in seen_slot_keys:
                continue
            seen_slot_keys.add(key)
            formatted_slots.append({
                "slot_id": s.id,
                "hospital_name": s.doctor.hospital.name,
                "city": s.doctor.hospital.city,
                "doctor_name": s.doctor.full_name,
                "specialization": s.doctor.specialization,
                "date": s.starts_at.strftime("%a, %b %d"),
                "time": s.starts_at.strftime("%I:%M %p"),
                "remaining_capacity": max(0, s.capacity - s.booked_count),
            })
            if len(formatted_slots) >= 10:
                break

        facts["free_slots"] = formatted_slots
        return facts

    @classmethod
    def _build_system_prompt(
        cls,
        lang_meta: Dict[str, str],
        live_facts: Dict[str, Any],
        is_emergency: bool,
        safety_symptom: Optional[str],
    ) -> str:
        lang_name = lang_meta["name"]
        native_name = lang_meta["native_name"]
        if lang_meta["code"] == "en":
            language_instruction = (
                "Respond in simple, patient-friendly, medical-grade English, and end with a concise '### Key Points' section (max 4 short bullets)."
            )
        else:
            language_instruction = (
                f"Write the complete, concise patient-friendly response in clear everyday {lang_name} ({native_name}) "
                f"using native {lang_name} script. Keep drug generic names, proper hospital names, codes, and times clear. "
                f"End with a brief '### Key Points' section (max 4 short bullets)."
            )

        return (
            "You are the AI Patient Assistant for MedNexora.\n"
            "COMPLETE MEDNEXORA PROJECT KNOWLEDGE:\n"
            "- Patient Portal (/patient & /patient/dashboard, login at /login): Find nearby hospitals by GPS (144+ hospitals), symptom matching (433 health conditions), doctor-published slots (10m Consultation, 5m Follow-up, 15m Detailed Review), exact consultation fees (Rs 500 Multispeciality, Rs 300 Health Centre/Moderate, Rs 200 Clinic/Normal, Rs 0 extra surcharge), Online (UPI/Net Banking/Card/Wallet) & Offline (Pay at Receptionist), daily sequential Token (#1, #2...), Digital Appointment Card, Live Queue & Waiting TimeTrix (patient-measured consultation duration + ML prediction), Medical Report Analyzer (PDF/JPG/PNG upload, 55+ biomarkers, highlights out-of-range values against printed reference ranges, saves record), Digital Prescriptions & NexoraLens OCR (TrOCR + WinRT), Post-Consultation Feedback, 29 Indian languages, and Emergency SOS (108/112, Tele-MANAS 14416).\n"
            "- Hospital Staff Portal (/hospital/login): Unified role-based login for Doctors (/doctor), Admins (/admin), and Receptionists (/receptionist).\n\n"
            "RESPONSE RULES:\n"
            "- Answer ONLY what the patient asked concisely and accurately using live DB context AND any open_source_medical (OpenFDA / MedlinePlus / Wikipedia) facts provided.\n"
            "- For tablets/medicines: explain generic/brand name, purpose, typical adult dosing/meal timing (before vs after food), key warnings, and advise doctor verification.\n"
            "- Never invent prices, slots, or diagnoses. Never output technical jargon or unrelated boilerplate.\n\n"
            f"LANGUAGE REQUIREMENT:\n{language_instruction}\n\n"
            f"EMERGENCY STATUS: {'URGENT EMERGENCY (' + (safety_symptom or 'critical symptoms') + ') — instruct calling 108 / 112 immediately!' if is_emergency else 'Non-emergency'}\n\n"
            f"LIVE CONTEXT (JSON):\n{json.dumps(live_facts, default=str, ensure_ascii=False)}"
        )

    @classmethod
    def _call_google_gemini(
        cls,
        gem_key: str,
        system_prompt: str,
        message: str,
        history: Optional[List[Dict[str, str]]],
    ) -> Tuple[Optional[str], str]:
        gem_hash = f"gem:{hashlib.sha256(gem_key.encode('utf-8')).hexdigest()[:12]}"
        cached = _OPENAI_FAIL_CACHE.get(gem_hash)
        if cached and (time.monotonic() - cached[1]) < 120.0:
            return None, cached[0]

        primary_model = (getattr(settings, "GEMINI_MODEL", "gemini-3.1-flash-lite") or "gemini-3.1-flash-lite").strip()
        model_chain = [primary_model]
        for fallback_m in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
            if fallback_m not in model_chain:
                model_chain.append(fallback_m)

        convo = "\n".join(f"{h.get('role','user')}: {h.get('content','')}" for h in (history or [])[-4:])
        full_text = f"{system_prompt}\n\nConversation:\n{convo}\nuser: {message}" if convo else f"{system_prompt}\n\nuser: {message}"

        last_status = "network_or_timeout_error"
        for model_name in model_chain:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            try:
                with httpx.Client(timeout=httpx.Timeout(14.0, connect=3.0)) as client:
                    res = client.post(
                        url,
                        headers={
                            "x-goog-api-key": gem_key,
                            "Content-Type": "application/json",
                        },
                        json={
                            "contents": [{"parts": [{"text": full_text}]}],
                            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 900},
                        },
                    )
                    if res.status_code == 200:
                        cands = res.json().get("candidates") or []
                        if cands:
                            parts = (cands[0].get("content") or {}).get("parts") or []
                            txt = "".join(p.get("text", "") for p in parts).strip()
                            if txt:
                                return txt, "ok"
                        last_status = "empty_response"
                        continue
                    if res.status_code in (429, 500, 503):
                        last_status = f"http_{res.status_code}"
                        logger.warning("Gemini model %s returned HTTP %s; trying fallback.", model_name, res.status_code)
                        continue
                    if res.status_code in (401, 403):
                        _OPENAI_FAIL_CACHE[gem_hash] = ("expired_or_invalid_key", time.monotonic())
                        return None, "expired_or_invalid_key"
                    last_status = f"http_{res.status_code}"
            except Exception as exc:
                last_status = "network_or_timeout_error"
                logger.warning("Gemini model %s unavailable: %s", model_name, exc)

        return None, last_status

    @classmethod
    def _call_live_llm_providers(
        cls,
        message: str,
        history: Optional[List[Dict[str, str]]],
        lang_meta: Dict[str, str],
        live_facts: Dict[str, Any],
        is_emergency: bool,
        safety_symptom: Optional[str],
    ) -> Tuple[Optional[str], str, str]:
        system_prompt = cls._build_system_prompt(lang_meta, live_facts, is_emergency, safety_symptom)
        openai_status = "not_configured"

        # 1. Google Gemini (free-tier active primary when GEMINI_API_KEY is configured)
        gem_key = (getattr(settings, "GEMINI_API_KEY", "") or "").strip()
        if gem_key:
            reply, gem_status = cls._call_google_gemini(
                gem_key=gem_key,
                system_prompt=system_prompt,
                message=message,
                history=history,
            )
            if reply:
                return reply, "gemini_flash", "ok"
            openai_status = gem_status

        # 2. OpenAI GPT
        o_key = (settings.OPENAI_API_KEY or "").strip()
        if o_key:
            reply, openai_status = cls._call_openai_chatgpt(
                api_key=o_key,
                message=message,
                history=history,
                lang_meta=lang_meta,
                live_facts=live_facts,
                is_emergency=is_emergency,
                safety_symptom=safety_symptom,
            )
            if reply:
                return reply, "openai_gpt", "ok"

        # 3. Groq (Llama 3.3 70B OpenAI-compatible)
        g_key = (getattr(settings, "GROQ_API_KEY", "") or "").strip()
        if g_key:
            g_hash = f"groq:{hashlib.sha256(g_key.encode('utf-8')).hexdigest()[:12]}"
            cached = _OPENAI_FAIL_CACHE.get(g_hash)
            if not cached or (time.monotonic() - cached[1]) >= 120.0:
                msgs = [{"role": "system", "content": system_prompt}]
                for item in (history or [])[-6:]:
                    msgs.append({"role": item.get("role", "user") if item.get("role") in ("user", "assistant") else "user", "content": str(item.get("content", ""))})
                msgs.append({"role": "user", "content": message})
                try:
                    with httpx.Client(timeout=httpx.Timeout(8.0, connect=2.5)) as client:
                        res = client.post(
                            "https://api.groq.com/openai/v1/chat/completions",
                            headers={"Authorization": f"Bearer {g_key}", "Content-Type": "application/json"},
                            json={"model": getattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile"), "messages": msgs, "temperature": 0.0, "max_tokens": 700},
                        )
                        if res.status_code == 200:
                            txt = (res.json()["choices"][0]["message"]["content"] or "").strip()
                            if txt:
                                return txt, "groq_llama", "ok"
                        _OPENAI_FAIL_CACHE[g_hash] = ("expired_or_invalid_key", time.monotonic())
                except Exception as exc:
                    _OPENAI_FAIL_CACHE[g_hash] = ("network_or_timeout_error", time.monotonic())
                    logger.warning("Groq provider unavailable: %s", exc)

        return None, "mednexora_grounded_engine", openai_status

    @classmethod
    def _call_openai_chatgpt(
        cls,
        api_key: str,
        message: str,
        history: Optional[List[Dict[str, str]]],
        lang_meta: Dict[str, str],
        live_facts: Dict[str, Any],
        is_emergency: bool,
        safety_symptom: Optional[str],
    ) -> Tuple[Optional[str], str]:
        key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
        cached_err = _OPENAI_FAIL_CACHE.get(key_hash)
        if cached_err and (time.monotonic() - cached_err[1]) < 120.0:
            return None, cached_err[0]

        system_prompt = cls._build_system_prompt(lang_meta, live_facts, is_emergency, safety_symptom)

        messages = [{"role": "system", "content": system_prompt}]
        for item in (history or [])[-6:]:
            role = item.get("role", "user")
            if role not in ("user", "assistant"):
                role = "user"
            messages.append({"role": role, "content": str(item.get("content", ""))})
        messages.append({"role": "user", "content": message})

        try:
            with httpx.Client(timeout=httpx.Timeout(7.0, connect=2.5)) as client:
                res = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.OPENAI_MODEL,
                        "messages": messages,
                        "temperature": 0.0,
                        "max_tokens": 700,
                    },
                )
                if res.status_code == 401:
                    logger.warning("OpenAI ChatGPT returned 401 (API key expired/invalid); caching briefly.")
                    _OPENAI_FAIL_CACHE[key_hash] = ("expired_or_invalid_key", time.monotonic())
                    return None, "expired_or_invalid_key"
                res.raise_for_status()
                content = res.json()["choices"][0]["message"]["content"]
                return (content.strip() if content else None), ("ok" if content else "empty_response")
        except Exception as exc:
            logger.warning("OpenAI ChatGPT request failed, falling back to grounded engine: %s", exc)
            _OPENAI_FAIL_CACHE[key_hash] = ("network_or_timeout_error", time.monotonic())
            return None, "network_or_timeout_error"

    @staticmethod
    def _lookup_medicine_guidance(message: str) -> Optional[Dict[str, Any]]:
        """Matches tablet/medicine queries against the clinical drug catalog & 433-issue reference."""
        from app.ai.prescription_engine import MEDICINE_KNOWLEDGE_CATALOG, DigitalPrescriptionEngine

        q_low = (message or "").lower()
        matches = []
        for entry in MEDICINE_KNOWLEDGE_CATALOG:
            if any(kw in q_low for kw in entry.get("keywords", [])):
                matches.append(entry)
        rx_sug = None
        if not matches:
            try:
                rx_sug = DigitalPrescriptionEngine.suggest_for_issue(query=message)
            except Exception:
                rx_sug = None
        return {"catalog_matches": matches, "rx_suggestion": rx_sug}

    @classmethod
    def _build_grounded_hospital_response(
        cls,
        message: str,
        live_facts: Dict[str, Any],
        is_emergency: bool,
        safety_symptom: Optional[str],
    ) -> Tuple[str, List[str]]:
        topics = live_facts["topics"]
        sections: List[str] = []
        key_points: List[str] = []
        q_lower = message.strip().lower()

        # 1. Emergency Guidance (Highest Priority)
        if is_emergency or live_facts.get("clinical_is_emergency"):
            emg_hospitals = live_facts.get("emergency_hospitals") or []
            emg_lines = "\n".join(
                f"- **{h['name']}** ({h['city']}): Emergency Desk `{h['emergency_phone']}`, General `{h['phone']}` — {h['address']}"
                for h in emg_hospitals[:3]
            )
            sections.append(
                "### Urgent Emergency Medical Guidance\n"
                f"Your message indicates a potentially serious or urgent condition"
                f"{f' ({safety_symptom})' if safety_symptom else ''}. **Please do not wait for an online appointment slot.**\n\n"
                "**Immediate Hospital Steps:**\n"
                "1. **Call 108 (or 112) immediately** for an ALS emergency ambulance.\n"
                "2. **Go straight to the nearest 24/7 Emergency & Trauma Red-Zone** — emergency cases bypass normal outpatient queues.\n"
                "3. Keep any current medications, allergies, and patient ID ready for triage staff.\n"
                + (f"\n**Nearest 24/7 Emergency-Capable Hospitals in MedNexora:**\n{emg_lines}" if emg_lines else "")
            )
            key_points.extend([
                "URGENT: Call 108 or 112 immediately — do not wait for an outpatient booking.",
                "Proceed directly to the nearest 24/7 Emergency & Trauma Unit.",
            ])

        # 1B. Tablet & Medication Clinical Information (Essential Details Only)
        if topics.get("medicine_tablet"):
            med_info = cls._lookup_medicine_guidance(message)
            matches = (med_info or {}).get("catalog_matches") or []
            if matches:
                med_blocks = []
                for m in matches[:3]:
                    meal_txt = {
                        "BEFORE_FOOD": "Before Food (empty stomach)",
                        "AFTER_FOOD": "After Food",
                    }.get(m.get("default_meal_relation", ""), "As directed by physician")
                    med_blocks.append(
                        f"#### {m['canonical_name']} ({m['generic_name']})\n"
                        f"- **Category / Form:** {m['category']} · {m['type']} ({m['route']})\n"
                        f"- **Medical Purpose:** {m['purpose']}\n"
                        f"- **Typical Adult Regimen:** {m['default_dosage']}, {m['default_frequency']} · **{meal_txt}** ({m['default_duration']})\n"
                        f"- **Key Instructions:** {m['instructions']}\n"
                        f"- **Safety Caution:** {m['caution']}"
                    )
                sections.append("### Medication & Tablet Information\n" + "\n\n".join(med_blocks))
                key_points.append(
                    f"{matches[0]['canonical_name']}: {matches[0]['purpose']}. {matches[0]['instructions']}"
                )
            else:
                rx_sug = (med_info or {}).get("rx_suggestion") or {}
                ex_meds = rx_sug.get("example_medicines") or []
                caut_note = rx_sug.get("safety_caution") or "Always confirm exact strength, allergy history, and prescription eligibility with a licensed doctor."
                sections.append(
                    "### Medication & Tablet Reference Guidance\n"
                    + (
                        f"- **Common Clinician-Evaluated Options:** {', '.join(ex_meds[:4])}\n"
                        if ex_meds
                        else "- Specify the exact tablet/brand name (e.g., *Paracetamol / Dolo 650*, *Pantoprazole / Pan 40*, *Ibuprofen*, *Amoxicillin*, *Cetirizine*) for exact dosing & food-timing details.\n"
                    )
                    + f"- **Clinical Safety Caution:** {caut_note}"
                )
                key_points.append("Provide an exact tablet or generic name for regimen/meal timing; confirm final prescription with a doctor.")

        # 2. Payment, Exact Fees & Receptionist Verification
        if topics.get("payment_fees"):
            matched = live_facts.get("matched_hospitals") or []
            hosp_fee_lines = "\n".join(
                f"- **{h['name']}** ({h.get('hospital_tier', h.get('hospital_type'))}): **₹{int(h.get('tier_fee_inr', 300))}** exact consultation fee (₹0 extra surcharge)"
                for h in matched[:4]
            )
            sections.append(
                "### Exact Consultation Fees & Payment Options\n"
                "MedNexora charges **zero extra booking/service surcharge** — you pay only the exact doctor consultation fee based on hospital tier:\n"
                "- **Multispeciality / Super-Specialty / Teaching Hospital Doctors:** **₹500**\n"
                "- **Health Centre & Moderate Hospital Doctors:** **₹300**\n"
                "- **Clinic & Normal Hospital Doctors:** **₹200**\n\n"
                + (f"**Fees for Hospitals Matching Your Query:**\n{hosp_fee_lines}\n\n" if hosp_fee_lines else "")
                + "**Two Payment Options Available at Checkout:**\n"
                "1. **Option 1 — Online Payment:** Pay via **UPI (GPay, PhonePe, Paytm, BHIM)**, **Net Banking**, **Debit/Credit Card**, or **Wallets**. Completing payment confirms your booking, generates your daily **Token Number**, and issues your **Digital Appointment Card**.\n"
                "2. **Option 2 — Offline (In Hospital) at Receptionist:** Confirms your booking & issues your daily **Token Number** immediately; pay the exact fee at the hospital reception counter.\n"
                "3. **Receptionist Portal Verification:** Both online and offline payments appear in the hospital's **Receptionist Payments Section** where front-desk staff verify/confirm receipt at arrival."
            )
            key_points.append("Exact fees only (no extra ₹20): ₹500 Multispeciality, ₹300 Health Centre/Moderate, ₹200 Clinic/Normal. Both Online (UPI/Card/NetBanking) & Offline sync with Receptionist verification.")

        # 3. Daily Sequential Token Number & Digital Appointment Card
        if topics.get("token_card") and not topics.get("wait_time"):
            active_apts = live_facts.get("patient_appointments") or []
            if active_apts:
                a0 = active_apts[0]
                sections.append(
                    "### Your Digital Appointment Card & Sequential Daily Token\n"
                    f"- **Daily Token Number:** **#{a0.get('token') or '1'}** (`{a0['appointment_code']}`)\n"
                    f"- **Hospital & Doctor:** {a0['hospital_name']} — **{a0['doctor_name']}** ({a0['department']})\n"
                    f"- **Scheduled Slot:** {a0['scheduled_at']} · Status: `{a0['status']}`\n\n"
                    "Open **My Appointments** anytime to view or print your Digital Appointment Card showing your Token Number, Login Name/Username, Hospital Details, Exact Slot Timing, and Payment Verification status."
                )
            else:
                sections.append(
                    "### How Daily Token Numbers & Digital Appointment Cards Work\n"
                    "- **Sequential Daily Tokens (`1, 2, 3...`):** Each hospital issues tokens in exact order per calendar day (e.g., today's bookings get `1` through `10`, and tomorrow resets cleanly back to `1`).\n"
                    "- **Digital Appointment Card:** Immediately after completing Online or Offline payment, MedNexora displays your Digital Card on the Appointments section with your Token Number, Registered Name & Username, Hospital Address/Phone, and Exact Slot Time (`10m / 5m / 15m`)."
                )
            key_points.append("Daily sequential tokens start at #1 each day per hospital; your Digital Appointment Card appears right after booking.")

        # 4. Live Waiting Time, Queue Token & Delay Explanation
        if topics["wait_time"]:
            active_apts = [
                a for a in live_facts.get("patient_appointments", [])
                if a["status"] in ("CONFIRMED", "WAITING", "IN_CONSULTATION")
            ]
            if active_apts:
                apt = active_apts[0]
                wait_mins = apt.get("estimated_wait_minutes")
                wait_str = f"~{wait_mins} minutes" if wait_mins is not None else "Live estimate updating at check-in"
                ahead = apt.get("patients_ahead")
                ahead_str = f"{ahead} patient(s) ahead of you" if ahead is not None else "Tracked via live hospital queue"
                token_str = apt.get("token") or "1"
                factors_list = apt.get("top_factors") or [
                    "Average doctor consultation duration",
                    "Current active outpatient queue load",
                    "Priority emergency/acute triage adjustments",
                ]
                factors_md = "\n".join(f"  - {f}" for f in factors_list)
                sections.append(
                    "### Your Live Appointment Waiting Time & Queue Status\n"
                    f"- **Appointment Code:** `{apt['appointment_code']}` ({apt['status']})\n"
                    f"- **Hospital & Doctor:** {apt['hospital_name']} — **{apt['doctor_name']}** ({apt['department']})\n"
                    f"- **Scheduled Slot:** {apt['scheduled_at']}\n"
                    f"- **Daily Token:** **#{token_str}** | **Queue Position:** {ahead_str}\n"
                    f"- **Estimated Waiting Time:** **{wait_str}**\n"
                    + (f"- **Predicted Consultation Start:** {apt['predicted_start']}\n" if apt.get("predicted_start") else "")
                    + f"\n**Why queue times can shift (Hospital Point of View):**\n{factors_md}\n\n"
                    "**Arrival Advice:** Arrive 10–15 minutes early so reception can verify your arrival/payment and keep your token active."
                )
                key_points.append(
                    f"Active Booking {apt['appointment_code']}: {apt['doctor_name']} at {apt['hospital_name']} — Token #{token_str}, Est. Wait {wait_str} ({ahead_str})."
                )
            else:
                sections.append(
                    "### Your Waiting Time & Live Queue Status\n"
                    "You do not have an active confirmed appointment in the queue right now.\n\n"
                    "**How MedNexora Predicts Waiting Time Once You Book:**\n"
                    "1. **Live Gradient Boosting Prediction:** Uses the doctor's actual consultation duration (`10 min` standard / `5 min` follow-up / `15 min` specialist review), patients ahead of you, check-in timestamps, and any emergency interruptions.\n"
                    "2. **Waiting TimeTrix Dashboard:** As soon as you confirm a slot, your **Daily Token Number (#1, #2...)** and live waiting countdown appear automatically in **My Appointments** and **Waiting TimeTrix**."
                )
                key_points.append("No active booking in queue right now; live wait prediction and Token # tracking start as soon as you confirm a slot.")

        # 5. Free Slots & Doctor-Published Availability
        if topics["free_slots"]:
            slots = live_facts.get("free_slots") or []
            if slots:
                slot_lines = "\n".join(
                    f"- **{s['date']} at {s['time']}** — **{s['doctor_name']}** ({s['specialization']}) at *{s['hospital_name']}* ({s['city']}) · {s['remaining_capacity']} slot(s) open"
                    for s in slots[:8]
                )
                sections.append(
                    "### Live Doctor-Published Free Appointment Slots\n"
                    "MedNexora never uses hardcoded predefined slots — every slot below comes directly from doctors publishing their free time & consultation duration (`10 min` Consultation, `5 min` Follow-up, `15 min` Detailed Specialist Review):\n\n"
                    f"{slot_lines}"
                )
                first_s = slots[0]
                key_points.append(f"Earliest open slot: {first_s['date']} at {first_s['time']} with {first_s['doctor_name']} at {first_s['hospital_name']}.")
            else:
                sections.append(
                    "### Doctor-Published Free Time Slots (How Slots Appear)\n"
                    "Doctors publish their exact free hours and consultation durations (`10 min` Consultation / `5 min` Follow-up / `15 min` Detailed Specialist Review) in the **Doctor Portal -> Availability & Schedule**.\n"
                    "- No doctor has published free slots matching this filter yet, or existing slots for today are filled.\n"
                    "- Click **BOOK** on any hospital card, select your doctor, and check upcoming calendar dates or click **Refresh Doctor Slots** to see live newly published times."
                )
                key_points.append("Slots are published live by doctors (`10m` Consultation, `5m` Follow-up, `15m` Detailed Review); check hospital booking calendar for open dates.")

        # 6. Step-by-Step Appointment Booking (Hospital POV)
        if topics["booking"]:
            matched_names = ", ".join(
                f"{h['name']} ({h['city']})" for h in (live_facts.get("matched_hospitals") or [])[:4]
            )
            sections.append(
                "### How to Book a Hospital Appointment Step by Step\n"
                "1. **Click `BOOK` on Any Hospital Card**"
                + (f" (for example: {matched_names})." if matched_names else ".")
                + "\n2. **Select Doctor & Consultation Type:** Pick a specialist (`₹500` Multispeciality / `₹300` Health Centre / `₹200` Clinic) and visit duration: **Consultation (10 min)**, **Follow-up Visit (5 min)**, or **Detailed Specialist Review (15 min)**.\n"
                "3. **Pick Date & Doctor-Published Free Time Slot:** Select an available time range from that doctor's published schedule.\n"
                "4. **Choose Payment Option:** Pay **Online** (`UPI`, `Net Banking`, `Card`, `Wallets`) or **Offline (In Hospital at Receptionist)** — zero extra service fee.\n"
                "5. **Receive Sequential Daily Token & Digital Appointment Card:** Automatically generates your daily Token `#` (`1, 2, ...`) and Digital Card synced with the Doctor & Receptionist Portals."
            )
            key_points.append("Booking flow: Click BOOK on any hospital -> Doctor & Duration (10m/5m/15m) -> Free Slot -> Online or Offline Payment -> Instant Daily Token & Digital Card.")

        # 7. Reschedule / Cancel / Refund
        if topics["reschedule_cancel"]:
            active_apts = [
                a for a in live_facts.get("patient_appointments", [])
                if a["status"] in ("CONFIRMED", "WAITING")
            ]
            apt_note = ""
            if active_apts:
                apt_list = "\n".join(
                    f"- `{a['appointment_code']}` (Token #{a.get('token') or '1'}) — {a['doctor_name']} at {a['hospital_name']} ({a['scheduled_at']})"
                    for a in active_apts[:3]
                )
                apt_note = f"\n**Your Active Bookings:**\n{apt_list}\n"
            sections.append(
                "### How to Reschedule, Cancel & Request Refund\n"
                "1. Open **My Appointments** (on the Patient page or Patient Dashboard).\n"
                "2. **Reschedule:** Select a new doctor-published open slot — your booking atomically moves and updates Doctor & Receptionist schedules.\n"
                "3. **Cancel:** Releases the reserved slot back to other patients immediately.\n"
                "4. **Refund Policy:** Full refund eligibility applies when online-paid appointments are cancelled at least 4 hours before the scheduled slot."
                + apt_note
            )
            key_points.append("Reschedule or cancel anytime in My Appointments; slots release immediately and online cancellations >=4h early qualify for refund.")

        # 8. General Hospital / Reception FAQs (Documents, Arrival, Family Booking)
        if topics.get("general_faq"):
            sections.append(
                "### Hospital Visit Preparation & Reception Desk FAQ\n"
                "- **What to Bring:** Carry your **Digital Appointment Card / Token #**, a photo ID, and any previous prescriptions or uploaded lab reports.\n"
                "- **When to Arrive:** Reach reception **10–15 minutes before** your slot start time so front-desk staff can complete **Digital/Physical Check-In** and **Payment Verification** (both online and offline).\n"
                "- **Booking for Family Members:** Describe symptoms clearly in the booking notes or register family details at Reception Desk."
            )
            key_points.append("Bring your Digital Appointment Card (Token #), photo ID, and past records 10–15 mins before your slot.")

        # 9. Complete Hospital & Doctor Details (Only when hospital info or doctor credentials asked)
        if topics["hospital_info"] or topics.get("doctors"):
            matched = live_facts.get("matched_hospitals") or []
            if matched:
                hosp_blocks = []
                for h in matched[:3]:
                    facilities_flags = []
                    if h.get("icu_available"):
                        facilities_flags.append("ICU/CCU")
                    if h.get("pharmacy_available"):
                        facilities_flags.append("Pharmacy")
                    if h.get("laboratory_available"):
                        facilities_flags.append("Diagnostic Lab")
                    if h.get("ambulance_available"):
                        facilities_flags.append("Ambulance")
                    if h.get("blood_bank_available"):
                        facilities_flags.append("Blood Bank")

                    dept_lines = []
                    for d in (h.get("departments") or [])[:5]:
                        tx_str = f" — {', '.join(d['treatments'])}" if d.get("treatments") else ""
                        dept_lines.append(f"  - **{d['name']}**{tx_str}")

                    doc_lines = []
                    for doc in (h.get("doctors") or [])[:5]:
                        qual = f" ({doc['qualification']})" if doc.get("qualification") else ""
                        exp = f" · {doc['experience_years']} yrs exp" if doc.get("experience_years") else ""
                        reg = f" · Reg: `{doc['registration_number']}`" if doc.get("registration_number") else ""
                        lang = f" · Languages: {doc['languages']}" if doc.get("languages") else ""
                        doc_lines.append(
                            f"  - **{doc['name']}**{qual} — *{doc['specialization']}* · Fee: **₹{int(doc.get('consultation_fee', h.get('tier_fee_inr', 300)))}**{exp}{reg}{lang}"
                        )

                    block = (
                        f"#### {h['name']} (`{h.get('hospital_code') or 'HOSP'}`)\n"
                        f"- **Type & Consultation Fee Tier:** {h.get('hospital_type', 'Hospital')} ({h.get('hospital_tier')}) · **Exact Fee: ₹{int(h.get('tier_fee_inr', 300))}**"
                        + (f" · Capacity: {h['total_beds']} Beds" if h.get("total_beds") else "")
                        + f"\n- **Full Address:** {h.get('address')}, {h.get('city')}, {h.get('state')}"
                        + (f" - {h['postal_code']}" if h.get("postal_code") and str(h["postal_code"]) not in str(h.get("address") or "") else "")
                        + f"\n- **Hours & Phone:** {h.get('working_hours') or 'Mon-Sun: 24 Hours Open'} · Phone: `{h.get('phone')}`"
                        + (f" · Emergency: `{h['emergency_phone']}`" if h.get("emergency_phone") else "")
                        + (f"\n- **Facilities:** {', '.join(facilities_flags)}" if facilities_flags else "")
                        + (f"\n- **Departments:**\n" + "\n".join(dept_lines) if dept_lines else "")
                        + (f"\n- **Doctors & Credentials:**\n" + "\n".join(doc_lines) if doc_lines else "")
                    )
                    hosp_blocks.append(block)

                sections.append(
                    f"### Recommended Hospitals & Doctors ({live_facts.get('location')})\n"
                    + "\n\n".join(hosp_blocks)
                )
                key_points.append(
                    "Recommended hospitals: " + ", ".join(f"{h['name']} (₹{int(h.get('tier_fee_inr', 300))})" for h in matched[:3]) + "."
                )

        # 10. Prescription Converter & Medication Schedule Guidance
        if topics["prescription"]:
            sections.append(
                "### Digital Prescriptions & NexoraLens Converter\n"
                "Inside **Patient Dashboard -> Prescriptions**, you can view doctor-issued digital prescriptions side-by-side or convert paper prescriptions via **NexoraLens** into clear **Morning / Afternoon / Evening / Night (Before & After Food)** schedules with one-page printable sheets."
            )
            key_points.append("Use Digital Prescriptions & NexoraLens in Patient Dashboard for exact dosing schedules and printable Rx sheets.")

        # 11. Specific Clinical Answer to Patient's Symptom Input (433 Health Issues + Rx Reference)
        clinical = live_facts.get("clinical_analysis")
        if clinical and (topics["symptom"] or not sections):
            matched_cond = clinical.get("matched_condition") or "General Clinical Symptoms"
            dept = clinical.get("detected_specialty") or "General Medicine"
            urgency = clinical.get("urgency") or "Routine to Prompt evaluation"
            causes = clinical.get("possible_causes") or "Possible viral/bacterial infection, inflammation, or metabolic cause requiring clinician exam."
            initial_care = clinical.get("initial_care") or clinical.get("general_management") or "Rest, oral hydration, temperature monitoring, and timely specialist evaluation."
            usual_tx = clinical.get("usual_treatment") or ", ".join(clinical.get("suggested_treatments") or ["Physical Examination", "Vital Signs & Lab Workup"])
            red_flags = clinical.get("when_to_seek_care") or "Seek immediate emergency care for persistent >103°F fever, difficulty breathing, chest pain, confusion, or severe weakness."
            follow_up_q = clinical.get("follow_up_question")
            is_crisis = bool(clinical.get("crisis_alert"))
            crisis_helpline = clinical.get("crisis_helpline") or "Tele-MANAS 14416 & Emergency 112"

            # Pull informative reference guidance (supportive options & diagnostic workup — never prescribing)
            rx_ref_line = ""
            try:
                from app.ai.prescription_engine import DigitalPrescriptionEngine
                rx_info = DigitalPrescriptionEngine.suggest_for_issue(query=message, extra_context=matched_cond)
                if rx_info and rx_info.get("example_medicines"):
                    rx_ref_line = f"- **Common Clinician-Evaluated Medicine Classes (Doctor Verification Required):** {', '.join(rx_info['example_medicines'][:4])}\n"
            except Exception:
                rx_ref_line = ""

            if is_crisis:
                sections.insert(
                    0,
                    "### IMMEDIATE MENTAL HEALTH & CRISIS SUPPORT\n"
                    f"- **24x7 Helplines:** **{crisis_helpline}**\n"
                    "- Please call **Tele-MANAS 14416** or **Emergency 112** immediately.\n"
                    f"- **Recommended Department:** **{dept}**",
                )
                key_points.insert(0, "CRISIS SUPPORT: Call Tele-MANAS 14416 or Emergency 112 immediately.")

            symptom_block = (
                f"### Direct Answer for Your Symptoms: *\"{message.strip()}\"*\n"
                f"Based on what you described, the closest clinical navigation match is **{matched_cond}**.\n\n"
                f"- **Which Doctor to Visit:** **{dept}**\n"
                f"- **Recommended Timing / Urgency:** {urgency}\n"
                + (f"- **Quick Follow-Up Question to Narrow Care:** {follow_up_q}\n" if follow_up_q else "")
                + f"- **What May Cause These Symptoms:** {causes}\n"
                f"- **What You Can Safely Do Right Now (Before Visiting the Doctor):** {initial_care}\n"
                f"- **What the Hospital Usually Evaluates / Treats:** {usual_tx}\n"
                + rx_ref_line
                + f"- **Red-Flag Warning Signs (Visit ER / Call 108 Immediately If You Notice):** {red_flags}\n\n"
                "*Guidance only — a licensed physician must examine you before confirming any diagnosis or prescription.*"
            )
            sections.insert(0 if not (is_emergency or is_crisis) else 1, symptom_block)
            key_points.append(f"For '{message.strip()[:55]}': Consult {dept} ({urgency}). Warning signs: {red_flags[:100]}.")

        # 11B. Append Live Open-Source Medical Reference (OpenFDA / MedlinePlus / Wikipedia)
        ext_sources = live_facts.get("open_source_medical") or []
        if ext_sources and (topics.get("medicine_tablet") or topics.get("symptom") or not sections):
            ext_lines = []
            for src in ext_sources[:2]:
                if src.get("source") == "OpenFDA":
                    parts = []
                    if src.get("purpose"):
                        parts.append(f"**Indications:** {src['purpose']}")
                    if src.get("dosage"):
                        parts.append(f"**Label Dosing Note:** {src['dosage']}")
                    if src.get("warnings"):
                        parts.append(f"**Warnings:** {src['warnings']}")
                    ext_lines.append(f"- **OpenFDA ({src.get('name')}):** " + " · ".join(parts))
                else:
                    ext_lines.append(f"- **{src.get('source')} ({src.get('title')}):** {src.get('summary')}")
            if ext_lines:
                sections.append("### Verified Open-Source Medical Reference\n" + "\n".join(ext_lines))

        # 12. Conversational Greeting / General Help Fallback
        if not sections:
            is_greeting = any(w in q_lower.split() for w in ("hi", "hello", "hey", "namaste", "vanakkam"))
            sections.append(
                f"### AI Patient Assistant ({live_facts.get('location')})\n"
                + ("Hello! How can I help you today?\n\n" if is_greeting else f"Here is how I can help with **\"{message.strip()}\"**:\n\n")
                + "- **Health & Symptoms:** Ask about any symptom, condition, or lab report value.\n"
                "- **Tablets & Medicines:** Ask about any tablet's use, timing (before/after food), and warnings.\n"
                "- **Hospitals, Slots & Booking:** Ask about nearby hospitals, doctor-published slots (`10m / 5m / 15m`), exact fees (`₹500 / ₹300 / ₹200`), payments, or waiting times."
            )
            key_points.append("Ask any specific symptom, hospital, doctor, fee (₹500/₹300/₹200), slot, payment, or token question for a direct answer.")

        key_points.append("Emergency helpline across India: Dial 108 (Ambulance) or 112 for urgent critical care.")
        return "\n\n".join(sections), key_points

    @classmethod
    def _format_multilingual_reply(
        cls,
        english_body: str,
        key_points_en: List[str],
        lang_meta: Dict[str, str],
    ) -> str:
        deduped_points: List[str] = []
        seen = set()
        for pt in key_points_en:
            cleaned = pt.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                deduped_points.append(cleaned)

        points_block = "\n".join(f"- {pt}" for pt in deduped_points)

        if lang_meta["code"] == "en":
            return f"{english_body}\n\n---\n\n### Key Points\n{points_block}"

        translated_body, was_translated = translate_markdown_text(english_body, lang_meta)
        lang_header = f"**{lang_meta['native_name']} ({lang_meta['name']}) — Medical & Hospital Guidance**"
        if not was_translated:
            lang_header += (
                f"\n*(Live translation service is currently offline; showing concise guidance with {lang_meta['name']} framing.)*"
            )

        return (
            f"{lang_header}\n\n"
            f"{translated_body}\n\n"
            f"---\n\n"
            f"### Key Points\n"
            f"{points_block}"
        )

    @staticmethod
    def _build_suggested_actions(live_facts: Dict[str, Any], is_emergency: bool) -> List[str]:
        if is_emergency or live_facts.get("clinical_is_emergency"):
            return ["Call 108 Emergency", "Find Emergency Hospitals"]

        intent = live_facts.get("primary_intent")
        if intent == "WAITING_TIME":
            return ["Check Free Slots", "How to Reschedule", "Book Another Slot"]
        if intent == "FREE_SLOTS":
            return ["How to Book Appointment", "Check Waiting Time", "Show Hospital Details"]
        if intent == "BOOK_APPOINTMENT":
            return ["Show Free Slots Today", "Check Waiting Time", "How to Reschedule"]
        if intent == "RESCHEDULE_CANCEL":
            return ["Show Free Slots", "Check Waiting Time", "How to Book Appointment"]
        if intent == "CLINICAL_TRIAGE":
            return ["Search Symptoms", "Show Free Slots", "Call 108 Emergency"]
        return ["How to Book Appointment", "Show Free Slots", "Check Waiting Time", "Show Hospital Details"]
