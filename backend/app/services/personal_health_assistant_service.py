"""
AI Personal Health Assistant Service (`MedNexora`).

Combines:
- Multi-conversation DB persistence (`AIConversation`, `AIMessage`) strictly scoped
  to the signed-in patient.
- Explicit consent-gated patient context (profile, allergies, past appointments,
  prescriptions, and analyzed lab report observations — never another patient's data).
- Multilingual clinical guidance (English, Telugu, Tamil, Hindi + 29 languages)
  backed by `HospitalAIAssistant` + `ClinicalIntelligenceEngine`.
- Live nearby hospital + doctor + slot recommendations tailored to location.
- "Prepare for My Consultation" downloadable summary & doctor sharing.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.ai.clinical_engine import ClinicalIntelligenceEngine
from app.models.appointment import Appointment, AppointmentSlot, Notification, SlotStatus
from app.models.doctor_portal import PatientClinicalRecord
from app.models.hospital import Hospital
from app.models.patient_portal import AIConversation, AIMessage, MedicalReport, ReportAnalysis
from app.models.user import Doctor, Patient
from app.services.hospital_ai_assistant import HospitalAIAssistant
from app.services.hospital_service import haversine_distance
from app.services.indian_languages import resolve_language

logger = logging.getLogger(__name__)


SUGGESTED_QUESTIONS = [
    "Why do I feel tired and dizzy frequently, and which specialist should I visit?",
    "Can you explain my recent abnormal lab test values in simple terms?",
    "What does my prescribed medicine timing (before food / after food) mean?",
    "Prepare questions for my upcoming doctor visit.",
    "Which hospitals near me have available doctors today?",
]


class PersonalHealthAssistantService:
    """Conversational Personal Health Assistant with consent-gated EHR context."""

    @staticmethod
    def _build_patient_context_snapshot(db: Session, patient: Patient) -> Dict[str, Any]:
        apts = (
            db.query(Appointment)
            .filter(Appointment.patient_id == patient.id)
            .order_by(Appointment.scheduled_at.desc())
            .limit(5)
            .all()
        )
        reports = (
            db.query(MedicalReport)
            .filter(MedicalReport.patient_id == patient.id, MedicalReport.is_deleted.is_(False))
            .order_by(MedicalReport.id.desc())
            .limit(4)
            .all()
        )
        analyses = {
            a.report_id: a
            for a in db.query(ReportAnalysis).filter(ReportAnalysis.patient_id == patient.id).all()
        }

        prescribed_meds: List[str] = []
        recent_consults: List[str] = []
        for a in apts:
            recent_consults.append(f"{a.department} ({a.status}) - {a.diagnosis or a.symptoms or a.appointment_code}")
            if a.prescription:
                try:
                    rx = json.loads(a.prescription)
                    for m in rx.get("medications", [])[:4]:
                        prescribed_meds.append(f"{m.get('name')} ({m.get('dosage')}, {m.get('frequency')})")
                except Exception:
                    pass

        report_obs: List[str] = []
        for r in reports:
            an = analyses.get(r.id)
            if an:
                report_obs.append(f"{r.title}: {an.summary_text}")

        return {
            "patient_name": patient.full_name,
            "age": patient.age,
            "gender": patient.gender,
            "blood_group": patient.blood_group,
            "allergies": getattr(patient, "allergies", None),
            "chronic_conditions": getattr(patient, "chronic_conditions", None),
            "past_surgeries": getattr(patient, "past_surgeries", None),
            "location": patient.location,
            "recent_consultations": recent_consults,
            "prescribed_medicines": prescribed_meds[:8],
            "recent_report_summaries": report_obs,
        }

    @staticmethod
    def _find_matching_hospitals_and_doctors(
        db: Session, *, patient: Patient, department: Optional[str]
    ) -> List[Dict[str, Any]]:
        docs_q = db.query(Doctor).filter(Doctor.active.is_(True), Doctor.approved_for_booking.is_(True))
        if department and department not in ("General Medicine", "Emergency & Trauma"):
            docs_q = docs_q.filter(Doctor.specialization.ilike(f"%{department.split('&')[0].strip()}%"))
        docs = docs_q.limit(25).all()
        if not docs:
            docs = db.query(Doctor).filter(Doctor.active.is_(True), Doctor.approved_for_booking.is_(True)).limit(15).all()

        lat = patient.latitude or 11.0280
        lon = patient.longitude or 77.0040
        out = []
        for d in docs:
            h = d.hospital
            if not h or not h.active:
                continue
            dist = haversine_distance(lat, lon, h.latitude, h.longitude) if (h.latitude and h.longitude) else None
            open_slot = (
                db.query(AppointmentSlot)
                .filter(
                    AppointmentSlot.doctor_id == d.id,
                    AppointmentSlot.status == SlotStatus.AVAILABLE.value,
                    AppointmentSlot.booked_count < AppointmentSlot.capacity,
                )
                .order_by(AppointmentSlot.starts_at.asc())
                .first()
            )
            out.append({
                "doctor_id": d.id,
                "doctor_name": d.full_name,
                "specialization": d.specialization,
                "hospital_id": h.id,
                "hospital_name": h.name,
                "distance_km": dist,
                "consultation_fee": float(d.consultation_fee) if d.consultation_fee else 500.0,
                "next_available_slot": (
                    {"slot_id": open_slot.id, "slot_date": str(open_slot.slot_date), "start_time": open_slot.start_time}
                    if open_slot
                    else None
                ),
            })
        out.sort(key=lambda x: (0 if x["next_available_slot"] else 1, x["distance_km"] if x["distance_km"] is not None else 9999.0))
        return out[:5]

    @staticmethod
    def send_message(
        db: Session,
        *,
        patient: Patient,
        conversation_id: Optional[int],
        message: str,
        language: Optional[str] = None,
        use_patient_context: Optional[bool] = None,
    ) -> Dict[str, Any]:
        lang_meta = resolve_language(language or getattr(patient, "preferred_language", "en"), message)
        lang_code = lang_meta["code"]

        if conversation_id:
            conv = db.query(AIConversation).filter(
                AIConversation.id == conversation_id,
                AIConversation.patient_id == patient.id,
            ).first()
            if not conv:
                raise ValueError("Conversation not found for your account.")
        else:
            conv = AIConversation(
                patient_id=patient.id,
                title=message.strip()[:72] or "Personal Health Chat",
                language=lang_code,
                use_patient_context=bool(use_patient_context and patient.consent_ai_history),
            )
            db.add(conv)
            db.flush()

        if use_patient_context is not None:
            conv.use_patient_context = bool(use_patient_context and getattr(patient, "consent_ai_history", False))
        conv.language = lang_code

        history_msgs = [
            {"role": m.role, "content": m.content}
            for m in db.query(AIMessage)
            .filter(AIMessage.conversation_id == conv.id)
            .order_by(AIMessage.id.asc())
            .all()[-8:]
        ]

        user_msg = AIMessage(conversation_id=conv.id, role="user", content=message.strip(), language=lang_code)
        db.add(user_msg)

        # Build context dictionary (strictly gated by consent + isolated to current patient)
        ctx: Dict[str, Any] = {"language": lang_code, "location": patient.location}
        if conv.use_patient_context and getattr(patient, "consent_ai_history", False):
            ctx["patient_health_profile"] = PersonalHealthAssistantService._build_patient_context_snapshot(db, patient)

        # Clinical keyword & triage check + existing HospitalAIAssistant engine
        triage = ClinicalIntelligenceEngine.analyze(message)
        chat_res = HospitalAIAssistant.chat(
            message=message,
            db=db,
            patient=patient,
            history=history_msgs,
            context=ctx,
        )

        is_emergency = bool(triage.get("is_emergency") or chat_res.get("is_emergency"))
        dept = triage.get("department")
        recs = PersonalHealthAssistantService._find_matching_hospitals_and_doctors(db, patient=patient, department=dept)

        safety_note = (
            "\n\n---\n**AI Health Assistant Notice:** I am an AI assistant providing educational health guidance only — "
            "I do not diagnose conditions or prescribe medication. For urgent red-flag symptoms, call **112** or **Tele-MANAS 14416** immediately."
        )
        reply_text = chat_res.get("reply", "") + safety_note

        asst_msg = AIMessage(
            conversation_id=conv.id,
            role="assistant",
            content=reply_text,
            language=chat_res.get("language", lang_code),
            suggested_department=dept,
            suggested_actions_json=json.dumps(chat_res.get("suggested_actions", [])),
            recommended_hospitals_json=json.dumps(recs),
            citations_json=json.dumps([
                "MedNexora 433-Health-Issue Clinical Reference Dataset",
                "Patient Profile & Records Context (consent-enabled)" if conv.use_patient_context else "General Knowledge Mode",
            ]),
            is_emergency=is_emergency,
        )
        db.add(asst_msg)
        conv.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(conv)
        db.refresh(asst_msg)

        return {
            "conversation_id": conv.id,
            "conversation_title": conv.title,
            "use_patient_context": conv.use_patient_context,
            "message": PersonalHealthAssistantService.serialize_message(asst_msg),
            "provider": chat_res.get("provider"),
        }

    @staticmethod
    def prepare_consultation_summary(
        db: Session,
        *,
        patient: Patient,
        reported_concerns: Optional[str] = None,
        conversation_id: Optional[int] = None,
        share_with_doctor_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        snap = PersonalHealthAssistantService._build_patient_context_snapshot(db, patient)
        chat_concerns: List[str] = []
        if conversation_id:
            msgs = (
                db.query(AIMessage)
                .join(AIConversation, AIMessage.conversation_id == AIConversation.id)
                .filter(AIConversation.id == conversation_id, AIConversation.patient_id == patient.id, AIMessage.role == "user")
                .order_by(AIMessage.id.asc())
                .all()
            )
            chat_concerns = [m.content for m in msgs[-5:]]

        concerns_summary = (reported_concerns or "").strip() or ("; ".join(chat_concerns) if chat_concerns else "General health check-up & symptom discussion")
        triage = ClinicalIntelligenceEngine.analyze(concerns_summary)

        suggested_questions = [
            f"Could my symptoms ({concerns_summary[:80]}) require evaluation under {triage.get('department', 'General Medicine')}?",
            "Which diagnostic tests or confirmatory checkups do you recommend first?",
            "Are there warning signs I should monitor closely before a follow-up visit?",
        ]
        if snap.get("prescribed_medicines"):
            suggested_questions.append("Should I continue, adjust, or separate timing of my current prescribed medicines?")

        summary_obj = {
            "title": "Prepare for My Consultation — Patient Summary",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "patient": {"name": snap["patient_name"], "age": snap["age"], "gender": snap["gender"], "blood_group": snap["blood_group"]},
            "reported_concerns": concerns_summary,
            "recommended_department_for_inquiry": triage.get("department"),
            "medical_history": {
                "allergies": snap.get("allergies") or "None recorded",
                "chronic_conditions": snap.get("chronic_conditions") or "None recorded",
                "past_surgeries": snap.get("past_surgeries") or "None recorded",
            },
            "current_prescribed_medicines": snap.get("prescribed_medicines") or ["None recorded"],
            "recent_report_summaries": snap.get("recent_report_summaries") or ["None uploaded"],
            "questions_to_ask_doctor": suggested_questions,
            "ai_disclaimer": "Generated by MedNexora AI Health Assistant to help organize your visit notes — not a medical diagnosis.",
        }

        if share_with_doctor_id:
            doc = db.query(Doctor).filter(Doctor.id == share_with_doctor_id, Doctor.active.is_(True)).first()
            if not doc:
                raise ValueError("Selected doctor not found.")
            rec = PatientClinicalRecord(
                patient_id=patient.id,
                doctor_id=doc.id,
                record_type="CONSULTATION_NOTE",
                title=f"Pre-Visit Consultation Prep ({patient.full_name or 'Patient'})",
                summary=concerns_summary[:400],
                data_json=json.dumps(summary_obj),
                is_critical=bool(triage.get("is_emergency")),
            )
            db.add(rec)
            db.add(Notification(
                user_id=doc.user_id,
                title=f"Pre-Consultation Summary Shared ({patient.full_name or 'Patient'})",
                message=f"Patient shared consultation preparation notes: {concerns_summary[:120]}",
                category="ASSISTANT",
                priority="NORMAL",
                related_entity_type="PatientClinicalRecord",
            ))
            db.commit()
            summary_obj["shared_with_doctor"] = doc.full_name

        return summary_obj

    @staticmethod
    def serialize_message(m: AIMessage) -> Dict[str, Any]:
        return {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "language": m.language,
            "suggested_department": m.suggested_department,
            "suggested_actions": json.loads(m.suggested_actions_json or "[]"),
            "recommended_hospitals": json.loads(m.recommended_hospitals_json or "[]"),
            "citations": json.loads(m.citations_json or "[]"),
            "is_emergency": bool(m.is_emergency),
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
