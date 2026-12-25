"""
Additive SQLAlchemy models exclusively supporting the 12-module Doctors Portal
(EHR clinical records, holiday management, and security/session audit logs).
"""
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, ForeignKey, Text, DateTime, Date, Boolean
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class PatientClinicalRecord(Base):
    __tablename__ = "patient_clinical_records"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True)
    # MEDICAL_HISTORY | ALLERGY | VITAL_SIGNS | LAB_REPORT | DOCUMENT | CONSULTATION_NOTE | FOLLOW_UP
    record_type = Column(String(40), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=True)
    data_json = Column(Text, nullable=True)
    is_critical = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    patient = relationship("Patient")
    doctor = relationship("Doctor")
    appointment = relationship("Appointment")


class DoctorHoliday(Base):
    __tablename__ = "doctor_holidays"

    id = Column(Integer, primary_key=True, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    holiday_date = Column(Date, nullable=False, index=True)
    title = Column(String(160), nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    doctor = relationship("Doctor")
    hospital = relationship("Hospital")


class DoctorSessionLog(Base):
    __tablename__ = "doctor_session_logs"

    id = Column(Integer, primary_key=True, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event = Column(String(60), nullable=False, index=True)
    detail = Column(Text, nullable=True)
    client_info = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    doctor = relationship("Doctor")
    user = relationship("User")
