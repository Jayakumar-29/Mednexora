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


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    """
    Unified Authentication Endpoint:
    Supports Patients, Doctors (via Doctor ID or username), and Administrators.
    """
    user, error = AuthService.authenticate_user(db, req.username, req.password, req.role)
    if error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error,
            headers={"WWW-Authenticate": "Bearer"}
        )

    # Create token
    access_token = create_access_token(subject=user.id, role=user.role)

    # Determine display name and location status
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


@router.post("/logout")
def logout():
    """Client-side token disposal confirmation."""
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserOut)
def get_authenticated_user_profile(current_user: User = Depends(get_current_user)):
    """Get the currently logged in user account info."""
    return current_user
