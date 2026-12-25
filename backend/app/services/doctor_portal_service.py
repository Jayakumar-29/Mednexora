"""
Doctors Portal Clinical Intelligence, Medication Safety, RAG Assistant,
and Doctor-Patient Queue/Notification Sync Service.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.ai.clinical_engine import ClinicalIntelligenceEngine
from app.ai.prescription_engine import (
    DigitalPrescriptionEngine,
    MEDICINE_KNOWLEDGE_CATALOG,
)
from app.core.config import settings
from app.models.appointment import (
    Appointment,
    AppointmentStatus,
    Notification,
    QueueEvent,
)
from app.models.doctor_portal import DoctorSessionLog, PatientClinicalRecord
from app.models.user import Doctor, Patient

logger = logging.getLogger(__name__)


# Known drug-drug / class-class interaction rules for clinician safety alerts
_DRUG_INTERACTION_RULES: List[Dict[str, Any]] = [
    {
        "group_a": ("ibuprofen", "aceclofenac", "diclofenac", "naproxen", "nsaid", "aspirin", "combiflam", "zerodol"),
        "group_b": ("warfarin", "clopidogrel", "heparin", "apixaban", "rivaroxaban", "prednisolone", "dexamethasone", "steroid"),
        "severity": "HIGH",
        "title": "NSAID + Anticoagulant / Steroid GI Bleed Risk",
        "detail": "Concurrent NSAID with antiplatelet, anticoagulant, or systemic corticosteroid significantly increases gastrointestinal bleeding risk. Consider gastroprotection or alternative analgesia.",
    },
    {
        "group_a": ("paracetamol", "acetaminophen", "dolo", "crocin", "calpol"),
        "group_b": ("combiflam", "sinarest", "sumo", "ultracet", "tramadol+paracetamol"),
        "severity": "MODERATE",
        "title": "Additive Acetaminophen / Paracetamol Hepatotoxicity Check",
        "detail": "Multiple formulations contain paracetamol. Verify total 24-hour paracetamol dose remains <= 3,000–4,000 mg/day in adults.",
    },
    {
        "group_a": ("azithromycin", "ciprofloxacin", "levofloxacin", "ondansetron", "domperidone"),
        "group_b": ("azithromycin", "ciprofloxacin", "levofloxacin", "ondansetron", "amiodarone"),
        "severity": "MODERATE",
        "distinct_pair": True,
        "title": "Additive QT Prolongation Advisory",
        "detail": "Combined macrolide/fluoroquinolone or antiemetic therapy may prolong QTc interval in susceptible cardiac patients.",
    },
    {
        "group_a": ("antacid", "gelusil", "digene", "sucralfate", "iron", "calcium"),
        "group_b": ("ciprofloxacin", "levofloxacin", "doxycycline", "levothyroxine", "thyronorm"),
        "severity": "MODERATE",
        "title": "Oral Chelation / Absorption Reduction",
        "detail": "Multivalent cations and antacids reduce oral absorption of fluoroquinolones, tetracyclines, and levothyroxine. Space doses at least 2 hours apart.",
    },
    {
        "group_a": ("metformin",),
        "group_b": ("furosemide", "lasix", "contrast"),
        "severity": "LOW",
        "title": "Renal Function & Hydration Monitoring",
        "detail": "Monitor serum creatinine/eGFR and hydration when combining metformin with loop diuretics.",
    },
]


class DoctorPortalService:
    """Shared backend logic powering all 12 Doctors Portal modules."""

    @staticmethod
    def log_doctor_event(
        db: Session,
        doctor: Doctor,
        event: str,
        detail: str,
        client_info: str = "Doctor Portal Web",
    ) -> None:
        try:
            db.add(
                DoctorSessionLog(
                    doctor_id=doctor.id,
                    user_id=doctor.user_id,
                    event=event,
                    detail=detail,
                    client_info=client_info,
                    created_at=datetime.now(timezone.utc),
                )
            )
        except Exception as exc:
            logger.warning("DoctorSessionLog skipped: %s", exc)

    @staticmethod
    def notify_patient(
        db: Session,
        patient_id: Optional[int],
        title: str,
        message: str,
        category: str = "APPOINTMENT_UPDATE",
        priority: str = "NORMAL",
        entity_type: Optional[str] = None,
        entity_id: Optional[int] = None,
    ) -> None:
        if not patient_id:
            return
        pat = db.query(Patient).filter(Patient.id == patient_id).first()
        if not pat or not pat.user_id:
            return
        db.add(
            Notification(
                user_id=pat.user_id,
                title=title[:155],
                message=message,
                category=category,
                priority=priority,
                related_entity_type=entity_type,
                related_entity_id=entity_id,
                created_at=datetime.now(timezone.utc),
            )
        )

    @staticmethod
    def notify_affected_waiting_patients(
        db: Session,
        doctor: Doctor,
        reason: str,
        predictions: Dict[int, Dict[str, Any]],
    ) -> int:
        """Notify all waiting/confirmed patients whose queue wait estimate changed."""
        notified = 0
        for apt_id, pred in (predictions or {}).items():
            apt = db.query(Appointment).filter(Appointment.id == apt_id).first()
            if not apt or not apt.patient or not apt.patient.user_id:
                continue
            wait_m = int(round(float(pred.get("estimated_wait_minutes", 0))))
            db.add(
                Notification(
                    user_id=apt.patient.user_id,
                    title=f"Live Queue Wait Update ({apt.appointment_code})",
                    message=(
                        f"{reason}. Updated estimated waiting time for Dr. {doctor.full_name} "
                        f"is now ~{wait_m} mins ({pred.get('patients_ahead', 0)} patient(s) ahead)."
                    ),
                    category="WAITING_TIME_UPDATE",
                    priority="HIGH",
                    related_entity_type="Appointment",
                    related_entity_id=apt.id,
                    created_at=datetime.now(timezone.utc),
                )
            )
            notified += 1
        return notified

    @staticmethod
    def doctor_can_access_patient(db: Session, doctor: Doctor, patient_id: int) -> bool:
        """
        Strict doctor authorization guard:
        A doctor may inspect records for patients who have an appointment with them
        or are assigned to them/their hospital emergency queue.
        """
        has_apt = (
            db.query(Appointment.id)
            .filter(
                Appointment.patient_id == patient_id,
                Appointment.doctor_id == doctor.id,
            )
            .first()
        )
        if has_apt:
            return True
        from app.models.appointment import EmergencyCase

        has_emg = (
            db.query(EmergencyCase.id)
            .filter(
                EmergencyCase.patient_id == patient_id,
                EmergencyCase.assigned_doctor_id == doctor.id,
            )
            .first()
        )
        if has_emg:
            return True
        has_rec = (
            db.query(PatientClinicalRecord.id)
            .filter(
                PatientClinicalRecord.patient_id == patient_id,
                PatientClinicalRecord.doctor_id == doctor.id,
            )
            .first()
        )
        return has_rec is not None

    @staticmethod
    def validate_prescription_safety(
        db: Session,
        doctor: Doctor,
        patient_id: Optional[int],
        medications: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Run allergy check, duplicate therapy check, drug-drug interaction check, and dosage bounds check."""
        allergies: List[str] = []
        prior_meds: List[str] = []

        if patient_id:
            allergy_rows = (
                db.query(PatientClinicalRecord)
                .filter(
                    PatientClinicalRecord.patient_id == patient_id,
                    PatientClinicalRecord.record_type == "ALLERGY",
                )
                .all()
            )
            for row in allergy_rows:
                allergies.append(f"{row.title} {row.summary or ''}".lower())

            recent_apts = (
                db.query(Appointment)
                .filter(
                    Appointment.patient_id == patient_id,
                    Appointment.prescription.isnot(None),
                )
                .order_by(Appointment.scheduled_at.desc())
                .limit(3)
                .all()
            )
            for a in recent_apts:
                try:
                    rx = json.loads(a.prescription or "{}")
                    for m in rx.get("medications") or []:
                        if isinstance(m, dict) and m.get("name"):
                            prior_meds.append(str(m["name"]).lower())
                except Exception:
                    pass

        alerts: List[Dict[str, str]] = []
        seen_canonicals: Dict[str, str] = {}
        med_names_lower: List[str] = []

        for m in medications:
            raw_name = str(m.get("name") or "").strip()
            if not raw_name:
                continue
            nl = raw_name.lower()
            med_names_lower.append(nl)

            # Match against 433 medicine catalog
            matched_cat = None
            for entry in MEDICINE_KNOWLEDGE_CATALOG:
                if any(kw in nl for kw in entry.get("keywords", [])):
                    matched_cat = entry
                    break

            canonical_key = matched_cat["canonical_name"].lower() if matched_cat else nl.split()[0]

            # 1. Duplicate medication alert (within current Rx)
            if canonical_key in seen_canonicals:
                alerts.append({
                    "type": "DUPLICATE_MEDICATION",
                    "severity": "HIGH",
                    "title": f"Duplicate Therapy Detected: {raw_name}",
                    "detail": f"Shares active ingredient/class with '{seen_canonicals[canonical_key]}' already added in this prescription.",
                })
            else:
                seen_canonicals[canonical_key] = raw_name

            # 2. Allergy check
            for alg in allergies:
                for token in [w for w in nl.replace("-", " ").split() if len(w) >= 4]:
                    if token in alg:
                        alerts.append({
                            "type": "ALLERGY_CONFLICT",
                            "severity": "CRITICAL",
                            "title": f"Allergy Warning for {raw_name}",
                            "detail": f"Patient chart records allergy match: '{alg.strip()}'. Verify before prescribing.",
                        })
                        break
                if matched_cat and any(k in alg for k in matched_cat.get("keywords", [])):
                    alerts.append({
                        "type": "ALLERGY_CONFLICT",
                        "severity": "CRITICAL",
                        "title": f"Class Allergy Alert: {raw_name}",
                        "detail": f"Documented patient allergy ('{alg.strip()}') overlaps with {matched_cat['generic_name']}.",
                    })

            # 3. Dosage / frequency validation
            dosage_str = str(m.get("dosage") or "").strip().lower()
            duration_str = str(m.get("duration") or "").strip().lower()
            if not dosage_str:
                alerts.append({
                    "type": "DOSAGE_VALIDATION",
                    "severity": "MODERATE",
                    "title": f"Missing Dosage for {raw_name}",
                    "detail": "Specify an exact strength/unit dosage before signing the digital prescription.",
                })
            elif any(x in dosage_str for x in ("10 tab", "8 tab", "5000mg", "4000mg")):
                alerts.append({
                    "type": "DOSAGE_VALIDATION",
                    "severity": "HIGH",
                    "title": f"High Single-Dose Check: {raw_name} ({dosage_str})",
                    "detail": "Specified unit quantity appears above typical outpatient single-dose range. Double-check dosing units.",
                })
            if not duration_str:
                alerts.append({
                    "type": "DOSAGE_VALIDATION",
                    "severity": "LOW",
                    "title": f"Duration Unspecified for {raw_name}",
                    "detail": "Specify treatment duration (e.g., 5 Days) so patient daily schedules display accurately.",
                })

        # 4. Drug-Drug interactions (between current Rx meds AND active recent meds)
        combined_names = list(set(med_names_lower + prior_meds))
        for rule in _DRUG_INTERACTION_RULES:
            hits_a = [n for n in med_names_lower if any(k in n for k in rule["group_a"])]
            hits_b = [n for n in combined_names if any(k in n for k in rule["group_b"])]
            if not hits_a or not hits_b:
                continue
            if rule.get("distinct_pair") and set(hits_a) == set(hits_b) and len(hits_a) < 2:
                continue
            alerts.append({
                "type": "DRUG_INTERACTION",
                "severity": rule["severity"],
                "title": rule["title"],
                "detail": f"{rule['detail']} (Detected: {', '.join(set(hits_a + hits_b))})",
            })

        return {
            "safe_to_sign": not any(a["severity"] in ("CRITICAL", "HIGH") for a in alerts),
            "alert_count": len(alerts),
            "alerts": alerts,
            "checked_allergies_count": len(allergies),
            "checked_prior_meds_count": len(prior_meds),
        }

    @classmethod
    def run_clinical_copilot(
        cls,
        db: Session,
        doctor: Doctor,
        query: str,
        mode: str = "CLINICAL_QUERY",
        patient_id: Optional[int] = None,
        appointment_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        RAG + LLM AI Medical Assistant strictly for licensed Doctor Decision Support.
        Retrieves authorized patient EHR context + 433-Issue Clinical Engine +
        Medicine Safety Guide and produces cited clinical guidance.
        """
        clean_q = (query or "").strip()
        citations: List[Dict[str, str]] = []
        patient_context_lines: List[str] = []
        patient_obj: Optional[Patient] = None

        if patient_id:
            if not cls.doctor_can_access_patient(db, doctor, patient_id):
                raise PermissionError("Doctor is not authorized to access this patient's records.")
            patient_obj = db.query(Patient).filter(Patient.id == patient_id).first()
            if patient_obj:
                patient_context_lines.append(
                    f"Patient: {patient_obj.full_name or 'Patient'} | Age: {patient_obj.age or 'N/A'} | "
                    f"Gender: {patient_obj.gender or 'N/A'} | Blood Group: {patient_obj.blood_group or 'N/A'}"
                )
                citations.append({
                    "source": "MedNexora Patient EHR",
                    "reference": f"Patient #{patient_obj.id} ({patient_obj.full_name or 'Profile'})",
                    "snippet": "Authorized demographic and longitudinal consultation record.",
                })
                pat_apts = (
                    db.query(Appointment)
                    .filter(
                        Appointment.patient_id == patient_id,
                        Appointment.doctor_id == doctor.id,
                    )
                    .order_by(Appointment.scheduled_at.desc())
                    .limit(5)
                    .all()
                )
                for apt in pat_apts:
                    patient_context_lines.append(
                        f"- Visit {apt.appointment_code} ({apt.scheduled_at.strftime('%d %b %Y')}): "
                        f"Status={apt.status}, Symptoms={apt.symptoms or 'N/A'}, Diagnosis={apt.diagnosis or 'Pending'}"
                    )
                pat_records = (
                    db.query(PatientClinicalRecord)
                    .filter(PatientClinicalRecord.patient_id == patient_id)
                    .order_by(PatientClinicalRecord.created_at.desc())
                    .limit(8)
                    .all()
                )
                for rec in pat_records:
                    patient_context_lines.append(
                        f"- [{rec.record_type}] {rec.title}: {rec.summary or ''}"
                    )
                    citations.append({
                        "source": f"Patient {rec.record_type.replace('_', ' ').title()}",
                        "reference": f"Record #{rec.id}",
                        "snippet": f"{rec.title} — {(rec.summary or '')[:100]}",
                    })

        apt_obj = None
        if appointment_id:
            apt_obj = db.query(Appointment).filter(
                Appointment.id == appointment_id,
                Appointment.doctor_id == doctor.id,
            ).first()
            if apt_obj and not clean_q:
                clean_q = apt_obj.diagnosis or apt_obj.symptoms or apt_obj.requirement or "General evaluation"

        # 1. Retrieve grounded medical knowledge from 433-Issue Clinical Engine
        rag_query = clean_q or (patient_context_lines[1] if len(patient_context_lines) > 1 else doctor.specialization)
        clinical_match = ClinicalIntelligenceEngine.analyze(rag_query)
        matched_title = clinical_match.get("matched_condition") or clean_q
        matched_dept = clinical_match.get("detected_specialty") or doctor.specialization
        rx_assist = DigitalPrescriptionEngine.suggest_for_issue(rag_query)

        if clinical_match and matched_title:
            citations.append({
                "source": "MedNexora 433-Issue Clinical Knowledge Reference",
                "reference": f"Issue #{clinical_match.get('issue_no', 'N/A')} · {matched_title}",
                "snippet": f"Dept: {matched_dept} | Urgency: {clinical_match.get('urgency')} | {(clinical_match.get('initial_care') or '')[:120]}",
            })

        if rx_assist and rx_assist.get("medicine_category"):
            citations.append({
                "source": "MedNexora Medicine & Safety Workbook (433 Issues)",
                "reference": f"{rx_assist.get('health_issue')} · {rx_assist.get('medicine_category')}",
                "snippet": (rx_assist.get("caution") or "")[:140],
            })

        related = clinical_match.get("related_issues") or []
        differentials = [
            f"#{item.get('issue_no')} {item.get('health_issue')} ({item.get('department')} · {item.get('urgency')})"
            for item in related[:4]
        ]

        # 2. Optional live OpenAI clinician synthesis (RAG-grounded)
        ai_reply = None
        provider = "mednexora_clinical_rag"
        if settings.OPENAI_API_KEY:
            try:
                from openai import OpenAI

                client = OpenAI(api_key=settings.OPENAI_API_KEY)
                sys_prompt = (
                    "You are MedNexora Clinical Copilot assisting a licensed physician. "
                    "Use ONLY the retrieved clinical reference and authorized patient EHR context below. "
                    "Support clinical decision-making clearly with bulleted sections; explicitly remind the doctor "
                    "that final diagnosis and prescribing authority rest solely with the attending clinician. "
                    "Cite the retrieved sources inline as [Ref 1], [Ref 2], etc."
                )
                context_block = (
                    f"Doctor: Dr. {doctor.full_name} ({doctor.specialization})\n"
                    f"Mode: {mode}\n"
                    f"Authorized EHR Context:\n" + ("\n".join(patient_context_lines) or "None provided") + "\n\n"
                    f"Retrieved Clinical Knowledge (#{clinical_match.get('issue_no')} {matched_title}):\n"
                    f"- Department: {matched_dept}, Urgency: {clinical_match.get('urgency')}\n"
                    f"- Possible Causes: {clinical_match.get('possible_causes')}\n"
                    f"- General Management: {clinical_match.get('general_management')}\n"
                    f"- Usual Treatment: {clinical_match.get('usual_treatment')}\n"
                    f"- Red Flags / When to Escalate: {clinical_match.get('when_to_seek_care')}\n"
                    f"- Medicine Safety Guidance: Category={rx_assist.get('medicine_category')}, "
                    f"Caution={rx_assist.get('caution')}, Examples={', '.join(rx_assist.get('example_medicines') or [])}\n"
                )
                completion = client.chat.completions.create(
                    model=settings.OPENAI_MODEL,
                    temperature=0.2,
                    max_tokens=650,
                    messages=[
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": f"{context_block}\nClinician Request ({mode}): {clean_q}"},
                    ],
                )
                ai_reply = (completion.choices[0].message.content or "").strip()
                if ai_reply:
                    provider = f"openai_{settings.OPENAI_MODEL}_rag"
            except Exception as exc:
                logger.warning("OpenAI doctor copilot fallback to deterministic RAG: %s", exc)

        # 3. Deterministic structured clinical RAG output fallback (always available)
        if not ai_reply:
            if mode == "DISCHARGE_SUMMARY":
                pat_hdr = patient_context_lines[0] if patient_context_lines else "Authorized Patient"
                ai_reply = (
                    f"### Draft Clinical Discharge / Visit Summary\n"
                    f"- **Attending Clinician**: Dr. {doctor.full_name} ({doctor.specialization})\n"
                    f"- **Patient**: {pat_hdr}\n"
                    f"- **Primary Focus**: {matched_title} ({matched_dept})\n"
                    f"- **Clinical Management Plan**: {clinical_match.get('general_management') or clinical_match.get('usual_treatment')}\n"
                    f"- **Medication Class Guidance**: {rx_assist.get('medicine_category')} — {rx_assist.get('caution')}\n"
                    f"- **Red-Flag Return Precautions**: {clinical_match.get('when_to_seek_care')}\n\n"
                    f"*Clinician verification required before signing or releasing to patient.*"
                )
            elif mode == "CONSULTATION_NOTE":
                ai_reply = (
                    f"### Structured SOAP Note Draft\n"
                    f"- **Subjective**: Patient presentation / query: {clean_q}. "
                    f"{('Recent EHR context: ' + '; '.join(patient_context_lines[:3])) if patient_context_lines else ''}\n"
                    f"- **Objective / Assessment Reference**: Matched Clinical Reference #{clinical_match.get('issue_no')} — "
                    f"{matched_title} (Urgency: {clinical_match.get('urgency')}). "
                    f"Differential considerations: {', '.join(differentials) or 'Evaluate clinically'}.\n"
                    f"- **Plan Reference**: {clinical_match.get('initial_care')} | "
                    f"Monitoring: {clinical_match.get('when_to_seek_care')}."
                )
            else:
                ai_reply = (
                    f"### Clinical Decision Support: {matched_title}\n"
                    f"- **Specialty & Urgency**: {matched_dept} · **{clinical_match.get('urgency')}**\n"
                    f"- **Etiology / Possible Causes**: {clinical_match.get('possible_causes')}\n"
                    f"- **Guideline Management & Workup**: {clinical_match.get('general_management') or clinical_match.get('usual_treatment')}\n"
                    f"- **Pharmacology & Safety Reference**: {rx_assist.get('medicine_category')} "
                    f"(Examples: {', '.join(rx_assist.get('example_medicines') or ['Standard supportive care'])}). "
                    f"**Caution**: {rx_assist.get('caution')}\n"
                    f"- **Escalation / Red Flags**: {clinical_match.get('when_to_seek_care')}\n"
                    + (
                        f"\n**Authorized Patient Context Included**:\n" + "\n".join(patient_context_lines[:5])
                        if patient_context_lines
                        else ""
                    )
                )

        return {
            "reply": ai_reply,
            "mode": mode,
            "provider": provider,
            "matched_issue": matched_title,
            "department": matched_dept,
            "urgency": clinical_match.get("urgency"),
            "differentials": differentials,
            "follow_up_suggestion": (
                f"Re-evaluate within 48–72 hours if {clinical_match.get('urgency', '').lower()} symptoms persist; "
                f"educate patient on red flags: {clinical_match.get('when_to_seek_care')}"
            ),
            "medicine_guidance": {
                "category": rx_assist.get("medicine_category"),
                "caution": rx_assist.get("caution"),
                "examples": rx_assist.get("example_medicines") or [],
            },
            "citations": citations,
            "disclaimer": "Clinical Decision Support Only — MedNexora AI assists authorized physicians and does not independently diagnose or prescribe.",
        }
