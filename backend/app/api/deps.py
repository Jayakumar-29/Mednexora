from typing import Generator, Optional
from fastapi import Depends, HTTPException, status, Header
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.user import User, Patient, Doctor, Admin, Receptionist, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> User:
    """Extract and validate JWT token to retrieve authenticated user."""
    # Support both Bearer token from oauth2_scheme or direct Authorization header
    token_str = token
    if not token_str and authorization and authorization.startswith("Bearer "):
        token_str = authorization.split(" ")[1]

    if not token_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token is missing. Please login.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token_str)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token. Please login again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Authenticated user no longer exists.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    return user


def get_current_patient(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Patient:
    """Ensure user has a valid Patient profile (auto-initializes if needed)."""
    patient = current_user.patient_profile
    if not patient:
        patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()

    if not patient:
        display_name = getattr(current_user, "username", "Patient User")
        if display_name.startswith("dr."):
            display_name = display_name[3:].replace(".", " ").title()
        elif display_name:
            display_name = display_name.replace(".", " ").title()

        patient = Patient(
            user_id=current_user.id,
            full_name=display_name,
            location="Peelamedu, Coimbatore",
            latitude=11.0280,
            longitude=77.0040,
            age=30,
            area="Peelamedu",
            blood_group="O+"
        )
        db.add(patient)
        db.commit()
        db.refresh(patient)

    return patient


def get_current_doctor(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Doctor:
    """Ensure user is an authorized Doctor or Administrator testing doctor operations."""
    user_role = (current_user.role or "").lower()
    
    # 1. Direct doctor match
    doctor = current_user.doctor_profile
    if not doctor:
        doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()

    if doctor:
        return doctor

    # 2. Allow administrative governance over doctor queues
    if user_role == UserRole.ADMIN.value:
        first_doc = db.query(Doctor).first()
        if first_doc:
            return first_doc

    if user_role != UserRole.DOCTOR.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Doctor credentials required.",
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Doctor profile not found.",
    )


def get_current_admin(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Admin:
    """Ensure user is a system Administrator."""
    if (current_user.role or "").lower() != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Administrative privileges required.",
        )
    admin = current_user.admin_profile
    if not admin:
        admin = db.query(Admin).filter(Admin.user_id == current_user.id).first()
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Admin profile not found.",
        )
    return admin


def get_current_receptionist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Receptionist:
    """Ensure user is an authorized active Receptionist assigned to a hospital."""
    user_role = (current_user.role or "").lower()
    rec = current_user.receptionist_profile or db.query(Receptionist).filter(Receptionist.user_id == current_user.id).first()

    if rec:
        if not rec.active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Receptionist account is deactivated.",
            )
        return rec

    if user_role == UserRole.ADMIN.value:
        first_rec = db.query(Receptionist).filter(Receptionist.active.is_(True)).first()
        if first_rec:
            return first_rec

    if user_role != UserRole.RECEPTIONIST.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Receptionist credentials required.",
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Receptionist profile not found.",
    )


def get_optional_patient(
    token: Optional[str] = Depends(oauth2_scheme),
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> Optional[Patient]:
    token_str = token
    if not token_str and authorization and authorization.startswith("Bearer "):
        token_str = authorization.split(" ")[1]
    if not token_str:
        return None
    payload = decode_access_token(token_str)
    if not payload:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    try:
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user and user.is_active and user.patient_profile:
            return user.patient_profile
    except Exception:
        pass
    return None
