import base64
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import generate_otp, hash_otp, verify_otp_hash
from app.models.otp import OtpVerification

logger = logging.getLogger("mednexora.otp")


class OtpService:
    """Server-side OTP generation, storage, throttling, and SMS delivery."""

    @staticmethod
    def normalize_mobile(mobile_number: str) -> str:
        """Accept an Indian 10-digit number or an international E.164 number."""
        cleaned = "".join(char for char in mobile_number.strip() if char.isdigit() or char == "+")
        if cleaned.startswith("00"):
            cleaned = f"+{cleaned[2:]}"
        if not cleaned.startswith("+"):
            cleaned = f"{settings.SMS_DEFAULT_COUNTRY_CODE}{cleaned}" if len(cleaned) == 10 else f"+{cleaned}"
        if not cleaned[1:].isdigit() or not 10 <= len(cleaned[1:]) <= 15:
            raise ValueError("Enter a valid mobile number, including country code when it is not an Indian 10-digit number.")
        return cleaned

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

    @classmethod
    def _can_request(cls, db: Session, mobile_number: str) -> Tuple[bool, str]:
        now = datetime.now(timezone.utc)
        recent = db.query(OtpVerification).filter(
            OtpVerification.mobile_number == mobile_number,
            OtpVerification.created_at >= now - timedelta(hours=1),
        ).order_by(OtpVerification.created_at.desc()).all()
        if len(recent) >= settings.OTP_MAX_REQUESTS_PER_HOUR:
            return False, "Too many OTP requests. Please wait before trying again."
        if recent and (now - cls._utc(recent[0].created_at)).total_seconds() < settings.OTP_REQUEST_COOLDOWN_SECONDS:
            return False, f"Please wait {settings.OTP_REQUEST_COOLDOWN_SECONDS} seconds before requesting another OTP."
        return True, ""

    @staticmethod
    def _send_twilio_sms(mobile_number: str, otp_code: str) -> None:
        missing = [name for name, value in {
            "TWILIO_ACCOUNT_SID": settings.TWILIO_ACCOUNT_SID,
            "TWILIO_AUTH_TOKEN": settings.TWILIO_AUTH_TOKEN,
            "TWILIO_FROM_NUMBER": settings.TWILIO_FROM_NUMBER,
        }.items() if not value]
        if missing:
            raise RuntimeError(f"SMS delivery is not configured. Missing: {', '.join(missing)}.")
        payload = urlencode({
            "To": mobile_number,
            "From": settings.TWILIO_FROM_NUMBER,
            "Body": f"Your MedNexora verification code is {otp_code}. It expires in {settings.OTP_EXPIRE_MINUTES} minutes. Do not share this code.",
        }).encode("utf-8")
        credentials = base64.b64encode(f"{settings.TWILIO_ACCOUNT_SID}:{settings.TWILIO_AUTH_TOKEN}".encode("utf-8")).decode("ascii")
        request = Request(
            f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json",
            data=payload,
            headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=15) as response:
                if response.status not in (200, 201):
                    raise RuntimeError("SMS provider did not accept the OTP request.")
        except HTTPError as error:
            logger.warning("Twilio rejected OTP delivery to %s (HTTP %s).", mobile_number, error.code)
            raise RuntimeError("SMS delivery was rejected. Check the mobile number and sender configuration.") from error
        except URLError as error:
            logger.error("SMS provider could not be reached: %s", error.reason)
            raise RuntimeError("SMS provider is currently unavailable. Please try again shortly.") from error

    @classmethod
    def _dispatch(cls, mobile_number: str, otp_code: str) -> Optional[str]:
        if settings.SMS_PROVIDER == "mock":
            if not settings.DEVELOPMENT_SHOW_OTP:
                raise RuntimeError("SMS delivery is not configured. Configure Twilio in backend/.env to send a real OTP.")
            logger.info("Local mock OTP generated for %s.", mobile_number)
            return otp_code
        if settings.SMS_PROVIDER == "twilio":
            cls._send_twilio_sms(mobile_number, otp_code)
            return None
        raise RuntimeError("Unsupported SMS provider configuration.")

    @classmethod
    def send_otp(cls, db: Session, mobile_number: str) -> Tuple[bool, str, Optional[str]]:
        try:
            normalized_mobile = cls.normalize_mobile(mobile_number)
        except ValueError as error:
            return False, str(error), None
        allowed, reason = cls._can_request(db, normalized_mobile)
        if not allowed:
            return False, reason, None
        otp_code = generate_otp(6)
        try:
            dev_otp = cls._dispatch(normalized_mobile, otp_code)
        except RuntimeError as error:
            return False, str(error), None
        db.add(OtpVerification(
            mobile_number=normalized_mobile,
            otp_hash=hash_otp(otp_code, normalized_mobile),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
            verified=False,
        ))
        db.commit()
        return True, f"OTP sent to {normalized_mobile}", dev_otp

    @classmethod
    def verify_otp(cls, db: Session, mobile_number: str, otp_code: str) -> Tuple[bool, str]:
        try:
            normalized_mobile = cls.normalize_mobile(mobile_number)
        except ValueError as error:
            return False, str(error)
        record = db.query(OtpVerification).filter(OtpVerification.mobile_number == normalized_mobile).order_by(OtpVerification.created_at.desc()).first()
        if not record:
            return False, "No OTP request found for this mobile number. Please request a new OTP."
        if datetime.now(timezone.utc) > cls._utc(record.expires_at):
            return False, "OTP has expired. Please request a new verification code."
        if not verify_otp_hash(otp_code, normalized_mobile, record.otp_hash):
            return False, "Invalid verification code. Please check and try again."
        record.verified = True
        db.commit()
        return True, "Mobile number successfully verified."

    @classmethod
    def is_mobile_verified(cls, db: Session, mobile_number: str) -> bool:
        try:
            normalized_mobile = cls.normalize_mobile(mobile_number)
        except ValueError:
            return False
        record = db.query(OtpVerification).filter(
            OtpVerification.mobile_number == normalized_mobile,
            OtpVerification.verified.is_(True),
        ).order_by(OtpVerification.created_at.desc()).first()
        return bool(record and datetime.now(timezone.utc) <= cls._utc(record.expires_at) + timedelta(minutes=15))
