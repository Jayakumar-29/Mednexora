from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    mobile_number: Optional[str] = None
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class PatientOut(BaseModel):
    id: int
    user_id: int
    username: str
    mobile_number: Optional[str] = None
    full_name: Optional[str] = None
    age: Optional[int] = None
    area: Optional[str] = None
    blood_group: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    photo_url: Optional[str] = None
    preferred_language: Optional[str] = "en"
    allergies: Optional[str] = None
    chronic_conditions: Optional[str] = None
    past_surgeries: Optional[str] = None
    notification_prefs: Optional[dict] = None
    privacy_prefs: Optional[dict] = None
    consent_ai_history: bool = False
    consent_share_reports: bool = True

    class Config:
        from_attributes = True


class PatientUpdate(BaseModel):
    full_name: Optional[str] = None
    age: Optional[int] = None
    area: Optional[str] = None
    blood_group: Optional[str] = None
    mobile_number: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    photo_url: Optional[str] = None
    preferred_language: Optional[str] = None
    allergies: Optional[str] = None
    chronic_conditions: Optional[str] = None
    past_surgeries: Optional[str] = None
    notification_prefs: Optional[dict] = None
    privacy_prefs: Optional[dict] = None
    consent_ai_history: Optional[bool] = None
    consent_share_reports: Optional[bool] = None


class DoctorOut(BaseModel):
    id: int
    user_id: int
    username: str
    doctor_id: str
    full_name: str
    specialization: str
    hospital_id: Optional[int] = None
    hospital_name: Optional[str] = None

    class Config:
        from_attributes = True


class AdminOut(BaseModel):
    id: int
    user_id: int
    username: str
    created_at: datetime

    class Config:
        from_attributes = True


class AdminDoctorCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=10, max_length=128)
    doctor_id: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=2, max_length=150)
    specialization: str = Field(min_length=2, max_length=150)
    hospital_id: int
    mobile_number: Optional[str] = Field(None, max_length=20)


class AdminDoctorUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    specialization: Optional[str] = Field(None, min_length=2, max_length=150)
    hospital_id: Optional[int] = None
    is_active: Optional[bool] = None
