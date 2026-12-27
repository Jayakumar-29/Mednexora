from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.security import create_access_token
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import (
    LoginRequest, TokenResponse,
    SendOtpRequest, SendOtpResponse,
    VerifyOtpRequest, VerifyOtpResponse,
    RegisterPatientRequest
)
from app.schemas.user import UserOut
from app.services.auth_service import AuthService
from app.services.otp_service import OtpService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/send-otp", response_model=SendOtpResponse)
def send_otp(req: SendOtpRequest, db: Session = Depends(get_db)):
    """
    Step 1 of Patient Registration:
    Request a 6-digit verification code sent to the mobile number.
    In development, the generated code is returned in the response for convenience.
    """
    success, message, _dev_otp = OtpService.send_otp(db, req.mobile_number)
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)

    return SendOtpResponse(
        message=message,
        mobile_number=OtpService.normalize_mobile(req.mobile_number),
        expires_in_minutes=10,
        # OTP values are never returned to a browser, including local development.
        dev_otp=None
    )


@router.post("/verify-otp", response_model=VerifyOtpResponse)
def verify_otp(req: VerifyOtpRequest, db: Session = Depends(get_db)):
    """
    Step 2 of Patient Registration:
    Validates the 6-digit OTP code against the database record.
    """
    success, message = OtpService.verify_otp(db, req.mobile_number, req.otp)
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)

    return VerifyOtpResponse(verified=True, message=message)


@router.post("/register", response_model=TokenResponse)
def register(req: RegisterPatientRequest, db: Session = Depends(get_db)):
    """
    Patient Registration:
    Creates a new Patient account with username, mobile number, and password.
    Immediately issues a JWT token.
    """

    user, error = AuthService.register_patient(db, req)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)

    # Issue token
    access_token = create_access_token(subject=user.id, role=user.role)
    full_name = user.patient_profile.full_name if user.patient_profile else user.username

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role=user.role,
        username=user.username,
        user_id=user.id,
        full_name=full_name,
        is_location_set=False
    )


STAFF_ROLES = {UserRole.DOCTOR.value, UserRole.ADMIN.value, UserRole.RECEPTIONIST.value}


def _build_token_response(db: Session, user: User) -> TokenResponse:
    """Issues a role-scoped JWT and profile metadata for the authenticated user."""
    access_token = create_access_token(subject=user.id, role=user.role)
    full_name = user.username
    is_location_set = False
    hospital_id = None
    hospital_name = None
    receptionist_id = None

    if user.role == UserRole.PATIENT.value and user.patient_profile:
        full_name = user.patient_profile.full_name or user.username
        is_location_set = bool(user.patient_profile.location or user.patient_profile.latitude)
    elif user.role == UserRole.DOCTOR.value and user.doctor_profile:
        full_name = f"Dr. {user.doctor_profile.full_name}"
        is_location_set = True
        hospital_id = user.doctor_profile.hospital_id
        hospital_name = user.doctor_profile.hospital.name if user.doctor_profile.hospital else None
    elif user.role == UserRole.RECEPTIONIST.value and user.receptionist_profile:
        rec = user.receptionist_profile
        if not rec.active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Receptionist account is deactivated. Contact your hospital administrator.",
            )
        from datetime import datetime, timezone
        rec.last_login_at = datetime.now(timezone.utc)
        db.commit()
        full_name = rec.full_name
        is_location_set = True
        hospital_id = rec.hospital_id
        hospital_name = rec.hospital.name if rec.hospital else None
        receptionist_id = rec.receptionist_id
    elif user.role == UserRole.ADMIN.value:
        full_name = f"Admin ({user.username})"
        is_location_set = True

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        role=user.role,
        username=user.username,
        user_id=user.id,
        full_name=full_name,
        is_location_set=is_location_set,
        hospital_id=hospital_id,
        hospital_name=hospital_name,
        receptionist_id=receptionist_id,
    )


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    """
    Standard Authentication Endpoint (Patient portal & backward-compatible callers).
    """
    user, error = AuthService.authenticate_user(db, req.username, req.password, req.role)
    if error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error,
            headers={"WWW-Authenticate": "Bearer"}
        )
    return _build_token_response(db, user)


@router.post("/hospital/login", response_model=TokenResponse)
def hospital_staff_login(req: LoginRequest, db: Session = Depends(get_db)):
    """
    Unified Hospital Staff Authentication Endpoint (`/hospital/login`).
    Strictly authorizes Doctor, Admin, and Receptionist accounts via role-based access
    and returns their verified role so the frontend routes directly to the right portal.
    """
    user, error = AuthService.authenticate_user(db, req.username, req.password, role=None)
    if error or user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error or "Invalid staff credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.role not in STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Patient accounts cannot access the Hospital Staff Portal. Please sign in at /login.",
        )

    return _build_token_response(db, user)


@router.post("/logout")
def logout():
    """Client-side token disposal confirmation."""
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserOut)
def get_authenticated_user_profile(current_user: User = Depends(get_current_user)):
    """Get the currently logged in user account info."""
    return current_user


from pydantic import BaseModel, Field as PydanticField
from app.core.security import hash_password, verify_password


class ChangePasswordRequest(BaseModel):
    current_password: str = PydanticField(..., min_length=1)
    new_password: str = PydanticField(..., min_length=8, max_length=128)


class ResetPasswordRequest(BaseModel):
    mobile_number: str = PydanticField(..., min_length=8, max_length=20)
    otp: str = PydanticField(..., min_length=4, max_length=10)
    new_password: str = PydanticField(..., min_length=8, max_length=128)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change password for the currently signed-in account."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"success": True, "message": "Password updated successfully."}


@router.post("/reset-password")
def reset_password_via_otp(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    """Reset forgotten password after validating mobile OTP."""
    verified, msg = OtpService.verify_otp(db, payload.mobile_number, payload.otp)
    if not verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    norm_mobile = OtpService.normalize_mobile(payload.mobile_number)
    digits = "".join(c for c in norm_mobile if c.isdigit())[-10:]
    user = db.query(User).filter(User.mobile_number.contains(digits)).first() if digits else None
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No account registered with this mobile number.")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"success": True, "message": "Password has been reset successfully. You can now sign in."}
