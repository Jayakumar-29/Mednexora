import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, DateTime, Date, Time, ForeignKey, Text, Float, Boolean, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class DoctorStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    IN_CONSULTATION = "IN_CONSULTATION"
    EMERGENCY_DUTY = "EMERGENCY_DUTY"
    UNAVAILABLE = "UNAVAILABLE"
    ON_LEAVE = "ON_LEAVE"


class SlotStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    HELD = "HELD"
    BOOKED = "BOOKED"
    CANCELLED = "CANCELLED"
    BLOCKED = "BLOCKED"


class AppointmentStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CHECKED_IN = "CHECKED_IN"
    WAITING = "WAITING"
    IN_CONSULTATION = "IN_CONSULTATION"
    COMPLETED = "COMPLETED"
    RESCHEDULED = "RESCHEDULED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    NO_SHOW = "NO_SHOW"
    EMERGENCY_DELAYED = "EMERGENCY_DELAYED"


class BookingSource(str, enum.Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    WALK_IN = "WALK_IN"
    URGENT = "URGENT"
    CLINICAL_STAFF = "CLINICAL_STAFF"


class AppointmentType(str, enum.Enum):
    GENERAL = "General Consultation"
    FOLLOW_UP = "Follow-up"
    SPECIALIST = "Specialist Consultation"
    DETAILED = "Detailed Consultation"


class EmergencyPriority(str, enum.Enum):
    CRITICAL = "CRITICAL"
    EMERGENCY = "EMERGENCY"
    URGENT = "URGENT"


class EmergencyArrivalStatus(str, enum.Enum):
    INCOMING = "Incoming"
    ARRIVED = "Arrived"
    TRIAGED = "Triaged"
    ADMITTED = "Admitted"
    DISCHARGED = "Discharged"
    TRANSFERRED = "Transferred"


class DoctorAvailability(Base):
    __tablename__ = "doctor_availability"

    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    available_date = Column(Date, nullable=False, index=True)
    day_of_week = Column(String(20), nullable=True)  # Monday, Tuesday, etc.
    start_time = Column(String(10), default="09:00", nullable=False)  # HH:MM format
    end_time = Column(String(10), default="17:00", nullable=False)    # HH:MM format
    status = Column(String(30), default=DoctorStatus.AVAILABLE.value, nullable=False)
    consultation_minutes = Column(Integer, default=20, nullable=False)
    consultation_durations_json = Column(Text, nullable=True)  # JSON map: {"General Consultation": 20, "Follow-up": 10, ...}
    daily_working_duration = Column(Integer, nullable=True)  # in minutes
    max_workload = Column(Integer, default=25, nullable=False)
    special_notes = Column(Text, nullable=True)
    max_patients = Column(Integer, default=25, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)

    doctor = relationship("Doctor")
    breaks = relationship("DoctorBreak", back_populates="availability", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("doctor_id", "available_date", name="uq_doctor_availability_day"),)


class DoctorBreak(Base):
    __tablename__ = "doctor_breaks"

    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    availability_id = Column(Integer, ForeignKey("doctor_availability.id", ondelete="CASCADE"), nullable=True)
    start_time = Column(String(10), nullable=False)  # e.g., "13:00" or "18:00"
    end_time = Column(String(10), nullable=False)    # e.g., "13:30" or "18:15"
    label = Column(String(100), default="Break / Rest", nullable=False)

    availability = relationship("DoctorAvailability", back_populates="breaks")
    doctor = relationship("Doctor")


class DoctorLeave(Base):
    __tablename__ = "doctor_leaves"

    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    reason = Column(String(255), nullable=True)
    status = Column(String(30), default="APPROVED", nullable=False)

    doctor = relationship("Doctor")


class AppointmentSlot(Base):
    __tablename__ = "appointment_slots"

    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    availability_id = Column(Integer, ForeignKey("doctor_availability.id", ondelete="CASCADE"), nullable=True)
    slot_date = Column(Date, nullable=False, index=True)
    start_time = Column(String(10), nullable=False)  # HH:MM
    end_time = Column(String(10), nullable=False)    # HH:MM
    duration_minutes = Column(Integer, default=20, nullable=False)
    starts_at = Column(DateTime, nullable=False, index=True)
    capacity = Column(Integer, default=1, nullable=False)
    booked_count = Column(Integer, default=0, nullable=False)
    status = Column(String(30), default=SlotStatus.AVAILABLE.value, nullable=False, index=True)
    
    # Real-time slot locking
    held_by_patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    held_until = Column(DateTime, nullable=True)

    doctor = relationship("Doctor")
    hospital = relationship("Hospital")
    availability = relationship("DoctorAvailability")


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True)
    appointment_code = Column(String(40), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    slot_id = Column(Integer, ForeignKey("appointment_slots.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    department = Column(String(150), nullable=False)
    appointment_type = Column(String(50), default=AppointmentType.GENERAL.value, nullable=False)
    
    requirement = Column(Text, nullable=True)
    symptoms = Column(Text, nullable=True)
    status = Column(String(30), default=AppointmentStatus.CONFIRMED.value, nullable=False, index=True)
    scheduled_at = Column(DateTime, nullable=False, index=True)
    scheduled_end = Column(DateTime, nullable=True)
    
    # Live consultation tracking & ground-truth collection
    actual_arrival_time = Column(DateTime, nullable=True)
    actual_consultation_start = Column(DateTime, nullable=True)
    actual_consultation_end = Column(DateTime, nullable=True)
    actual_wait_minutes = Column(Float, nullable=True)
    actual_duration_minutes = Column(Float, nullable=True)
    is_emergency = Column(Boolean, default=False, nullable=False)
    emergency_severity = Column(String(30), nullable=True)

    # Clinical outcomes & prescription
    prescription = Column(Text, nullable=True)
    diagnosis = Column(String(255), nullable=True)
    priority_level = Column(String(30), default="NORMAL", nullable=True)
    consultation_instructions = Column(Text, nullable=True)
    follow_up_date = Column(String(40), nullable=True)

    # Unified Appointment Engine & Receptionist/Audit Metadata
    booking_source = Column(String(30), default="ONLINE", nullable=True, index=True)
    created_by_user_id = Column(Integer, nullable=True)
    created_by_role = Column(String(30), default="patient", nullable=True)
    urgent_reason = Column(Text, nullable=True)
    urgent_approval_status = Column(String(30), nullable=True)
    urgent_approved_by_doctor_id = Column(Integer, nullable=True)
    checked_in_by_user_id = Column(Integer, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    cancellation_reason = Column(Text, nullable=True)
    payment_mode = Column(String(30), default="PAY_AT_HOSPITAL", nullable=True)
    payment_status = Column(String(30), default="PENDING", nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    patient = relationship("Patient")
    hospital = relationship("Hospital")
    doctor = relationship("Doctor")
    slot = relationship("AppointmentSlot")
    queue_entry = relationship("AppointmentQueue", back_populates="appointment", uselist=False, cascade="all, delete-orphan")


class AppointmentQueue(Base):
    __tablename__ = "appointment_queue"

    id = Column(Integer, primary_key=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), unique=True, nullable=False)
    token = Column(String(30), nullable=False, index=True)
    queue_position = Column(Integer, nullable=False)
    estimated_wait_minutes = Column(Integer, nullable=False)
    queue_status = Column(String(30), default="WAITING", nullable=False)
    patient_checked_in_online = Column(Boolean, default=False, nullable=False)
    patient_checked_in_at = Column(DateTime, nullable=True)
    physical_arrival_verified = Column(Boolean, default=False, nullable=False)
    physical_verified_by_user_id = Column(Integer, nullable=True)
    physical_verified_at = Column(DateTime, nullable=True)
    checked_in_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    appointment = relationship("Appointment", back_populates="queue_entry")


class AppointmentHistory(Base):
    __tablename__ = "appointment_history"

    id = Column(Integer, primary_key=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(30), nullable=False)
    note = Column(Text, nullable=True)
    # Clinical outcomes & prescription
    prescription = Column(Text, nullable=True)
    diagnosis = Column(String(255), nullable=True)
    priority_level = Column(String(30), default="NORMAL", nullable=True)
    consultation_instructions = Column(Text, nullable=True)
    follow_up_date = Column(String(40), nullable=True)
    changed_by_user_id = Column(Integer, nullable=True)
    changed_by_role = Column(String(30), nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class DoctorStatusHistory(Base):
    __tablename__ = "doctor_status_history"

    id = Column(Integer, primary_key=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(30), nullable=False)
    reason = Column(Text, nullable=True)
    recorded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class EmergencyCase(Base):
    __tablename__ = "emergency_cases"

    id = Column(Integer, primary_key=True)
    case_id = Column(String(40), unique=True, nullable=False, index=True)  # e.g., EMG-20261006-0042
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    assigned_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)

    patient_name = Column(String(150), nullable=False)
    patient_phone = Column(String(30), nullable=False)
    patient_symptoms = Column(Text, nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    location_address = Column(String(300), nullable=True)
    
    arrival_status = Column(String(30), default=EmergencyArrivalStatus.INCOMING.value, nullable=False)
    priority = Column(String(30), default=EmergencyPriority.EMERGENCY.value, nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    acknowledged_at = Column(DateTime, nullable=True)
    resolution_notes = Column(Text, nullable=True)
    vital_signs_json = Column(Text, nullable=True)
    medical_history = Column(Text, nullable=True)
    allergies = Column(Text, nullable=True)
    triage_assessment = Column(Text, nullable=True)
    specialist_coordination = Column(Text, nullable=True)
    updated_at = Column(DateTime, nullable=True)
    emergency_category = Column(String(100), nullable=True, index=True)
    relevant_departments_json = Column(Text, nullable=True)
    uploaded_documents_json = Column(Text, nullable=True)
    decline_reason = Column(Text, nullable=True)
    transfer_notes = Column(Text, nullable=True)
    reception_notes = Column(Text, nullable=True)
    escalation_level = Column(Integer, default=0, nullable=True)
    last_notified_at = Column(DateTime, nullable=True)

    patient = relationship("Patient")
    hospital = relationship("Hospital")
    assigned_doctor = relationship("Doctor")


class HelpRequest(Base):
    __tablename__ = "help_requests"

    id = Column(Integer, primary_key=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True, index=True)
    category = Column(String(50), default="GENERAL", nullable=False)  # APPOINTMENT, HOSPITAL, LOCATION, EMERGENCY, GENERAL
    topic = Column(String(100), nullable=False)
    message = Column(Text, nullable=False)
    priority = Column(String(30), default="MEDIUM", nullable=False)
    status = Column(String(30), default="OPEN", nullable=False)  # OPEN, ASSIGNED, IN_PROGRESS, RESOLVED, CLOSED
    assigned_staff = Column(String(100), nullable=True)
    ai_summary = Column(Text, nullable=True)
    ai_conversation = Column(Text, nullable=True)  # JSON formatted chat history
    staff_response = Column(Text, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    patient = relationship("Patient")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    category = Column(String(50), default="SYSTEM", nullable=False)
    is_read = Column(Integer, default=0, nullable=False)
    priority = Column(String(20), default="NORMAL", nullable=True)
    related_entity_type = Column(String(50), nullable=True)
    related_entity_id = Column(Integer, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id = Column(Integer, primary_key=True)
    admin_id = Column(Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True, index=True)
    admin_username = Column(String(100), nullable=True)
    module = Column(String(60), nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(50), nullable=True)
    detail = Column(Text, nullable=True)
    action_status = Column(String(30), default="SUCCESS", nullable=True)
    ip_address = Column(String(60), nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class QueueEventType(str, enum.Enum):
    DOCTOR_STARTED_SESSION = "DOCTOR_STARTED_SESSION"
    PATIENT_CHECKED_IN = "PATIENT_CHECKED_IN"
    PATIENT_CALLED = "PATIENT_CALLED"
    CONSULTATION_STARTED = "CONSULTATION_STARTED"
    CONSULTATION_COMPLETED = "CONSULTATION_COMPLETED"
    PATIENT_CANCELLED = "PATIENT_CANCELLED"
    PATIENT_NO_SHOW = "PATIENT_NO_SHOW"
    EMERGENCY_ADDED = "EMERGENCY_ADDED"
    EMERGENCY_PRIORITIZED = "EMERGENCY_PRIORITIZED"
    EMERGENCY_COMPLETED = "EMERGENCY_COMPLETED"
    DOCTOR_DELAY_RECORDED = "DOCTOR_DELAY_RECORDED"
    DOCTOR_BREAK_STARTED = "DOCTOR_BREAK_STARTED"
    DOCTOR_BREAK_ENDED = "DOCTOR_BREAK_ENDED"
    SCHEDULE_UPDATED = "SCHEDULE_UPDATED"


class QueueEvent(Base):
    __tablename__ = "queue_events"

    id = Column(Integer, primary_key=True)
    event_type = Column(String(50), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=True, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    queue_position = Column(Integer, nullable=True)
    payload_json = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)


class WaitingTimePrediction(Base):
    __tablename__ = "waiting_time_predictions"

    id = Column(Integer, primary_key=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=True, index=True)
    predicted_wait_minutes = Column(Float, nullable=False)
    predicted_consultation_start = Column(DateTime, nullable=True)
    expected_preceding_completion = Column(DateTime, nullable=True)
    model_type = Column(String(50), default="HYBRID_ENSEMBLE", nullable=False)
    model_version = Column(String(50), default="v1.0", nullable=False)
    confidence_interval_low = Column(Float, nullable=True)
    confidence_interval_high = Column(Float, nullable=True)
    queue_state_snapshot_json = Column(Text, nullable=True)
    top_factors_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)


class WaitingTimeActual(Base):
    __tablename__ = "waiting_time_actuals"

    id = Column(Integer, primary_key=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_time = Column(DateTime, nullable=False)
    actual_consultation_start = Column(DateTime, nullable=False)
    actual_consultation_end = Column(DateTime, nullable=True)
    actual_wait_minutes = Column(Float, nullable=False)
    actual_consultation_duration = Column(Float, nullable=True)
    prediction_id = Column(Integer, ForeignKey("waiting_time_predictions.id", ondelete="SET NULL"), nullable=True)
    prediction_error = Column(Float, nullable=True)  # actual - predicted

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class MLModelRegistry(Base):
    __tablename__ = "ml_model_registry"

    id = Column(Integer, primary_key=True)
    model_name = Column(String(80), nullable=False, index=True)
    model_type = Column(String(50), nullable=False)  # LINEAR_REGRESSION, RANDOM_FOREST, GRADIENT_BOOSTING, LSTM, GRU
    version = Column(String(30), nullable=False)
    mae = Column(Float, nullable=False)
    rmse = Column(Float, nullable=False)
    r2 = Column(Float, nullable=False)
    training_samples = Column(Integer, nullable=False)
    features_list_json = Column(Text, nullable=True)
    metrics_by_department_json = Column(Text, nullable=True)
    is_active = Column(Boolean, default=False, nullable=False)
    artifact_path = Column(String(255), nullable=True)
    trained_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class LLMInteraction(Base):
    __tablename__ = "llm_interactions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    request_type = Column(String(50), nullable=False)  # INTENT_PARSING, WAITING_TIME_EXPLANATION, SAFETY_TRIAGE
    prompt_text = Column(Text, nullable=False)
    grounded_facts_json = Column(Text, nullable=True)
    raw_response_text = Column(Text, nullable=False)
    parsed_intent_json = Column(Text, nullable=True)
    tokens_used = Column(Integer, default=0, nullable=False)
    latency_ms = Column(Float, default=0.0, nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

