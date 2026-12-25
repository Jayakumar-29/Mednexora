"""Complete DB-grounded ChatGPT Hospital & Medical Assistance Engine.

Provides full conversational medical triage, hospital directory & facility details,
real-time appointment slot lookup, Hybrid ML/DL waiting-time explanations, and
booking/rescheduling guidance across 29 languages of India with English key points.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session, joinedload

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

logger = logging.getLogger(__name__)

_EMERGENCY_KEYWORDS = (
    "chest pain", "heart attack", "can't breathe", "cannot breathe",
    "shortness of breath", "difficulty breathing", "breathless",
    "unconscious", "fainted", "heavy bleeding", "severe bleeding",
    "stroke", "paralysis", "seizure", "convulsion", "trauma", "accident",
    "cardiac arrest", "choking", "poisoning", "critical emergency",
)

_SYMPTOM_VERBS_OR_TERMS = (
    "pain", "fever", "cough", "cold", "headache", "migraine", "rash", "itch",
    "allergy", "vomit", "nausea", "diarrhea", "stomach", "acidity", "burn",
    "fracture", "swelling", "dizziness", "vertigo", "blur", "blurred vision",
    "eye", "ear", "tooth", "throat", "breathing", "asthma", "diabetes",
    "blood pressure", "bp", "sugar", "thyroid", "infection", "chills",
    "fatigue", "weakness", "pregnancy", "joint", "knee", "backache", "symptom",
    "sick", "ill", "hurt", "injury", "wound", "bleeding",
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

        # 3. Try live OpenAI ChatGPT first if API key is configured
        api_key = (settings.OPENAI_API_KEY or "").strip()
        if api_key:
            ai_reply = cls._call_openai_chatgpt(
                api_key=api_key,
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
                    "provider": "openai_gpt",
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
        }

    @classmethod
    def _detect_topics(cls, message: str, history: Optional[List[Dict[str, str]]] = None) -> Dict[str, bool]:
        q = message.lower()
        recent_user = " ".join(
            h.get("content", "").lower() for h in (history or [])[-4:] if h.get("role") == "user"
        )
        combined = f"{q} {recent_user}"

        has_wait = any(k in q for k in (
            "wait", "waiting", "delay", "late", "queue", "token", "turn",
            "how long", "how much time", "minutes", "ahead", "eta",
        ))
        has_slots = any(k in q for k in (
            "slot", "free slot", "available slot", "free time", "availability",
            "when will", "when is", "openings", "today", "tomorrow", "timing", "schedule",
        ))
        has_booking = any(k in q for k in (
            "book", "booking", "appointment", "consult", "visit doctor", "how to book",
            "make an appointment", "schedule an appointment", "step",
        ))
        has_reschedule = any(k in q for k in (
            "reschedule", "cancel", "postpone", "change date", "change time", "refund",
        ))
        has_prescription = any(k in q for k in (
            "prescription", "medicine", "tablet", "dosage", "medication", "converter", "rx",
        ))
        has_hospital_info = any(k in q for k in (
            "hospital", "facility", "facilities", "icu", "bed", "pharmacy", "lab",
            "ambulance", "blood bank", "parking", "wheelchair", "department", "treatment",
            "cost", "fee", "price", "charge", "address", "phone", "contact", "website",
            "24/7", "open", "hours", "doctor", "specialist", "verified", "near me",
        ))
        has_symptom = any(term in q for term in _SYMPTOM_VERBS_OR_TERMS) or (
            not (has_wait or has_slots or has_booking or has_reschedule or has_prescription)
            and any(k in combined for k in ("symptom", "feel", "suffering", "diagnos", "treatment for"))
        )

        return {
            "wait_time": has_wait,
            "free_slots": has_slots,
            "booking": has_booking,
            "reschedule_cancel": has_reschedule,
            "prescription": has_prescription,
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

        # Clinical Engine analysis whenever symptoms/medical terms are present
        if topics["symptom"] or is_emergency:
            try:
                ClinicalIntelligenceEngine.initialize()
                clinical = ClinicalIntelligenceEngine.analyze(message)
                facts["clinical_analysis"] = clinical
                facts["clinical_is_emergency"] = bool(clinical.get("is_emergency"))
            except Exception as exc:
                logger.warning("Clinical engine analysis skipped: %s", exc)

        if db is None:
            return facts

        # 1. Patient's active appointments + Hybrid ML/DL wait prediction
        if patient is not None:
            apts = (
                db.query(Appointment)
                .options(
                    joinedload(Appointment.hospital),
                    joinedload(Appointment.doctor),
                    joinedload(Appointment.queue_entry),
                )
                .filter(Appointment.patient_id == patient.id)
                .order_by(Appointment.scheduled_at.desc())
                .limit(8)
                .all()
            )
            for apt in apts:
                pred = None
                if apt.status in (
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

        # 2. Hospital lookup (explicitly named hospitals, context hospital_id, verified partners, city hospitals)
        all_hospitals = (
            db.query(Hospital)
            .filter(Hospital.active.is_(True), Hospital.approved_for_listing.is_(True))
            .options(
                joinedload(Hospital.departments).joinedload(Department.treatments),
                joinedload(Hospital.doctors),
                joinedload(Hospital.facilities),
            )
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
                elif any(tok in (d.name or "").lower() for d in (h.departments or [])):
                    score += 10
            if city_hint and city_hint.lower() in h_city_l:
                score += 5
            if is_verified:
                score += 4

            if score >= 15:
                matched.append((score, h))

        matched.sort(key=lambda item: (-item[0], item[1].name or ""))
        selected_hospitals = [h for _, h in matched[:5]]
        if not selected_hospitals:
            # Prefer verified hospitals in city_hint, else top verified hospitals
            city_verified = [h for h in verified_list if city_hint and city_hint.lower() in (h.city or "").lower()]
            selected_hospitals = (city_verified or verified_list or all_hospitals)[:5]

        def _serialize_hospital_for_ai(h: Hospital) -> Dict[str, Any]:
            depts = []
            for d in (h.departments or [])[:8]:
                tx = [
                    f"{t.treatment_name} ({t.estimated_cost})" if t.estimated_cost else t.treatment_name
                    for t in (d.treatments or [])[:4]
                ]
                depts.append({"name": d.name, "treatments": tx})
            docs = []
            for doc in (h.doctors or [])[:8]:
                avail = db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == doc.id).first()
                docs.append({
                    "id": doc.id,
                    "name": doc.full_name,
                    "specialization": doc.specialization,
                    "status": avail.status if avail else DoctorStatus.AVAILABLE.value,
                })
            return {
                "id": h.id,
                "hospital_code": h.hospital_code,
                "name": h.name,
                "hospital_type": h.hospital_type,
                "ownership_category": h.ownership_category,
                "verified_by_mednexora": bool(h.verified_by_mednexora and h.verification_status == "VERIFIED"),
                "verification_status": h.verification_status,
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

        # 3. Live upcoming free appointment slots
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
        all_open_slots = slot_query.limit(60).all()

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
    def _call_openai_chatgpt(
        cls,
        api_key: str,
        message: str,
        history: Optional[List[Dict[str, str]]],
        lang_meta: Dict[str, str],
        live_facts: Dict[str, Any],
        is_emergency: bool,
        safety_symptom: Optional[str],
    ) -> Optional[str]:
        lang_name = lang_meta["name"]
        native_name = lang_meta["native_name"]
        if lang_meta["code"] == "en":
            language_instruction = (
                "Respond completely in clear, simple, patient-friendly English, and end with a concise "
                "'### Key Points in English' bullet section summarizing the essential steps, slots, timings, and safety points."
            )
        else:
            language_instruction = (
                f"CRITICAL LANGUAGE REQUIREMENT: The patient may ONLY understand {lang_name} ({native_name}) and may NOT know English. "
                f"Write the ENTIRE complete, thorough explanation in simple, natural, everyday spoken/written {lang_name} ({native_name}) "
                f"using native {lang_name} script so any native speaker understands every step effortlessly (avoid overly formal or archaic words). "
                f"Even if earlier chat turns were in English, write this entire explanation in {lang_name}. "
                f"Only keep hospital proper names, codes, times, and numbers intact where needed. "
                f"Then include a clearly separated section at the end titled '### Key Points in English' containing "
                f"the most important takeaways, hospital/doctor names, exact slot timings, wait-time figures, and action steps in English."
            )

        system_prompt = (
            "You are MedNexora AI — a complete ChatGPT-grade Hospital & Clinical Care Concierge.\n"
            "Do NOT give short 1-2 line generic replies. Answer every patient question thoroughly from the hospital's point of view "
            "using ONLY the live database facts below (do not invent fake bookings, fake tokens, or fake fees).\n\n"
            "How MedNexora works (use when explaining workflows):\n"
            "1. Booking: Select a MedNexora VERIFIED hospital -> pick Department & Doctor -> pick an Available Date & Free Time Slot -> "
            "click Confirm Booking to receive an Appointment Code (e.g. APT-...) and live Queue Token.\n"
            "2. Free Slots: Slots are real-time capacity-tracked (`AVAILABLE` slots). Preliminary directory listings must be verified by Admin before online booking.\n"
            "3. Waiting Time & Delays: Predicted dynamically by the Hybrid ML/DL Waiting-Time Engine (doctor consultation duration, patients ahead, emergency duty interruptions, active queue status).\n"
            "4. Reschedule / Cancel: Managed under 'My Appointments' in the Patient Dashboard; cancelling immediately releases the slot back to other patients.\n"
            "5. Prescription Converter & Emergency: Patients can digitize paper prescriptions into 24-hour medication schedules, or call 108 / use Emergency Assist for acute emergencies.\n\n"
            f"LANGUAGE REQUIREMENT:\n{language_instruction}\n\n"
            f"EMERGENCY STATUS: {'URGENT EMERGENCY DETECTED (' + (safety_symptom or 'critical symptoms') + ') — instruct calling 108 immediately!' if is_emergency else 'Non-emergency / standard guidance'}\n\n"
            f"LIVE HOSPITAL & SCHEDULING CONTEXT (JSON):\n{json.dumps(live_facts, default=str, ensure_ascii=False)}"
        )

        messages = [{"role": "system", "content": system_prompt}]
        for item in (history or [])[-8:]:
            role = item.get("role", "user")
            if role not in ("user", "assistant"):
                role = "user"
            messages.append({"role": role, "content": str(item.get("content", ""))})
        messages.append({"role": "user", "content": message})

        try:
            with httpx.Client(timeout=20.0) as client:
                res = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.OPENAI_MODEL,
                        "messages": messages,
                        "temperature": 0.35,
                        "max_tokens": 1300,
                    },
                )
                res.raise_for_status()
                content = res.json()["choices"][0]["message"]["content"]
                return content.strip() if content else None
        except Exception as exc:
            logger.warning("OpenAI ChatGPT request failed, falling back to grounded engine: %s", exc)
            return None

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

        # 2. Live Waiting Time, Queue Token & Delay Explanation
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
                token_str = apt.get("token") or "Issued upon hospital check-in"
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
                    f"- **Queue Token:** `{token_str}` | **Queue Position:** {ahead_str}\n"
                    f"- **Estimated Waiting Time:** **{wait_str}**\n"
                    + (f"- **Predicted Consultation Start:** {apt['predicted_start']}\n" if apt.get("predicted_start") else "")
                    + f"\n**Why queue times can shift (Hospital Point of View):**\n{factors_md}\n\n"
                    "**Arrival Advice:** Arrive 15 minutes before your predicted consultation time with your appointment code so reception can keep your token active."
                )
                key_points.append(
                    f"Active Booking {apt['appointment_code']}: {apt['doctor_name']} at {apt['hospital_name']} — Token {token_str}, Est. Wait {wait_str} ({ahead_str})."
                )
            else:
                sections.append(
                    "### How Appointment Waiting Times Work at the Hospital\n"
                    "You do not have an active confirmed appointment in your queue right now, so here is how waiting times work across MedNexora hospitals:\n\n"
                    "1. **Live ML/DL Queue Prediction:** Once you book a slot, MedNexora calculates your estimated waiting time in real time using the doctor's average consultation duration, number of patients currently ahead of you, check-in turnarounds, and any urgent emergency duty interruptions.\n"
                    "2. **Typical Outpatient Wait Windows:** Standard scheduled consultations typically have a **10–25 minute** buffer window, whereas unscheduled peak hours or complex trauma/emergency handoffs can temporarily extend wait times.\n"
                    "3. **Real-Time Token Tracking:** As soon as your booking is confirmed, you receive an **Appointment Code** and **Queue Token** visible in **My Appointments** and **Patient Dashboard -> Waiting Time**.\n"
                    "4. **Hospital Check-In Tip:** Reaching the outpatient reception **15 minutes early** prevents missed-token delays."
                )
                key_points.append(
                    "No active queue booking found; live ML/DL wait time & token tracking activate automatically once you book a slot."
                )

        # 3. Free Slots & Doctor Availability
        if topics["free_slots"] or (topics["booking"] and live_facts.get("free_slots")):
            slots = live_facts.get("free_slots") or []
            if slots:
                slot_lines = "\n".join(
                    f"- **{s['date']} at {s['time']}** — **{s['doctor_name']}** ({s['specialization']}) at *{s['hospital_name']}* ({s['city']}) · {s['remaining_capacity']} slot(s) open"
                    for s in slots[:8]
                )
                sections.append(
                    "### Currently Open Free Appointment Slots\n"
                    "Here are the earliest verified available consultation slots right now:\n\n"
                    f"{slot_lines}\n\n"
                    "**Hospital Scheduling Note:** Slots update in real time — as soon as a patient books or cancels, capacity adjusts immediately. You can also click **AI Recommended Slot** inside the booking panel to auto-select the lowest-wait slot."
                )
                first_s = slots[0]
                key_points.append(
                    f"Earliest free slot: {first_s['date']} at {first_s['time']} with {first_s['doctor_name']} ({first_s['specialization']}) at {first_s['hospital_name']}."
                )
            else:
                sections.append(
                    "### Free Appointment Slots & Doctor Schedules\n"
                    "Doctors publish daily outpatient consultation blocks in the booking calendar. To check the next open window:\n"
                    "1. Open any **MedNexora VERIFIED** hospital card and click **BOOK**.\n"
                    "2. Pick your **Department / Doctor** and switch dates in the calendar.\n"
                    "3. Use **AI Recommended Slot** to jump straight to the earliest free slot with the lowest predicted wait."
                )
                key_points.append("Select any VERIFIED hospital -> choose Doctor & Date -> view live green AVAILABLE slots or use AI Recommended Slot.")

        # 4. Step-by-Step Appointment Booking (Hospital POV)
        if topics["booking"]:
            verified_names = ", ".join(
                f"{h['name']} ({h['city']})" for h in (live_facts.get("verified_hospitals") or [])[:5]
            )
            sections.append(
                "### How to Book a Hospital Appointment (Step-by-Step)\n"
                "From the hospital front-desk perspective, MedNexora confirms bookings only when a real doctor slot has remaining capacity:\n\n"
                "1. **Choose a Verified Partner Hospital:** Look for the green **VERIFIED** badge and **BOOK** button"
                + (f" (for example: {verified_names})." if verified_names else ".")
                + " *Preliminary directory listings show hospital info and directions while verification is pending.*\n"
                "2. **Select Department & Doctor:** Pick the specialist matching your symptoms or choose **Consultation Type** (General Consultation ~20 min, Follow-up ~10 min, Detailed Specialist Review ~30 min).\n"
                "3. **Pick Date & Free Time Slot:** Select any green available slot or click **AI Recommended Slot** for minimal queue waiting.\n"
                "4. **Describe Symptoms & Confirm:** Enter a brief symptom note so the doctor can prepare in advance, then click **Confirm Appointment**.\n"
                "5. **Receive Token & Directions:** You immediately get an **Appointment Code**, **Queue Token**, **Estimated Wait Time**, and **Google Maps Route** to the hospital."
            )
            key_points.append("Booking steps: Select VERIFIED hospital -> Doctor & Consultation Type -> Free Slot -> Confirm for instant Appointment Code & Queue Token.")

        # 5. Reschedule / Cancel Policy & Steps
        if topics["reschedule_cancel"]:
            active_apts = [
                a for a in live_facts.get("patient_appointments", [])
                if a["status"] in ("CONFIRMED", "WAITING")
            ]
            apt_note = ""
            if active_apts:
                apt_list = "\n".join(
                    f"- `{a['appointment_code']}` — {a['doctor_name']} at {a['hospital_name']} ({a['scheduled_at']})"
                    for a in active_apts[:3]
                )
                apt_note = f"\n**Your Bookings Eligible to Reschedule or Cancel:**\n{apt_list}\n"
            sections.append(
                "### How to Reschedule or Cancel an Appointment\n"
                "1. Open **My Appointments** (on this page or inside your **Patient Dashboard**).\n"
                "2. **To Reschedule:** Click **Reschedule** on your appointment card, pick a new available date and free slot for your doctor, and confirm — your queue token updates automatically.\n"
                "3. **To Cancel:** Click **Cancel** on the booking. From the hospital's perspective, cancelling immediately frees that slot so another patient in need can book it.\n"
                "4. **Hospital Policy Tip:** Reschedule or cancel at least **1–2 hours** before your scheduled time whenever possible so the outpatient queue stays smooth."
                + apt_note
            )
            key_points.append("Manage changes in My Appointments: Reschedule to a new free slot or Cancel to release your slot immediately.")

        # 6. Complete Hospital Details (Departments, Doctors, Costs, Facilities, Contact)
        if topics["hospital_info"] or (
            not topics["wait_time"]
            and not topics["booking"]
            and not topics["free_slots"]
            and not topics["reschedule_cancel"]
            and not topics["symptom"]
            and not topics["prescription"]
        ):
            matched = live_facts.get("matched_hospitals") or []
            if matched:
                hosp_blocks = []
                for h in matched[:3]:
                    badges = []
                    if h["verified_by_mednexora"]:
                        badges.append("MedNexora VERIFIED · Online Booking Enabled")
                    else:
                        badges.append(f"{h.get('verification_status', 'DIRECTORY')} · Info & Directions Listing")
                    if h.get("is_24x7"):
                        badges.append("24/7 Open")
                    if h.get("emergency_available"):
                        badges.append("24/7 Emergency")

                    facilities_flags = []
                    if h.get("icu_available"):
                        facilities_flags.append("ICU/CCU")
                    if h.get("pharmacy_available"):
                        facilities_flags.append("24h Pharmacy")
                    if h.get("laboratory_available"):
                        facilities_flags.append("Diagnostic Lab")
                    if h.get("ambulance_available"):
                        facilities_flags.append("Ambulance")
                    if h.get("blood_bank_available"):
                        facilities_flags.append("Blood Bank")
                    if h.get("parking_available"):
                        facilities_flags.append("Parking")
                    if h.get("accessibility_facilities"):
                        facilities_flags.append("Wheelchair Access")

                    dept_lines = []
                    for d in (h.get("departments") or [])[:5]:
                        tx_str = f" — {', '.join(d['treatments'])}" if d.get("treatments") else ""
                        dept_lines.append(f"  - **{d['name']}**{tx_str}")

                    doc_lines = [
                        f"  - {doc['name']} (*{doc['specialization']}* · Status: {doc['status']})"
                        for doc in (h.get("doctors") or [])[:5]
                    ]

                    block = (
                        f"#### {h['name']} (`{h.get('hospital_code') or 'HOSP'}`)\n"
                        f"- **Status:** {' | '.join(badges)}\n"
                        f"- **Type & Beds:** {h.get('hospital_type', 'Multispecialty')} ({h.get('ownership_category') or 'Healthcare'}) · **{h.get('total_beds') or '100+'} Beds**\n"
                        f"- **Location:** {h.get('address')}, {h.get('city')}, {h.get('state')}"
                        + (f" - {h['postal_code']}" if h.get("postal_code") else "")
                        + f"\n- **Hours & Contact:** {h.get('working_hours') or 'Confirm directly'} · Phone: `{h.get('phone') or 'To be verified'}`"
                        + (f" · Emergency: `{h['emergency_phone']}`" if h.get("emergency_phone") else "")
                        + (f"\n- **Facilities:** {', '.join(facilities_flags)}" if facilities_flags else "")
                        + (f"\n- **Departments & Sample Fees:**\n" + "\n".join(dept_lines) if dept_lines else "")
                        + (f"\n- **Doctors:**\n" + "\n".join(doc_lines) if doc_lines else "")
                    )
                    hosp_blocks.append(block)

                sections.append(
                    f"### Hospital Information & Capabilities ({live_facts.get('location')})\n"
                    + "\n\n".join(hosp_blocks)
                )
                key_points.append(
                    "Matched hospitals: " + ", ".join(f"{h['name']} ({h['city']})" for h in matched[:3]) + "."
                )

        # 7. Prescription Converter & Medication Schedule Guidance
        if topics["prescription"]:
            sections.append(
                "### Digital Prescription Converter & Medication Schedule\n"
                "Inside **Patient Dashboard -> Prescription Converter**, you can upload a photo or text of a doctor's paper prescription:\n"
                "1. MedNexora extracts doctor details, diagnosis, medicines, dosage, and duration.\n"
                "2. It automatically builds a **24-Hour Chronological Schedule** (Morning, Afternoon, Evening, Night) split into **Before Food** and **After Food**.\n"
                "3. It generates an **Audio Guidance Script** so patients and caregivers can listen to instructions clearly."
            )
            key_points.append("Use Patient Dashboard -> Prescription Converter for Morning/Afternoon/Evening/Night before/after food schedules.")

        # 8. Clinical Symptom Navigation (433 Health Issues Engine)
        clinical = live_facts.get("clinical_analysis")
        if clinical and (topics["symptom"] or not sections):
            matched_cond = clinical.get("matched_condition") or "General Health Concern"
            dept = clinical.get("detected_specialty") or "General Medicine"
            urgency = clinical.get("urgency") or "Routine to Prompt evaluation"
            causes = clinical.get("possible_causes") or "Multiple physiological, infectious, or lifestyle factors."
            initial_care = clinical.get("initial_care") or clinical.get("general_management") or "Rest, stay hydrated, and arrange a doctor evaluation."
            usual_tx = clinical.get("usual_treatment") or ", ".join(clinical.get("suggested_treatments") or ["Clinical Consultation", "Vital Signs & Lab Workup"])
            red_flags = clinical.get("when_to_seek_care") or "Seek urgent emergency care for chest pain, breathing trouble, high persistent fever, confusion, or severe bleeding."
            follow_up_q = clinical.get("follow_up_question")
            is_crisis = bool(clinical.get("crisis_alert"))
            crisis_helpline = clinical.get("crisis_helpline") or "Tele-MANAS 14416 & Emergency 112"

            if is_crisis:
                sections.append(
                    "### IMMEDIATE MENTAL HEALTH & CRISIS SUPPORT\n"
                    f"- **24x7 Helplines:** **{crisis_helpline}**\n"
                    "- Please call **Tele-MANAS 14416** (toll-free mental health support across India) or **Emergency 112** immediately, or reach the nearest hospital emergency desk.\n"
                    f"- **Recommended Department:** **{dept}**"
                )
                key_points.insert(0, "CRISIS SUPPORT: Call Tele-MANAS 14416 or Emergency 112 immediately.")

            sections.append(
                f"### Clinical Care & Hospital Navigation Guidance\n"
                f"- **Matched Health Focus:** {matched_cond}\n"
                f"- **Recommended Hospital Department:** **{dept}**\n"
                f"- **Triage Urgency:** {urgency}\n"
                + (f"- **Clarifying Follow-Up Needed:** {follow_up_q}\n" if follow_up_q else "")
                + f"- **Possible Causes:** {causes}\n"
                f"- **Safe Initial Care While Waiting for Your Visit:** {initial_care}\n"
                f"- **What the Hospital Typically Evaluates / Treats:** {usual_tx}\n"
                f"- **Emergency Warning Signs (Seek Immediate Care If Present):** {red_flags}\n\n"
                "*Note: This is AI clinical navigation guidance, not a formal diagnosis. A licensed hospital clinician must examine you.*"
            )
            key_points.append(
                f"Clinical match: {matched_cond} -> Consult {dept} ({urgency}). Red flags: {red_flags[:110]}."
            )

        # 9. Always ensure a helpful, complete answer even for open-ended questions
        if not sections:
            sections.append(
                "### MedNexora Complete Hospital & Care Assistance\n"
                f"I can give you complete, real-time hospital and medical guidance for **{live_facts.get('location')}**:\n\n"
                "- **Booking & Free Slots:** Ask *'How do I book an appointment?'* or *'When are the next free slots?'* to see live open doctor times.\n"
                "- **Waiting Time & Queue Delays:** Ask *'How much time do I have to wait?'* to check your token, patients ahead, and ML/DL delay factors.\n"
                "- **Hospital Details & Fees:** Ask about any hospital by name (e.g., KMCH, PSG, Ganga, Apollo, Manipal, KIMS) for departments, doctors, beds, ICU, 24/7 emergency, phone numbers, and treatment cost estimates.\n"
                "- **Symptoms & Specialist Triage:** Describe how you feel to find the right department, safe initial care, warning signs, and matching hospitals."
            )
            key_points.append("Ask about booking steps, live free slots, waiting time/tokens, any hospital's details, or your symptoms.")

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
            return f"{english_body}\n\n---\n\n### Key Points in English\n{points_block}"

        translated_body, was_translated = translate_markdown_text(english_body, lang_meta)
        lang_header = f"**{lang_meta['native_name']} ({lang_meta['name']}) — Complete Hospital & Medical Guidance**"
        if not was_translated:
            lang_header += (
                f"\n*(Live translation service is currently offline; showing complete hospital guidance with {lang_meta['name']} framing and English key points.)*"
            )

        return (
            f"{lang_header}\n\n"
            f"{translated_body}\n\n"
            f"---\n\n"
            f"### Key Points in English\n"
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
