from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database.session import Base


class ReceptionistSessionLog(Base):
    __tablename__ = "receptionist_session_logs"

    id = Column(Integer, primary_key=True, index=True)
    receptionist_id = Column(Integer, ForeignKey("receptionists.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(80), nullable=False, index=True)
    entity_type = Column(String(60), nullable=True)
    entity_id = Column(String(60), nullable=True)
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)


class UrgentAppointmentRequest(Base):
    __tablename__ = "urgent_appointment_requests"

    id = Column(Integer, primary_key=True, index=True)
    request_code = Column(String(40), unique=True, nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True, index=True)
    department = Column(String(150), nullable=False)
    reason = Column(Text, nullable=False)
    approval_status = Column(String(40), default="PENDING_APPROVAL", nullable=False, index=True)  # PENDING_APPROVAL, APPROVED, REJECTED, DIRECTED_TO_EMERGENCY
    requested_slot_id = Column(Integer, ForeignKey("appointment_slots.id", ondelete="SET NULL"), nullable=True)
    assigned_appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True)
    requested_by_receptionist_id = Column(Integer, ForeignKey("receptionists.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    review_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    reviewed_at = Column(DateTime, nullable=True)

    patient = relationship("Patient")
    hospital = relationship("Hospital")
    doctor = relationship("Doctor", foreign_keys=[doctor_id])
    reviewed_by_doctor = relationship("Doctor", foreign_keys=[reviewed_by_doctor_id])
    assigned_appointment = relationship("Appointment")


class EmergencyStatusHistory(Base):
    __tablename__ = "emergency_status_history"

    id = Column(Integer, primary_key=True, index=True)
    emergency_case_id = Column(Integer, ForeignKey("emergency_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(40), nullable=False)
    previous_status = Column(String(40), nullable=True)
    changed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    changed_by_role = Column(String(30), default="system", nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)


class EmergencyNotificationLog(Base):
    __tablename__ = "emergency_notification_logs"

    id = Column(Integer, primary_key=True, index=True)
    emergency_case_id = Column(Integer, ForeignKey("emergency_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recipient_role = Column(String(30), nullable=False)
    channel = Column(String(30), default="IN_APP", nullable=False)
    status = Column(String(30), default="SENT", nullable=False)  # SENT, ACKNOWLEDGED, ESCALATED, FAILED
    attempt_count = Column(Integer, default=1, nullable=False)
    escalated = Column(Boolean, default=False, nullable=False)
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
