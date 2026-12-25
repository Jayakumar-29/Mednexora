"""
Additive SQLAlchemy models exclusively supporting the 16-module Admin Portal
(Hospital verification documents, platform system settings, broadcast announcements,
and multi-role complaints management).
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, ForeignKey, Text, DateTime, Date
from sqlalchemy.orm import relationship
from app.database.session import Base


class HospitalVerificationDocument(Base):
    __tablename__ = "hospital_verification_documents"

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    document_type = Column(String(120), nullable=False)
    license_number = Column(String(120), nullable=True)
    issuer = Column(String(160), nullable=True)
    issued_date = Column(Date, nullable=True)
    expiry_date = Column(Date, nullable=True, index=True)
    # PENDING | VERIFIED | REJECTED | RESUBMIT_REQUIRED | EXPIRED
    status = Column(String(30), default="PENDING", nullable=False, index=True)
    document_url = Column(String(500), nullable=True)
    reviewer_note = Column(Text, nullable=True)
    reviewed_by_admin_id = Column(Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    hospital = relationship("Hospital")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    category = Column(String(50), default="PLATFORM", nullable=False)
    value_json = Column(Text, nullable=False)
    updated_by_admin_id = Column(Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class NotificationAnnouncement(Base):
    __tablename__ = "notification_announcements"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    # ALL | HOSPITALS | DOCTORS | PATIENTS
    target_scope = Column(String(40), default="ALL", nullable=False, index=True)
    target_hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    channel = Column(String(40), default="IN_APP", nullable=False)
    template_key = Column(String(80), nullable=True)
    recipient_count = Column(Integer, default=0, nullable=False)
    delivered_count = Column(Integer, default=0, nullable=False)
    failed_count = Column(Integer, default=0, nullable=False)
    status = Column(String(30), default="SENT", nullable=False)
    created_by_admin_id = Column(Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)


class ComplaintRecord(Base):
    __tablename__ = "complaint_records"

    id = Column(Integer, primary_key=True, index=True)
    source_role = Column(String(30), default="PATIENT", nullable=False, index=True)  # PATIENT | DOCTOR | HOSPITAL
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True)
    category = Column(String(60), default="SERVICE", nullable=False)
    subject = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    priority = Column(String(20), default="MEDIUM", nullable=False)
    status = Column(String(30), default="OPEN", nullable=False, index=True)
    assigned_staff = Column(String(120), nullable=True)
    resolution_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    hospital = relationship("Hospital")
