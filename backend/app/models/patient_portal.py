"""
Additive SQLAlchemy models supporting the MedNexora Patient Portal modules:
1. AI Personal Health Assistant (AIConversation, AIMessage)
2. AI Medical Report Analyzer (MedicalReport, ReportAnalysis)
3. Online & Offline Appointment Payment System (PaymentTransaction, PaymentReceipt, RefundRecord)
"""
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class MedicalReport(Base):
    __tablename__ = "medical_reports"

    id = Column(Integer, primary_key=True, index=True)
    report_code = Column(String(40), unique=True, index=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    category = Column(String(80), default="Blood Test", nullable=False, index=True)
    report_date = Column(String(30), nullable=True)
    file_name = Column(String(255), nullable=False)
    file_mime = Column(String(100), nullable=False)
    file_size = Column(Integer, default=0, nullable=False)
    # Preserved original uploaded report payload (base64 data without altering bytes)
    file_data_b64 = Column(Text, nullable=False)
    raw_ocr_text = Column(Text, nullable=True)
    # UPLOADED | ANALYZED | EXTRACTION_LIMITED | DELETED
    status = Column(String(40), default="UPLOADED", nullable=False, index=True)
    is_deleted = Column(Boolean, default=False, nullable=False)
    shared_with_doctor_ids_json = Column(Text, nullable=True)
    attached_appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    patient = relationship("Patient")
    analyses = relationship("ReportAnalysis", back_populates="report", cascade="all, delete-orphan")


class ReportAnalysis(Base):
    __tablename__ = "report_analyses"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("medical_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    extracted_patient_name = Column(String(150), nullable=True)
    extracted_report_date = Column(String(40), nullable=True)
    lab_name = Column(String(200), nullable=True)
    # JSON list of {test_name, measured_value, unit, reference_low, reference_high, reference_text, classification, explanation, limitation}
    parameters_json = Column(Text, nullable=False)
    abnormal_count = Column(Integer, default=0, nullable=False)
    summary_text = Column(Text, nullable=False)
    observations_json = Column(Text, nullable=True)
    questions_for_doctor_json = Column(Text, nullable=True)
    follow_up_recommendation = Column(Text, nullable=True)
    ai_provider = Column(String(80), default="mednexora_report_parser", nullable=False)
    doctor_verified = Column(Boolean, default=False, nullable=False)
    verified_by_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    verified_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    report = relationship("MedicalReport", back_populates="analyses")
    patient = relationship("Patient")


class AIConversation(Base):
    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), default="Health Consultation Chat", nullable=False)
    language = Column(String(20), default="en", nullable=False)
    use_patient_context = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    patient = relationship("Patient")
    messages = relationship("AIMessage", back_populates="conversation", cascade="all, delete-orphan", order_by="AIMessage.id.asc()")


class AIMessage(Base):
    __tablename__ = "ai_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    language = Column(String(20), default="en", nullable=False)
    suggested_department = Column(String(120), nullable=True)
    suggested_actions_json = Column(Text, nullable=True)
    recommended_hospitals_json = Column(Text, nullable=True)
    citations_json = Column(Text, nullable=True)
    is_emergency = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    conversation = relationship("AIConversation", back_populates="messages")


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    id = Column(Integer, primary_key=True, index=True)
    order_code = Column(String(60), unique=True, index=True, nullable=False)
    gateway = Column(String(40), default="RAZORPAY", nullable=False)
    gateway_order_id = Column(String(120), unique=True, index=True, nullable=True)
    gateway_payment_id = Column(String(120), unique=True, index=True, nullable=True)
    gateway_signature = Column(String(255), nullable=True)

    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True, index=True)
    slot_id = Column(Integer, ForeignKey("appointment_slots.id", ondelete="SET NULL"), nullable=True, index=True)

    # ONLINE | PAY_AT_HOSPITAL
    payment_mode = Column(String(30), default="ONLINE", nullable=False, index=True)
    # UPI | CARD | NETBANKING | CASH_AT_HOSPITAL | UNSELECTED
    payment_method = Column(String(50), default="UNSELECTED", nullable=False)

    consultation_fee = Column(Float, default=0.0, nullable=False)
    service_charge = Column(Float, default=0.0, nullable=False)
    tax_amount = Column(Float, default=0.0, nullable=False)
    discount_amount = Column(Float, default=0.0, nullable=False)
    total_amount = Column(Float, default=0.0, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)

    # CREATED | PENDING | PROCESSING | SUCCESSFUL | FAILED | CANCELLED | REFUNDED | PARTIALLY_REFUNDED
    status = Column(String(30), default="CREATED", nullable=False, index=True)
    failure_reason = Column(Text, nullable=True)
    verified_at = Column(DateTime, nullable=True)
    verified_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    webhook_last_event = Column(String(80), nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    patient = relationship("Patient")
    hospital = relationship("Hospital")
    doctor = relationship("Doctor")
    appointment = relationship("Appointment")


class PaymentReceipt(Base):
    __tablename__ = "payment_receipts"

    id = Column(Integer, primary_key=True, index=True)
    receipt_number = Column(String(60), unique=True, index=True, nullable=False)
    transaction_id = Column(Integer, ForeignKey("payment_transactions.id", ondelete="CASCADE"), unique=True, nullable=False)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    receipt_payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    transaction = relationship("PaymentTransaction")


class RefundRecord(Base):
    __tablename__ = "refund_records"

    id = Column(Integer, primary_key=True, index=True)
    refund_code = Column(String(60), unique=True, index=True, nullable=False)
    transaction_id = Column(Integer, ForeignKey("payment_transactions.id", ondelete="CASCADE"), nullable=False, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_amount = Column(Float, default=0.0, nullable=False)
    refunded_amount = Column(Float, default=0.0, nullable=False)
    # ELIGIBLE_FULL | ELIGIBLE_PARTIAL | NOT_ELIGIBLE | OFFLINE_NOT_PAID
    eligibility_status = Column(String(40), nullable=False)
    # REQUESTED | PROCESSING | REFUNDED | PARTIALLY_REFUNDED | REJECTED | GATEWAY_REQUIRED
    status = Column(String(30), default="REQUESTED", nullable=False, index=True)
    reason = Column(Text, nullable=True)
    gateway_refund_id = Column(String(120), nullable=True)
    processed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    transaction = relationship("PaymentTransaction")
