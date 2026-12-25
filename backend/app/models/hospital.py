import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, Boolean
)
from sqlalchemy.orm import relationship
from app.database.session import Base


class ImageType(str, enum.Enum):
    EXTERIOR = "EXTERIOR"
    INTERIOR = "INTERIOR"
    RECEPTION = "RECEPTION"
    EMERGENCY = "EMERGENCY"
    WARD = "WARD"
    ICU = "ICU"
    LABORATORY = "LABORATORY"
    FACILITY = "FACILITY"
    OTHER = "OTHER"


class VerificationStatus(str, enum.Enum):
    PRELIMINARY = "PRELIMINARY"
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"


class Hospital(Base):
    __tablename__ = "hospitals"

    id = Column(Integer, primary_key=True, index=True)
    hospital_code = Column(String(50), unique=True, index=True, nullable=True)
    name = Column(String(200), nullable=False, index=True)
    hospital_type = Column(String(100), default="Multispeciality Hospital", nullable=False)
    ownership_category = Column(String(100), nullable=True)
    specializations_text = Column(Text, nullable=True)
    description = Column(Text, nullable=True)
    logo_url = Column(String(500), nullable=True)
    image_url = Column(String(500), nullable=True)

    # Address & Location
    address = Column(String(300), nullable=False)
    area = Column(String(150), nullable=True)
    city = Column(String(100), nullable=False, default="Coimbatore", index=True)
    district = Column(String(100), nullable=True, default="Coimbatore")
    state = Column(String(100), nullable=False, default="Tamil Nadu")
    country = Column(String(100), nullable=False, default="India")
    postal_code = Column(String(20), nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    external_place_id = Column(String(150), nullable=True, index=True)
    website = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=False)
    emergency_phone = Column(String(50), nullable=True)
    google_maps_url = Column(String(500), nullable=True)

    # Operational Information
    is_open = Column(Boolean, default=True, nullable=False)
    working_hours = Column(String(100), default="24 Hours Open", nullable=False)
    emergency_available = Column(Boolean, default=True, nullable=False)
    is_24x7 = Column(Boolean, default=True, nullable=False)
    pharmacy_available = Column(Boolean, default=True, nullable=False)
    laboratory_available = Column(Boolean, default=True, nullable=False)
    ambulance_available = Column(Boolean, default=True, nullable=False)
    icu_available = Column(Boolean, default=True, nullable=False)
    blood_bank_available = Column(Boolean, default=True, nullable=False)
    diagnostic_facilities = Column(Boolean, default=True, nullable=False)
    parking_available = Column(Boolean, default=True, nullable=False)
    accessibility_facilities = Column(Boolean, default=True, nullable=False)
    total_beds = Column(Integer, default=150)

    # Rating Separation (Layer 1 External vs Layer 2 MedNexora)
    external_rating = Column(Float, default=4.5, nullable=False)
    external_rating_count = Column(Integer, default=1250, nullable=False)
    mednexora_rating = Column(Float, default=4.7, nullable=False)
    mednexora_rating_count = Column(Integer, default=180, nullable=False)
    rating = Column(Float, default=4.6, nullable=False)  # Legacy compatibility

    # Verification (MedNexora Layer 2)
    verified_by_mednexora = Column(Boolean, default=True, nullable=False)
    verification_status = Column(String(30), default=VerificationStatus.VERIFIED.value, nullable=False)
    verification_note = Column(String(255), nullable=True)
    # Listing and booking are controlled separately from public discovery.
    # A suspended/excluded partner may remain a real external place, but never
    # receives MedNexora appointments.
    approved_for_listing = Column(Boolean, default=True, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    verified_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=True)
    verified_by_admin = Column(String(100), default="MedNexora Health Board", nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    images = relationship("HospitalImage", back_populates="hospital", cascade="all, delete-orphan", order_by="HospitalImage.display_order")
    departments = relationship("Department", back_populates="hospital", cascade="all, delete-orphan")
    treatments = relationship("Treatment", back_populates="hospital", cascade="all, delete-orphan")
    health_issues = relationship("HospitalHealthIssue", back_populates="hospital", cascade="all, delete-orphan")
    doctors = relationship("Doctor", back_populates="hospital")
    facilities = relationship("HospitalFacility", back_populates="hospital", cascade="all, delete-orphan")
    feedback = relationship("HospitalFeedback", back_populates="hospital", cascade="all, delete-orphan")


class HospitalImage(Base):
    __tablename__ = "hospital_images"

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    image_url = Column(String(500), nullable=False)
    image_type = Column(String(50), default=ImageType.EXTERIOR.value, nullable=False)
    caption = Column(String(200), nullable=True)
    display_order = Column(Integer, default=0, nullable=False)
    source = Column(String(100), default="MedNexora Verified", nullable=False)

    hospital = relationship("Hospital", back_populates="images")


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False, index=True)
    description = Column(Text, nullable=True)
    specialty_category = Column(String(100), nullable=True)
    available = Column(Boolean, default=True, nullable=False)
    emergency_available = Column(Boolean, default=True, nullable=False)
    verified_by_admin = Column(Boolean, default=True, nullable=False)

    hospital = relationship("Hospital", back_populates="departments")
    treatments = relationship("Treatment", back_populates="department", cascade="all, delete-orphan")


class Treatment(Base):
    __tablename__ = "treatments"

    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    treatment_name = Column(String(200), nullable=False, index=True)
    description = Column(Text, nullable=True)
    treatment_category = Column(String(100), default="Consultation & Procedure", nullable=False)
    emergency_supported = Column(Boolean, default=False, nullable=False)
    appointment_required = Column(Boolean, default=True, nullable=False)
    available = Column(Boolean, default=True, nullable=False)
    estimated_cost = Column(String(100), nullable=True)

    department = relationship("Department", back_populates="treatments")
    hospital = relationship("Hospital", back_populates="treatments")


class HospitalHealthIssue(Base):
    __tablename__ = "hospital_health_issues"

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    issue_no = Column(Integer, nullable=False, index=True)
    category = Column(String(120), nullable=False, index=True)
    health_issue = Column(String(200), nullable=False, index=True)
    department_name = Column(String(150), nullable=False, index=True)
    treatment_provided = Column(Text, nullable=False)
    initial_care = Column(Text, nullable=True)
    urgency = Column(String(60), default="Depends on severity", nullable=False)

    hospital = relationship("Hospital", back_populates="health_issues")
