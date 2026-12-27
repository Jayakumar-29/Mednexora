import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Enum as SQLEnum, Float, Text
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class UserRole(str, enum.Enum):
    PATIENT = "patient"
    DOCTOR = "doctor"
    ADMIN = "admin"
    RECEPTIONIST = "receptionist"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default=UserRole.PATIENT.value, nullable=False, index=True)
    mobile_number = Column(String(20), unique=True, index=True, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    patient_profile = relationship("Patient", back_populates="user", uselist=False, cascade="all, delete-orphan")
    doctor_profile = relationship("Doctor", back_populates="user", uselist=False, cascade="all, delete-orphan")
    admin_profile = relationship("Admin", back_populates="user", uselist=False, cascade="all, delete-orphan")
    receptionist_profile = relationship("Receptionist", back_populates="user", uselist=False, cascade="all, delete-orphan")
    notifications = relationship("Notification", cascade="all, delete-orphan")


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = Column(String(150), nullable=True)
    age = Column(Integer, nullable=True)
    area = Column(String(150), nullable=True)
    blood_group = Column(String(10), nullable=True)
    date_of_birth = Column(String(30), nullable=True)
    gender = Column(String(20), nullable=True)
    location = Column(String(255), nullable=True)  # Formatted city/address or lat,lng
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    # Extended Patient Portal profile, clinical summary & privacy consent fields
    emergency_contact_name = Column(String(150), nullable=True)
    emergency_contact_phone = Column(String(30), nullable=True)
    photo_url = Column(Text, nullable=True)
    preferred_language = Column(String(20), default="en", nullable=True)
    allergies = Column(Text, nullable=True)
    chronic_conditions = Column(Text, nullable=True)
    past_surgeries = Column(Text, nullable=True)
    notification_prefs_json = Column(Text, nullable=True)
    privacy_prefs_json = Column(Text, nullable=True)
    consent_ai_history = Column(Boolean, default=False, nullable=False)
    consent_share_reports = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="patient_profile")
    location_records = relationship("PatientLocation", back_populates="patient", cascade="all, delete-orphan")


class PatientLocation(Base):
    __tablename__ = "patient_locations"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    accuracy = Column(Float, nullable=True)
    captured_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    address = Column(String(255), nullable=True)
    patient = relationship("Patient", back_populates="location_records")


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    doctor_id = Column(String(50), unique=True, index=True, nullable=False)  # Professional license/emp ID
    full_name = Column(String(150), nullable=False)
    specialization = Column(String(150), nullable=False)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    approved_for_booking = Column(Boolean, default=True, nullable=False)
    verification_status = Column(String(30), default="VERIFIED", nullable=True)
    verification_note = Column(String(255), nullable=True)
    # Extended Doctor Profile & Settings metadata
    qualification = Column(String(200), nullable=True)
    experience_years = Column(Integer, nullable=True)
    registration_number = Column(String(100), nullable=True)
    department = Column(String(150), nullable=True)
    consultation_fee = Column(Float, nullable=True)
    email = Column(String(150), nullable=True)
    languages = Column(String(255), nullable=True)
    bio = Column(Text, nullable=True)
    photo_url = Column(Text, nullable=True)
    available_hours_summary = Column(String(200), nullable=True)
    max_patients_per_slot = Column(Integer, default=1, nullable=True)
    two_factor_enabled = Column(Boolean, default=False, nullable=False)
    notification_prefs_json = Column(Text, nullable=True)
    privacy_prefs_json = Column(Text, nullable=True)
    display_prefs_json = Column(Text, nullable=True)
    ai_prefs_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="doctor_profile")
    hospital = relationship("Hospital", back_populates="doctors")


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    access_level = Column(String(50), default="SUPER_ADMIN", nullable=False)
    permissions = Column(Text, nullable=True)  # JSON list of accessible permission keys
    allowed_cities = Column(Text, nullable=True)  # JSON list of city names or ["ALL"]
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="admin_profile")


class Receptionist(Base):
    __tablename__ = "receptionists"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    receptionist_id = Column(String(50), unique=True, index=True, nullable=False)  # e.g., REC1001
    full_name = Column(String(150), nullable=False)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    department = Column(String(150), nullable=True, default="Front Desk & Admissions")
    shift = Column(String(60), nullable=True, default="Day Shift (08:00 - 16:00)")
    counter_number = Column(String(40), nullable=True, default="Counter 1")
    permissions = Column(Text, nullable=True)  # JSON list of receptionist permissions
    active = Column(Boolean, default=True, nullable=False)
    email = Column(String(150), nullable=True)
    notification_prefs_json = Column(Text, nullable=True)
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="receptionist_profile")
    hospital = relationship("Hospital")
