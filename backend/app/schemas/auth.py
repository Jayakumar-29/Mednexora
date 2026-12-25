from typing import Optional
from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(..., description="Username or Doctor ID / Admin ID")
    password: str = Field(..., min_length=4)
    role: Optional[str] = Field(None, description="Optional role selector: patient, doctor, or admin")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str
    user_id: int
    full_name: Optional[str] = None
    is_location_set: bool = False
    hospital_id: Optional[int] = None
    hospital_name: Optional[str] = None
    receptionist_id: Optional[str] = None


class SendOtpRequest(BaseModel):
    mobile_number: str = Field(..., min_length=10, max_length=15, description="Mobile number with or without country code")

    @field_validator("mobile_number")
    def clean_mobile(cls, v: str) -> str:
        cleaned = "".join(ch for ch in v if ch.isdigit() or ch == "+")
        if len(cleaned) < 10:
            raise ValueError("Mobile number must be at least 10 digits")
        return cleaned


class SendOtpResponse(BaseModel):
    message: str
    mobile_number: str
    expires_in_minutes: int
    dev_otp: Optional[str] = None  # Returned during development to ease testing without real SMS gateway


class VerifyOtpRequest(BaseModel):
    mobile_number: str
    otp: str = Field(..., min_length=4, max_length=8)


class VerifyOtpResponse(BaseModel):
    verified: bool
    message: str


class RegisterPatientRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    mobile_number: str = Field(..., min_length=10, max_length=15)
    password: str = Field(..., min_length=6, max_length=100)
    confirm_password: str = Field(..., min_length=6, max_length=100)
    full_name: Optional[str] = None

    @field_validator("confirm_password")
    def passwords_match(cls, v: str, info) -> str:
        if "password" in info.data and v != info.data["password"]:
            raise ValueError("Passwords do not match")
        return v

