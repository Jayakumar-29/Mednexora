"""
MedNexora LLM Patient Assistance Service.
Grounded waiting-time explainer, intent parsing, safety escalation, and telemetry persistence.
"""
from datetime import datetime, timezone
from typing import Dict, Any, Optional
import os
import re
import json
import logging
from sqlalchemy.orm import Session

from app.models.appointment import (
    Appointment, AppointmentQueue, AppointmentStatus, DoctorAvailability,
    DoctorStatus, EmergencyCase, LLMInteraction
)
from app.models.user import Doctor
from app.llm.schemas import (
    PatientIntentResponse, PatientIntentType, ClinicalUrgency,
    WaitingTimeExplanationResponse
)
from app.llm.safety import ClinicalSafetyInterceptor
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine

logger = logging.getLogger(__name__)


class LLMPatientService:
    """
    Provider-independent clinical communication agent.
    Combines rule-grounded deterministic facts with API model fallbacks.
    """

    @classmethod
    def understand_patient_request(
        cls,
        db: Session,
        message: str,
        user_id: Optional[int] = None,
        appointment_id: Optional[int] = None
    ) -> PatientIntentResponse:
        """
        Parses intent, urgency, and recommended actions from a patient message.
        """
        start_time = datetime.now(timezone.utc)

        # 1. First: Run deterministic clinical safety interceptor
        is_emg, symptom = ClinicalSafetyInterceptor.evaluate(message)
        if is_emg:
            resp_dict = ClinicalSafetyInterceptor.build_emergency_response(symptom or "Acute distress")
            cls._record_interaction(
                db=db,
                user_id=user_id,
                appointment_id=appointment_id,
                request_type="SAFETY_TRIAGE",
                prompt=message,
                grounded_facts={"symptom": symptom, "escalated": True},
                raw_response=json.dumps(resp_dict),
                parsed_json=resp_dict,
                latency_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
            return PatientIntentResponse(**resp_dict)

        # 2. Extract operational context if appointment_id provided
        grounded_facts = {}
        apt = None
        if appointment_id:
            apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
            if apt:
                pred = HybridWaitingTimeEngine.predict(db, appointment_id, persist_prediction=False)
                grounded_facts = {
                    "doctor": apt.doctor.full_name if apt.doctor and apt.doctor.full_name else (apt.doctor.user.username if apt.doctor and apt.doctor.user else "Assigned Doctor"),
                    "department": apt.department,
                    "scheduled_time": apt.scheduled_at.strftime("%I:%M %p") if apt.scheduled_at else None,
                    "status": apt.status,
                    "estimated_wait_minutes": pred.get("estimated_wait_minutes", 0),
                    "patients_ahead": pred.get("patients_ahead", 0),
                    "top_factors": pred.get("top_factors", []),
                }

        # 3. Intent Classification
        msg_lower = message.lower()
        intent = PatientIntentType.GENERAL_INQUIRY
        urgency = ClinicalUrgency.NORMAL
        confidence = 0.85
        entities = {}
        explanation = ""
        action = ""

        if any(w in msg_lower for w in ["why", "delay", "taking so long", "late", "still waiting"]):
            intent = PatientIntentType.EXPLAIN_DELAY
            confidence = 0.95
            if apt and grounded_facts:
                mins = grounded_facts['estimated_wait_minutes']
                ahead = grounded_facts['patients_ahead']
                factors = "; ".join(grounded_facts['top_factors']) if grounded_facts['top_factors'] else "Active patient queue"
                explanation = (
                    f"Your consultation with {grounded_facts['doctor']} is currently projected at an estimated {mins} minutes wait. "
                    f"There {'is' if ahead==1 else 'are'} currently {ahead} patient{'s' if ahead!=1 else ''} ahead of you. "
                    f"Factors affecting the queue: {factors}."
                )
                action = "Please remain checked-in and stay seated near the consultation waiting lounge."
            else:
                explanation = "Queue times vary based on case complexity and emergency duty interruptions."
                action = "Please check your live waiting-time card in your patient portal."

        elif any(w in msg_lower for w in ["how long", "wait time", "estimate", "when will", "my turn", "token"]):
            intent = PatientIntentType.ASK_WAIT_TIME
            confidence = 0.98
            if apt and grounded_facts:
                mins = grounded_facts['estimated_wait_minutes']
                ahead = grounded_facts['patients_ahead']
                explanation = (
                    f"Your estimated waiting time is approximately {mins} minutes with {ahead} patient(s) ahead. "
                    f"This estimate updates dynamically based on consultation progress."
                )
                action = "Your token will be announced on the waiting screen when the doctor is ready."
            else:
                explanation = "Waiting times depend on your position in the doctor's active queue."
                action = "Open your appointment details to view live queue tracking."

        elif any(w in msg_lower for w in ["reschedule", "postpone", "change date", "change time"]):
            intent = PatientIntentType.RESCHEDULE_APPOINTMENT
            confidence = 0.92
            explanation = "You can select an alternative available slot for your doctor through the reschedule workflow."
            action = "Click 'Reschedule' on your appointment card to view available dates."

        elif any(w in msg_lower for w in ["cancel", "cannot make it", "drop"]):
            intent = PatientIntentType.CANCEL_APPOINTMENT
            confidence = 0.90
            explanation = "Cancelling will release your held slot to other patients in need."
            action = "Confirm cancellation through the appointment options menu."

        elif any(w in msg_lower for w in ["book", "appointment with", "need a doctor", "consultation"]):
            intent = PatientIntentType.BOOK_APPOINTMENT
            confidence = 0.88
            explanation = "MedNexora allows you to book verified specialists across hospitals in your city."
            action = "Navigate to Find Hospitals & Doctors to choose your required specialty."

        else:
            explanation = "MedNexora patient assistance is ready to help with queue tracking, doctor availability, and appointment management."
            action = "Ask any questions regarding your appointment delay, doctor schedule, or hospital visit."

        result_dict = {
            "intent": intent.value,
            "confidence": confidence,
            "urgency": urgency.value,
            "entities": entities,
            "explanation": explanation,
            "recommended_action": action,
            "safety_escalation": False,
            "emergency_contact": None,
            "disclaimer": "Estimated — not guaranteed. MedNexora AI provides operational guidance and does not replace emergency clinical diagnosis."
        }

        # Telemetry persistence
        cls._record_interaction(
            db=db,
            user_id=user_id,
            appointment_id=appointment_id,
            request_type="INTENT_PARSING",
            prompt=message,
            grounded_facts=grounded_facts,
            raw_response=json.dumps(result_dict),
            parsed_json=result_dict,
            latency_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
        )

        return PatientIntentResponse(**result_dict)

    @classmethod
    def explain_waiting_time(
        cls,
        db: Session,
        appointment_id: int,
        user_question: Optional[str] = None,
        user_id: Optional[int] = None
    ) -> WaitingTimeExplanationResponse:
        """
        Generates a transparent, grounded explanation of an appointment's waiting time
        strictly citing actual queue facts without fabricating promises.
        """
        start_time = datetime.now(timezone.utc)
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not apt:
            raise ValueError(f"Appointment {appointment_id} not found.")

        pred = HybridWaitingTimeEngine.predict(db, appointment_id, persist_prediction=False)

        doc_name = apt.doctor.full_name if apt.doctor and apt.doctor.full_name else (apt.doctor.user.username if apt.doctor and apt.doctor.user else "Assigned Doctor")
        dept = apt.department
        mins = pred.get("estimated_wait_minutes", 0.0)
        start_iso = pred.get("predicted_consultation_start")
        patients_ahead = pred.get("patients_ahead", 0)
        status = apt.status
        factors = pred.get("top_factors", [])

        # Build grounded explanation
        explanation_parts = [
            f"Your current estimated wait time for {doc_name} ({dept}) is approximately {int(mins)} minutes."
        ]
        if patients_ahead == 0:
            explanation_parts.append("You are currently the next patient in line.")
        else:
            explanation_parts.append(f"There are currently {patients_ahead} patient(s) ahead of you in queue.")

        if factors:
            explanation_parts.append("Key real-time factors: " + "; ".join(factors) + ".")

        explanation_parts.append("Please note: Emergency cases and complex patient consultations may cause delays. Estimates are updated dynamically.")

        grounded_explanation = " ".join(explanation_parts)

        next_steps = [
            "Ensure you have checked in at the hospital reception or self-service kiosk.",
            "Keep your identity card and previous medical records ready.",
            "Remain within the clinical waiting area to hear your token call."
        ]

        resp = WaitingTimeExplanationResponse(
            appointment_id=appointment_id,
            doctor_name=doc_name,
            department=dept,
            estimated_wait_minutes=mins,
            predicted_consultation_start=start_iso,
            patients_ahead=patients_ahead,
            current_status=status,
            grounded_explanation=grounded_explanation,
            key_factors=factors,
            next_steps=next_steps,
            disclaimer="Estimated — not guaranteed"
        )

        cls._record_interaction(
            db=db,
            user_id=user_id,
            appointment_id=appointment_id,
            request_type="WAITING_TIME_EXPLANATION",
            prompt=user_question or "Why is my waiting time estimated at this value?",
            grounded_facts={
                "doctor": doc_name,
                "dept": dept,
                "mins": mins,
                "patients_ahead": patients_ahead,
                "factors": factors
            },
            raw_response=grounded_explanation,
            parsed_json=resp.model_dump(),
            latency_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
        )

        return resp

    @classmethod
    def _record_interaction(
        cls,
        db: Session,
        user_id: Optional[int],
        appointment_id: Optional[int],
        request_type: str,
        prompt: str,
        grounded_facts: Dict[str, Any],
        raw_response: str,
        parsed_json: Dict[str, Any],
        latency_ms: float
    ):
        try:
            interaction = LLMInteraction(
                user_id=user_id,
                appointment_id=appointment_id,
                request_type=request_type,
                prompt_text=prompt,
                grounded_facts_json=json.dumps(grounded_facts),
                raw_response_text=raw_response,
                parsed_intent_json=json.dumps(parsed_json),
                tokens_used=len(prompt.split()) + len(raw_response.split()),
                latency_ms=round(latency_ms, 2)
            )
            db.add(interaction)
            db.commit()
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to record LLM interaction telemetry: {e}")
