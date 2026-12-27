from datetime import date, datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class SlotOut(BaseModel):
    id: int
    doctor_id: int
    hospital_id: int
    slot_date: date
    start_time: str
    end_time: str
    duration_minutes: int
    starts_at: datetime
    capacity: int
    booked_count: int
    status: str
    is_held: bool = False

    class Config:
        from_attributes = True


class SlotHoldRequest(BaseModel):
    slot_id: int


class SlotHoldResponse(BaseModel):
    success: bool
    message: str
    held_until: Optional[datetime] = None


class AppointmentCreate(BaseModel):
    slot_id: int
    appointment_type: Optional[str] = "General Consultation"
    requirement: Optional[str] = Field(None, max_length=2000)
    symptoms: Optional[str] = Field(None, max_length=2000)


class AppointmentOut(BaseModel):
    id: int
    appointment_code: str
    patient_id: int
    hospital_id: Optional[int] = None
    doctor_id: Optional[int] = None
    slot_id: Optional[int] = None
    department: str
    appointment_type: str
    requirement: Optional[str] = None
    symptoms: Optional[str] = None
    status: str
    scheduled_at: datetime
    scheduled_end: Optional[datetime] = None
    hospital_name: Optional[str] = None
    doctor_name: Optional[str] = None
    token: Optional[str] = None
    queue_position: int = 0
    patients_ahead: int = 0
    estimated_wait_minutes: float = 0
    waiting_time: float = 0
    avg_time: float = 18.0
    predicted_consultation_start: Optional[str] = None
    top_factors: List[str] = []
    wait_disclaimer: str = "Estimated — not guaranteed"
    prescription: Optional[str] = None
    diagnosis: Optional[str] = None
    feedback_submitted: bool = False
    feedback: Optional[Dict[str, Any]] = None
    doctor_rating: float = 0.0
    doctor_review_count: int = 0
    priority_level: Optional[str] = "NORMAL"
    consultation_instructions: Optional[str] = None
    follow_up_date: Optional[str] = None
    payment_mode: Optional[str] = "PAY_AT_HOSPITAL"
    payment_status: Optional[str] = "PENDING"
    payment_method: Optional[str] = None
    consultation_fee: Optional[float] = None
    patient_name: Optional[str] = None
    patient_username: Optional[str] = None
    hospital_address: Optional[str] = None
    hospital_city: Optional[str] = None
    hospital_phone: Optional[str] = None
    hospital_type: Optional[str] = None
    slot_start_time: Optional[str] = None
    slot_end_time: Optional[str] = None
    slot_duration_minutes: Optional[int] = None
    patient_checked_in_online: bool = False
    physical_arrival_verified: bool = False
    queue_status: Optional[str] = None

    class Config:
        from_attributes = True


class AIRecommendationRequest(BaseModel):
    hospital_id: Optional[int] = None
    doctor_id: Optional[int] = None
    department_name: Optional[str] = None
    preferred_date: Optional[date] = None
    preferred_time_range: Optional[str] = None  # e.g., "16:00-18:00" or "morning" or "evening"
    appointment_type: Optional[str] = "General Consultation"


class WaitTimeResponse(BaseModel):
    estimated_wait_minutes: int
    patients_ahead: int
    current_in_consultation: bool
    avg_consultation_minutes: int
    disclaimer: str = "Estimated — not guaranteed"
    status_note: str


class QueueActionRequest(BaseModel):
    action: str = Field(..., pattern="^(CALL_NEXT|START_CONSULTATION|COMPLETE|MARK_NO_SHOW|EMERGENCY_DELAY)$")
    appointment_id: Optional[int] = None


class DoctorBreakItem(BaseModel):
    start_time: str
    end_time: str
    label: str = "Break"


class DoctorScheduleUpdateRequest(BaseModel):
    available_date: Optional[date] = None
    working_days: Optional[List[str]] = None
    start_time: str = "09:00"
    end_time: str = "17:00"
    consultation_minutes: int = Field(10, ge=5, le=90)
    consultation_durations: Optional[Dict[str, int]] = None  # e.g., {"General Consultation": 10, "Follow-up": 5, "Detailed Consultation": 15}
    free_windows: Optional[List[DoctorBreakItem]] = None  # Optional multiple doctor free-time blocks [{"start_time":"09:30","end_time":"12:30","label":"Morning"}]
    apply_days: int = Field(1, ge=1, le=30)
    max_workload: Optional[int] = 25
    temporary_unavailability: Optional[bool] = False
    emergency_duty: Optional[bool] = False
    leave_start: Optional[date] = None
    leave_end: Optional[date] = None
    special_notes: Optional[str] = None
    breaks: List[DoctorBreakItem] = []


class DoctorStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(AVAILABLE|IN_CONSULTATION|EMERGENCY_DUTY|UNAVAILABLE|ON_LEAVE)$")
    reason: Optional[str] = None


class EmergencyCaseCreateRequest(BaseModel):
    hospital_id: int
    patient_name: str
    patient_phone: str
    patient_symptoms: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_address: Optional[str] = None
    priority: str = "EMERGENCY"


class EmergencyCaseOut(BaseModel):
    id: int
    case_id: str
    patient_id: Optional[int] = None
    hospital_id: int
    hospital_name: Optional[str] = None
    patient_name: str
    patient_phone: str
    patient_symptoms: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_address: Optional[str] = None
    arrival_status: str
    priority: str
    created_at: datetime
    acknowledged_at: Optional[datetime] = None
    assigned_doctor_name: Optional[str] = None

    class Config:
        from_attributes = True


class HelpRequestCreate(BaseModel):
    category: str = "GENERAL"
    topic: str
    message: str
    priority: str = "MEDIUM"
    ai_conversation: Optional[str] = None


class HelpRequestOut(BaseModel):
    id: int
    patient_id: Optional[int] = None
    category: str
    topic: str
    message: str
    priority: str
    status: str
    assigned_staff: Optional[str] = None
    ai_summary: Optional[str] = None
    staff_response: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AIHelpDeskChatRequest(BaseModel):
    message: str
    conversation_history: List[Dict[str, str]] = []
    language: Optional[str] = None


class AIHelpDeskChatResponse(BaseModel):
    response: str
    intent: str
    suggest_human_handoff: bool = False
    quick_actions: List[Dict[str, str]] = []
