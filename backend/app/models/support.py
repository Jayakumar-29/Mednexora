from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, ForeignKey, Text, DateTime, Float
from sqlalchemy.orm import relationship
from app.database.session import Base


class HospitalFacility(Base):
    __tablename__ = "hospital_facilities"
    id = Column(Integer, primary_key=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    hospital = relationship("Hospital", back_populates="facilities")


class HospitalFeedback(Base):
    __tablename__ = "hospital_feedback"
    id = Column(Integer, primary_key=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True)
    rating = Column(Integer, nullable=False)
    wait_time_rating = Column(Integer, default=5, nullable=True)
    category = Column(String(50), default="GENERAL", nullable=True)
    comment = Column(Text, nullable=True)
    sentiment = Column(String(30), default="POSITIVE", nullable=True)
    sentiment_score = Column(Float, nullable=True)
    sentiment_summary = Column(Text, nullable=True)
    aspect_tags = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    hospital = relationship("Hospital", back_populates="feedback")
    patient = relationship("Patient")
    doctor = relationship("Doctor")
    appointment = relationship("Appointment")
