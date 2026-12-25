"""
Pydantic schemas for structured LLM intent parsing, waiting-time explanations,
and clinical triage safety routing.
"""
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
import enum


class PatientIntentType(str, enum.Enum):
    ASK_WAIT_TIME = "ASK_WAIT_TIME"
    EXPLAIN_DELAY = "EXPLAIN_DELAY"
    RESCHEDULE_APPOINTMENT = "RESCHEDULE_APPOINTMENT"
    CANCEL_APPOINTMENT = "CANCEL_APPOINTMENT"
    BOOK_APPOINTMENT = "BOOK_APPOINTMENT"
    EMERGENCY_REPORT = "EMERGENCY_REPORT"
    GENERAL_INQUIRY = "GENERAL_INQUIRY"


class ClinicalUrgency(str, enum.Enum):
    NORMAL = "NORMAL"
    URGENT = "URGENT"
    CRITICAL_EMERGENCY = "CRITICAL_EMERGENCY"


class PatientIntentResponse(BaseModel):
    intent: PatientIntentType = Field(..., description="Classified intent of patient message")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score between 0 and 1")
    urgency: ClinicalUrgency = Field(default=ClinicalUrgency.NORMAL, description="Assessed clinical urgency")
    entities: Dict[str, Any] = Field(default_factory=dict, description="Extracted entities like doctor, department, time")
    explanation: str = Field(..., description="Natural language explanation grounded in operational facts")
    recommended_action: str = Field(..., description="Next operational or medical step for the patient")
    safety_escalation: bool = Field(default=False, description="Whether safety trigger intercepted this request")
    emergency_contact: Optional[str] = Field(default=None, description="Direct hospital emergency line or national 108")
    disclaimer: str = Field(
        default="Estimated — not guaranteed. MedNexora AI provides operational guidance and does not replace emergency clinical diagnosis.",
        description="Mandatory medical/legal disclaimer"
    )


class WaitingTimeExplanationRequest(BaseModel):
    appointment_id: int
    user_question: Optional[str] = None


class WaitingTimeExplanationResponse(BaseModel):
    appointment_id: int
    doctor_name: str
    department: str
    estimated_wait_minutes: float
    predicted_consultation_start: Optional[str] = None
    patients_ahead: int
    current_status: str
    grounded_explanation: str
    key_factors: List[str]
    next_steps: List[str]
    disclaimer: str = "Estimated — not guaranteed"
