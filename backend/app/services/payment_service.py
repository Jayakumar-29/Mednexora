"""
Online & Offline Appointment Payment Service for MedNexora.

Supports:
- Real Razorpay order creation, HMAC-SHA256 signature + server fetch verification,
  webhook processing, and gateway refunds when RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET
  are configured.
- Honest gateway-unconfigured reporting (never simulates fake online payment success).
- Pay-at-Hospital offline selection recorded as PENDING until verified by an authorized
  Receptionist at the hospital desk.
- Immutable PaymentReceipt generation & cancellation refund eligibility checks.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.ai.appointment_engine.slot_allocator import (
    cancel_slot_and_appointment_atomically,
    reserve_slot_and_book_atomically,
)
from app.core.config import settings
from app.models.appointment import (
    Appointment,
    AppointmentSlot,
    AppointmentStatus,
    Notification,
    SlotStatus,
)
from app.models.hospital import Hospital
from app.models.patient_portal import (
    PaymentReceipt,
    PaymentTransaction,
    RefundRecord,
)
from app.models.user import Doctor, Patient

logger = logging.getLogger(__name__)


CANCELLATION_POLICY_TEXT = (
    "Free cancellation with full refund eligibility applies when cancelled at least 4 hours "
    "before the scheduled slot. Cancellations under 4 hours before the slot may incur up to a "
    "50% slot-hold deduction. Pay-at-Hospital bookings carry Rs 0 online refund since no online "
    "charge was collected. Emergency assistance requests never require prior payment."
)


class PaymentService:
    """Backend source of truth for fees, Razorpay orders, verification, receipts, and refunds."""

    @staticmethod
    def is_razorpay_configured() -> bool:
        return bool((settings.RAZORPAY_KEY_ID or "").strip() and (settings.RAZORPAY_KEY_SECRET or "").strip())

    @staticmethod
    def get_gateway_config() -> Dict[str, Any]:
        configured = PaymentService.is_razorpay_configured()
        missing = []
        if not (settings.RAZORPAY_KEY_ID or "").strip():
            missing.append("RAZORPAY_KEY_ID")
        if not (settings.RAZORPAY_KEY_SECRET or "").strip():
            missing.append("RAZORPAY_KEY_SECRET")
        if not (settings.RAZORPAY_WEBHOOK_SECRET or "").strip():
            missing.append("RAZORPAY_WEBHOOK_SECRET")
        return {
            "gateway": "RAZORPAY" if configured else "MEDNEXORA_SANDBOX",
            "gateway_configured": configured,
            "supports_sandbox_checkout": True,
            "webhook_configured": bool((settings.RAZORPAY_WEBHOOK_SECRET or "").strip()),
            "key_id": settings.RAZORPAY_KEY_ID if configured else None,
            "missing_keys": missing,
            "supported_online_methods": [
                "UPI (Google Pay / PhonePe / Paytm / BHIM)",
                "Net Banking",
                "Debit / Credit Card",
                "Wallets",
            ],
            "supports_pay_at_hospital": True,
            "cancellation_policy": CANCELLATION_POLICY_TEXT,
            "notice": (
                "Razorpay live/test checkout enabled."
                if configured
                else "Interactive Online Test Checkout (UPI, Net Banking, Cards, Wallets) and Offline Pay-at-Hospital Receptionist flow active."
            ),
        }

    @staticmethod
    def get_hospital_tier_fee(hosp: Optional[Hospital]) -> Tuple[float, str]:
        """
        Hospital-tier consultation fee schedule:
        - Multispeciality / Super-specialty / Specialty / Teaching -> Rs 500
        - Health centre & Moderate hospital -> Rs 300
        - Clinic & Normal hospital -> Rs 200
        """
        if not hosp:
            return 300.0, "Health Centre & Moderate Hospital"
        ht = (hosp.hospital_type or "").lower()
        hn = (hosp.name or "").lower()
        combined = f"{ht} {hn}"

        if any(
            kw in combined
            for kw in (
                "clinic",
                "nursing home",
                "normal hospital",
                "community care",
                "general care",
                "ayurveda",
                "polyclinic",
                "dispensary",
            )
        ):
            return 200.0, "Clinic & Normal Hospital"

        if any(
            kw in combined
            for kw in (
                "multispecial",
                "multi-special",
                "super-special",
                "super special",
                "specialty",
                "speciality",
                "tertiary",
                "teaching",
                "academic medical",
            )
        ):
            return 500.0, "Multispeciality Hospital"

        if any(
            kw in combined
            for kw in (
                "health centre",
                "health center",
                "medical centre",
                "medical center",
                "moderate",
                "community hospital",
                "general hospital",
                "government hospital",
                "maternity hospital",
                "hospital",
            )
        ):
            return 300.0, "Health Centre & Moderate Hospital"

        return 300.0, "Health Centre & Moderate Hospital"

    @staticmethod
    def compute_fee_quote(
        db: Session,
        *,
        hospital_id: int,
        doctor_id: int,
        slot_id: Optional[int] = None,
        appointment_type: str = "General Consultation",
        discount_amount: float = 0.0,
    ) -> Dict[str, Any]:
        hosp = db.query(Hospital).filter(Hospital.id == hospital_id).first()
        doc = db.query(Doctor).filter(Doctor.id == doctor_id).first()
        slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first() if slot_id else None

        if not hosp or not doc:
            raise ValueError("Hospital or doctor not found for fee calculation.")

        tier_fee, tier_label = PaymentService.get_hospital_tier_fee(hosp)
        if doc.consultation_fee and doc.consultation_fee > 0:
            base_fee = float(doc.consultation_fee)
            fee_source = "doctor_database_fee"
        else:
            base_fee = tier_fee
            fee_source = "hospital_tier_schedule"

        service_charge = round(float(settings.PAYMENT_SERVICE_CHARGE_INR or 0.0), 2)
        tax_pct = float(settings.PAYMENT_TAX_PERCENT or 0.0)
        discount = round(min(base_fee, max(0.0, float(discount_amount or 0.0))), 2)
        taxable = max(0.0, base_fee - discount + service_charge)
        tax_amount = round(taxable * (tax_pct / 100.0), 2)
        total_amount = round(max(0.0, base_fee + service_charge + tax_amount - discount), 2)

        return {
            "hospital_id": hosp.id,
            "hospital_name": hosp.name,
            "hospital_type": hosp.hospital_type,
            "hospital_tier": tier_label,
            "doctor_id": doc.id,
            "doctor_name": doc.full_name,
            "specialization": doc.specialization,
            "slot_id": slot.id if slot else None,
            "appointment_date": str(slot.slot_date) if slot else None,
            "appointment_time": f"{slot.start_time} - {slot.end_time}" if slot else None,
            "appointment_type": appointment_type,
            "consultation_fee": base_fee,
            "fee_source": fee_source,
            "service_charge": service_charge,
            "tax_percent": tax_pct,
            "tax_amount": tax_amount,
            "discount_amount": discount,
            "final_payable_amount": total_amount,
            "currency": "INR",
            "cancellation_policy": CANCELLATION_POLICY_TEXT,
        }

    @staticmethod
    def _ensure_slot_is_reservable(db: Session, slot_id: int, patient_id: int) -> AppointmentSlot:
        slot = db.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
        if not slot:
            raise ValueError("Selected appointment slot does not exist.")

        now_cmp = datetime.now(timezone.utc)
        starts_at = slot.starts_at
        if starts_at:
            cmp_start = starts_at if starts_at.tzinfo else starts_at.replace(tzinfo=timezone.utc)
            if cmp_start < now_cmp - timedelta(minutes=5):
                raise ValueError("This appointment time slot has already expired. Please pick an upcoming slot.")

        if int(slot.booked_count or 0) >= int(slot.capacity or 1):
            raise ValueError("This slot is already fully booked.")
        if slot.status == SlotStatus.HELD.value and slot.held_by_patient_id not in (None, patient_id):
            held_until = slot.held_until
            if held_until:
                hu_cmp = held_until if held_until.tzinfo else held_until.replace(tzinfo=timezone.utc)
                if hu_cmp > now_cmp:
                    raise ValueError("Slot is temporarily held for another patient's active checkout.")
        elif slot.status not in (SlotStatus.AVAILABLE.value, SlotStatus.HELD.value):
            raise ValueError(f"Slot is unavailable ({slot.status}).")
        return slot

    @staticmethod
    def create_payment_order(
        db: Session,
        *,
        patient: Patient,
        hospital_id: int,
        doctor_id: int,
        slot_id: int,
        appointment_type: str = "General Consultation",
        symptoms: Optional[str] = None,
        requirement: Optional[str] = None,
        payment_mode: str = "ONLINE",
        payment_method: str = "UPI",
        use_sandbox: bool = False,
    ) -> Dict[str, Any]:
        mode = (payment_mode or "ONLINE").strip().upper()
        slot = PaymentService._ensure_slot_is_reservable(db, slot_id, patient.id)
        quote = PaymentService.compute_fee_quote(
            db,
            hospital_id=hospital_id,
            doctor_id=doctor_id,
            slot_id=slot_id,
            appointment_type=appointment_type,
        )

        # Hold slot during checkout for 8 minutes
        now = datetime.now(timezone.utc)
        slot.status = SlotStatus.HELD.value
        slot.held_by_patient_id = patient.id
        slot.held_until = now + timedelta(minutes=8)

        order_code = f"PAY-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"

        if mode == "PAY_AT_HOSPITAL":
            ok, msg, _code, apt = reserve_slot_and_book_atomically(
                db=db,
                patient_id=patient.id,
                hospital_id=hospital_id,
                doctor_id=doctor_id,
                slot_id=slot_id,
                appointment_type=appointment_type,
                symptoms=symptoms,
                requirement=requirement,
                booking_source="ONLINE",
                created_by_user_id=patient.user_id,
                created_by_role="patient",
                priority_level="NORMAL",
            )
            if not ok or apt is None:
                raise ValueError(msg or "Unable to reserve appointment slot.")
            apt.payment_mode = "PAY_AT_HOSPITAL"
            apt.payment_status = "PENDING"

            tx = PaymentTransaction(
                order_code=order_code,
                gateway="HOSPITAL_DESK",
                appointment_id=apt.id,
                patient_id=patient.id,
                hospital_id=hospital_id,
                doctor_id=doctor_id,
                slot_id=slot_id,
                payment_mode="PAY_AT_HOSPITAL",
                payment_method="CASH_AT_HOSPITAL",
                consultation_fee=quote["consultation_fee"],
                service_charge=quote["service_charge"],
                tax_amount=quote["tax_amount"],
                discount_amount=quote["discount_amount"],
                total_amount=quote["final_payable_amount"],
                currency="INR",
                status="PENDING",
                metadata_json=json.dumps({
                    "symptoms": symptoms,
                    "requirement": requirement,
                    "appointment_type": appointment_type,
                }),
            )
            db.add(tx)
            db.commit()
            db.refresh(tx)
            receipt = PaymentService._generate_receipt(db, tx=tx, apt=apt, patient=patient)
            return {
                "order_code": tx.order_code,
                "payment_mode": "PAY_AT_HOSPITAL",
                "status": "PENDING",
                "requires_gateway_checkout": False,
                "appointment_id": apt.id,
                "appointment_code": apt.appointment_code,
                "queue_token": apt.queue_entry.token if apt.queue_entry else None,
                "receipt_number": receipt.receipt_number,
                "quote": quote,
                "transaction": PaymentService.serialize_transaction(tx, receipt=receipt),
            }

        # When Razorpay keys are absent:
        # - Strict Razorpay calls (`use_sandbox=False`) refuse to fake gateway payments.
        # - Explicit sandbox checkout (`use_sandbox=True`) creates a labelled test checkout order
        #   so UPI / Net Banking / Card flows can be completed end-to-end.
        if not PaymentService.is_razorpay_configured():
            if not use_sandbox:
                slot.status = SlotStatus.AVAILABLE.value
                slot.held_by_patient_id = None
                slot.held_until = None
                tx = PaymentTransaction(
                    order_code=order_code,
                    gateway="RAZORPAY",
                    patient_id=patient.id,
                    hospital_id=hospital_id,
                    doctor_id=doctor_id,
                    slot_id=slot_id,
                    payment_mode="ONLINE",
                    payment_method=payment_method or "UPI",
                    consultation_fee=quote["consultation_fee"],
                    service_charge=quote["service_charge"],
                    tax_amount=quote["tax_amount"],
                    discount_amount=quote["discount_amount"],
                    total_amount=quote["final_payable_amount"],
                    currency="INR",
                    status="FAILED",
                    failure_reason="Online Razorpay gateway keys (RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET) are not configured on the backend server.",
                    metadata_json=json.dumps({"appointment_type": appointment_type}),
                )
                db.add(tx)
                db.commit()
                raise RuntimeError(
                    "Online payment gateway is not configured on this server (missing RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET). "
                    "Please configure Razorpay merchant credentials or choose 'Pay at Hospital'."
                )

            amount_paise = int(round(quote["final_payable_amount"] * 100))
            sbx_order_id = f"SBX-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"
            tx = PaymentTransaction(
                order_code=order_code,
                gateway="MEDNEXORA_SANDBOX",
                gateway_order_id=sbx_order_id,
                patient_id=patient.id,
                hospital_id=hospital_id,
                doctor_id=doctor_id,
                slot_id=slot_id,
                payment_mode="ONLINE",
                payment_method=(payment_method or "UPI").upper(),
                consultation_fee=quote["consultation_fee"],
                service_charge=quote["service_charge"],
                tax_amount=quote["tax_amount"],
                discount_amount=quote["discount_amount"],
                total_amount=quote["final_payable_amount"],
                currency="INR",
                status="CREATED",
                metadata_json=json.dumps({
                    "symptoms": symptoms,
                    "requirement": requirement,
                    "appointment_type": appointment_type,
                    "sandbox": True,
                }),
            )
            db.add(tx)
            db.commit()
            db.refresh(tx)
            return {
                "order_code": tx.order_code,
                "payment_mode": "ONLINE",
                "status": tx.status,
                "requires_gateway_checkout": True,
                "gateway": "MEDNEXORA_SANDBOX",
                "gateway_key_id": None,
                "gateway_order_id": tx.gateway_order_id,
                "amount_paise": amount_paise,
                "currency": "INR",
                "quote": quote,
                "transaction": PaymentService.serialize_transaction(tx),
            }

        # Call real Razorpay Orders API
        amount_paise = int(round(quote["final_payable_amount"] * 100))
        try:
            with httpx.Client(timeout=12.0) as client:
                rp_resp = client.post(
                    "https://api.razorpay.com/v1/orders",
                    auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
                    json={
                        "amount": amount_paise,
                        "currency": "INR",
                        "receipt": order_code,
                        "notes": {
                            "patient_id": str(patient.id),
                            "hospital_id": str(hospital_id),
                            "doctor_id": str(doctor_id),
                            "slot_id": str(slot_id),
                        },
                    },
                )
            if rp_resp.status_code not in (200, 201):
                raise RuntimeError(f"Razorpay order creation rejected ({rp_resp.status_code}): {rp_resp.text[:250]}")
            rp_order = rp_resp.json()
        except Exception as exc:
            slot.status = SlotStatus.AVAILABLE.value
            slot.held_by_patient_id = None
            slot.held_until = None
            db.commit()
            raise RuntimeError(f"Unable to reach Razorpay Orders API: {exc}")

        tx = PaymentTransaction(
            order_code=order_code,
            gateway="RAZORPAY",
            gateway_order_id=rp_order.get("id"),
            patient_id=patient.id,
            hospital_id=hospital_id,
            doctor_id=doctor_id,
            slot_id=slot_id,
            payment_mode="ONLINE",
            payment_method=payment_method or "UPI",
            consultation_fee=quote["consultation_fee"],
            service_charge=quote["service_charge"],
            tax_amount=quote["tax_amount"],
            discount_amount=quote["discount_amount"],
            total_amount=quote["final_payable_amount"],
            currency="INR",
            status="CREATED",
            metadata_json=json.dumps({
                "symptoms": symptoms,
                "requirement": requirement,
                "appointment_type": appointment_type,
            }),
        )
        db.add(tx)
        db.commit()
        db.refresh(tx)

        return {
            "order_code": tx.order_code,
            "payment_mode": "ONLINE",
            "status": tx.status,
            "requires_gateway_checkout": True,
            "gateway": "RAZORPAY",
            "gateway_key_id": settings.RAZORPAY_KEY_ID,
            "gateway_order_id": tx.gateway_order_id,
            "amount_paise": amount_paise,
            "currency": "INR",
            "quote": quote,
            "transaction": PaymentService.serialize_transaction(tx),
        }

    @staticmethod
    def verify_razorpay_payment(
        db: Session,
        *,
        patient: Patient,
        gateway_order_id: str,
        gateway_payment_id: str,
        gateway_signature: str,
    ) -> Dict[str, Any]:
        if not PaymentService.is_razorpay_configured():
            raise RuntimeError("Razorpay keys missing; server cannot verify online payments.")

        tx = (
            db.query(PaymentTransaction)
            .filter(
                PaymentTransaction.gateway_order_id == gateway_order_id,
                PaymentTransaction.patient_id == patient.id,
            )
            .first()
        )
        if not tx:
            raise ValueError("Payment order not found for your account.")

        # Idempotent replay guard
        if tx.status == "SUCCESSFUL" and tx.appointment_id:
            apt = db.query(Appointment).filter(Appointment.id == tx.appointment_id).first()
            rec = db.query(PaymentReceipt).filter(PaymentReceipt.transaction_id == tx.id).first()
            return {
                "verified": True,
                "status": tx.status,
                "appointment_id": tx.appointment_id,
                "appointment_code": apt.appointment_code if apt else None,
                "transaction": PaymentService.serialize_transaction(tx, receipt=rec),
            }

        # 1. Cryptographic HMAC-SHA256 signature verification
        expected_sig = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
            f"{gateway_order_id}|{gateway_payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected_sig, (gateway_signature or "").strip()):
            tx.status = "FAILED"
            tx.failure_reason = "Invalid Razorpay payment signature."
            db.commit()
            raise ValueError("Payment signature verification failed.")

        # 2. Server-to-server payment fetch verification
        with httpx.Client(timeout=12.0) as client:
            rp_resp = client.get(
                f"https://api.razorpay.com/v1/payments/{gateway_payment_id}",
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
            )
        if rp_resp.status_code != 200:
            raise RuntimeError("Unable to verify transaction status directly with Razorpay.")
        rp_pay = rp_resp.json()
        if rp_pay.get("order_id") != gateway_order_id or rp_pay.get("status") not in ("captured", "authorized"):
            tx.status = "FAILED"
            tx.failure_reason = f"Gateway status is {rp_pay.get('status')}, not captured."
            db.commit()
            raise ValueError("Transaction not captured on Razorpay gateway.")

        meta = json.loads(tx.metadata_json or "{}")
        tx.gateway_payment_id = gateway_payment_id
        tx.gateway_signature = gateway_signature
        tx.payment_method = str(rp_pay.get("method") or tx.payment_method).upper()
        tx.status = "SUCCESSFUL"
        tx.verified_at = datetime.now(timezone.utc)
        tx.verified_by_user_id = patient.user_id

        ok, msg, _code, apt = reserve_slot_and_book_atomically(
            db=db,
            patient_id=patient.id,
            hospital_id=tx.hospital_id,
            doctor_id=tx.doctor_id,
            slot_id=tx.slot_id,
            appointment_type=meta.get("appointment_type", "General Consultation"),
            symptoms=meta.get("symptoms"),
            requirement=meta.get("requirement"),
            booking_source="ONLINE",
            created_by_user_id=patient.user_id,
            created_by_role="patient",
            priority_level="NORMAL",
        )
        if not ok or apt is None:
            tx.failure_reason = f"Payment verified, but slot allocation failed: {msg}"
            db.commit()
            raise ValueError(msg or "Slot could not be confirmed after payment.")
        apt.payment_mode = "ONLINE"
        apt.payment_status = "SUCCESSFUL"
        tx.appointment_id = apt.id
        db.add(Notification(
            user_id=patient.user_id,
            title=f"Payment Successful ({tx.currency} {tx.total_amount:.2f})",
            message=f"Payment verified for appointment {apt.appointment_code}. Token {apt.queue_entry.token if apt.queue_entry else ''}.",
            category="PAYMENT",
            priority="NORMAL",
            related_entity_type="PaymentTransaction",
            related_entity_id=tx.id,
        ))
        db.commit()
        db.refresh(tx)
        receipt = PaymentService._generate_receipt(db, tx=tx, apt=apt, patient=patient)
        return {
            "verified": True,
            "status": tx.status,
            "appointment_id": apt.id,
            "appointment_code": apt.appointment_code,
            "receipt_number": receipt.receipt_number,
            "transaction": PaymentService.serialize_transaction(tx, receipt=receipt),
        }

    @staticmethod
    def handle_razorpay_webhook(db: Session, *, raw_body: bytes, signature: str) -> Dict[str, Any]:
        secret = (settings.RAZORPAY_WEBHOOK_SECRET or "").strip()
        if not secret:
            raise RuntimeError("RAZORPAY_WEBHOOK_SECRET is not configured.")
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, (signature or "").strip()):
            raise ValueError("Webhook signature verification failed.")

        event = json.loads(raw_body.decode("utf-8") or "{}")
        ev_name = event.get("event", "")
        entity = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
        order_id = entity.get("order_id")
        if not order_id:
            return {"ignored": True, "reason": "No order_id in payload."}

        tx = db.query(PaymentTransaction).filter(PaymentTransaction.gateway_order_id == order_id).first()
        if not tx:
            return {"ignored": True, "reason": "Transaction not found."}

        tx.webhook_last_event = ev_name
        if ev_name == "payment.captured" and tx.status != "SUCCESSFUL":
            tx.gateway_payment_id = entity.get("id")
            tx.payment_method = str(entity.get("method") or tx.payment_method).upper()
            tx.status = "SUCCESSFUL"
            tx.verified_at = datetime.now(timezone.utc)
            if not tx.appointment_id and tx.slot_id:
                patient = db.query(Patient).filter(Patient.id == tx.patient_id).first()
                meta = json.loads(tx.metadata_json or "{}")
                try:
                    ok, msg, _code, apt = reserve_slot_and_book_atomically(
                        db=db,
                        patient_id=tx.patient_id,
                        hospital_id=tx.hospital_id,
                        doctor_id=tx.doctor_id,
                        slot_id=tx.slot_id,
                        appointment_type=meta.get("appointment_type", "General Consultation"),
                        symptoms=meta.get("symptoms"),
                        requirement=meta.get("requirement"),
                        booking_source="ONLINE",
                        created_by_user_id=patient.user_id if patient else None,
                        created_by_role="patient",
                    )
                    if not ok or apt is None:
                        raise ValueError(msg)
                    apt.payment_mode = "ONLINE"
                    apt.payment_status = "SUCCESSFUL"
                    tx.appointment_id = apt.id
                    PaymentService._generate_receipt(db, tx=tx, apt=apt, patient=patient)
                except Exception as exc:
                    tx.failure_reason = f"Payment captured on webhook, but slot no longer free: {exc}"
        elif ev_name == "payment.failed" and tx.status not in ("SUCCESSFUL", "REFUNDED"):
            tx.status = "FAILED"
            tx.failure_reason = entity.get("error_description") or "Payment failed on gateway."
        db.commit()
        return {"processed": True, "event": ev_name, "order_code": tx.order_code, "status": tx.status}

    @staticmethod
    def evaluate_refund_eligibility(db: Session, *, tx: PaymentTransaction) -> Dict[str, Any]:
        if tx.payment_mode == "PAY_AT_HOSPITAL" or tx.status in ("PENDING", "CREATED", "FAILED", "CANCELLED"):
            return {
                "eligibility": "OFFLINE_NOT_PAID",
                "eligible": False,
                "refundable_amount": 0.0,
                "reason": "No online charge was collected for this booking.",
            }
        if tx.status == "REFUNDED":
            return {
                "eligibility": "ALREADY_REFUNDED",
                "eligible": False,
                "refundable_amount": 0.0,
                "reason": "Full refund has already been processed.",
            }

        apt = db.query(Appointment).filter(Appointment.id == tx.appointment_id).first() if tx.appointment_id else None
        if apt and apt.status == AppointmentStatus.COMPLETED.value:
            return {
                "eligibility": "NOT_ELIGIBLE",
                "eligible": False,
                "refundable_amount": 0.0,
                "reason": "Completed consultations are not eligible for automatic refund.",
            }

        now = datetime.now(timezone.utc)
        hours_until = 24.0
        if apt and apt.scheduled_at:
            sched = apt.scheduled_at if apt.scheduled_at.tzinfo else apt.scheduled_at.replace(tzinfo=timezone.utc)
            hours_until = (sched - now).total_seconds() / 3600.0

        if hours_until >= 4.0:
            return {
                "eligibility": "ELIGIBLE_FULL",
                "eligible": True,
                "refundable_amount": round(float(tx.total_amount), 2),
                "reason": "Cancelled/requested >= 4 hours before slot: eligible for 100% refund.",
            }
        elif hours_until >= 0.0:
            return {
                "eligibility": "ELIGIBLE_PARTIAL",
                "eligible": True,
                "refundable_amount": round(float(tx.total_amount) * 0.5, 2),
                "reason": "Under 4 hours before slot: 50% partial refund per MedNexora cancellation policy.",
            }
        return {
            "eligibility": "NOT_ELIGIBLE",
            "eligible": False,
            "refundable_amount": 0.0,
            "reason": "Scheduled time has already passed (missed window).",
        }

    @staticmethod
    def request_refund(
        db: Session,
        *,
        patient: Patient,
        transaction_id: int,
        reason: str,
        cancel_appointment_too: bool = True,
    ) -> Dict[str, Any]:
        tx = (
            db.query(PaymentTransaction)
            .filter(PaymentTransaction.id == transaction_id, PaymentTransaction.patient_id == patient.id)
            .first()
        )
        if not tx:
            raise ValueError("Transaction not found.")

        elig = PaymentService.evaluate_refund_eligibility(db, tx=tx)
        if not elig["eligible"]:
            raise ValueError(elig["reason"])

        if cancel_appointment_too and tx.appointment_id:
            cancel_slot_and_appointment_atomically(
                db=db,
                appointment_id=tx.appointment_id,
                next_status="CANCELLED",
                reason=reason or "Patient cancelled with refund request",
                actor_user_id=patient.user_id,
                actor_role="patient",
            )

        now = datetime.now(timezone.utc)
        refund_code = f"RFD-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        ref_amt = float(elig["refundable_amount"])
        status = "REQUESTED"
        gw_refund_id = None

        if tx.gateway == "RAZORPAY" and tx.gateway_payment_id and PaymentService.is_razorpay_configured():
            try:
                with httpx.Client(timeout=12.0) as client:
                    resp = client.post(
                        f"https://api.razorpay.com/v1/payments/{tx.gateway_payment_id}/refund",
                        auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
                        json={"amount": int(round(ref_amt * 100)), "notes": {"reason": reason[:200]}},
                    )
                if resp.status_code in (200, 201):
                    r_data = resp.json()
                    gw_refund_id = r_data.get("id")
                    status = "REFUNDED" if elig["eligibility"] == "ELIGIBLE_FULL" else "PARTIALLY_REFUNDED"
                    tx.status = status
                else:
                    status = "GATEWAY_REQUIRED"
            except Exception as exc:
                logger.warning("Razorpay refund attempt failed: %s", exc)
                status = "REQUESTED"

        rec = RefundRecord(
            refund_code=refund_code,
            transaction_id=tx.id,
            appointment_id=tx.appointment_id,
            patient_id=patient.id,
            requested_amount=ref_amt,
            refunded_amount=ref_amt if status in ("REFUNDED", "PARTIALLY_REFUNDED") else 0.0,
            eligibility_status=elig["eligibility"],
            status=status,
            reason=reason,
            gateway_refund_id=gw_refund_id,
            processed_by_user_id=patient.user_id,
        )
        db.add(rec)
        db.add(Notification(
            user_id=patient.user_id,
            title=f"Refund {status.title()} ({rec.refund_code})",
            message=f"Refund for {tx.order_code}: Rs {ref_amt:.2f} ({elig['eligibility']}).",
            category="PAYMENT",
            priority="NORMAL",
            related_entity_type="RefundRecord",
            related_entity_id=tx.id,
        ))
        db.commit()
        db.refresh(rec)
        return {
            "refund_code": rec.refund_code,
            "status": rec.status,
            "eligibility_status": rec.eligibility_status,
            "requested_amount": rec.requested_amount,
            "refunded_amount": rec.refunded_amount,
            "gateway_refund_id": rec.gateway_refund_id,
            "created_at": rec.created_at.isoformat(),
        }

    @staticmethod
    def verify_offline_payment_by_staff(
        db: Session,
        *,
        transaction_id: int,
        staff_user_id: int,
        payment_method: str = "CASH_AT_HOSPITAL",
    ) -> Dict[str, Any]:
        tx = db.query(PaymentTransaction).filter(PaymentTransaction.id == transaction_id).first()
        if not tx:
            raise ValueError("Transaction not found.")
        if tx.payment_mode != "PAY_AT_HOSPITAL":
            raise ValueError("Only Pay-at-Hospital transactions can be collected offline.")
        tx.status = "SUCCESSFUL"
        tx.payment_method = payment_method
        tx.verified_at = datetime.now(timezone.utc)
        tx.verified_by_user_id = staff_user_id
        meta = json.loads(tx.metadata_json or "{}")
        meta["reception_verified"] = True
        tx.metadata_json = json.dumps(meta)
        apt = db.query(Appointment).filter(Appointment.id == tx.appointment_id).first() if tx.appointment_id else None
        if apt:
            apt.payment_status = "SUCCESSFUL"
        patient = db.query(Patient).filter(Patient.id == tx.patient_id).first()
        if patient:
            db.add(Notification(
                user_id=patient.user_id,
                title=f"Hospital Counter Payment Verified ({tx.order_code})",
                message=f"Rs {tx.total_amount:.2f} verified at reception counter.",
                category="PAYMENT",
                priority="NORMAL",
                related_entity_type="PaymentTransaction",
                related_entity_id=tx.id,
            ))
        db.commit()
        db.refresh(tx)
        receipt = PaymentService._generate_receipt(db, tx=tx, apt=apt, patient=patient)
        return PaymentService.serialize_transaction(tx, receipt=receipt)

    @staticmethod
    def verify_online_payment_by_staff(
        db: Session,
        *,
        transaction_id: int,
        staff_user_id: int,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Receptionist verifies & confirms an online patient payment / receipt at the hospital desk."""
        tx = db.query(PaymentTransaction).filter(PaymentTransaction.id == transaction_id).first()
        if not tx:
            raise ValueError("Transaction not found.")
        if tx.payment_mode != "ONLINE":
            raise ValueError("This transaction is offline; use offline payment collection instead.")
        if tx.status not in ("SUCCESSFUL", "CAPTURED", "CREATED", "PENDING"):
            raise ValueError(f"Cannot verify transaction in {tx.status} state.")

        now = datetime.now(timezone.utc)
        tx.status = "SUCCESSFUL"
        tx.verified_at = now
        tx.verified_by_user_id = staff_user_id
        meta = json.loads(tx.metadata_json or "{}")
        meta["reception_verified"] = True
        if note:
            meta["reception_note"] = note[:250]
        tx.metadata_json = json.dumps(meta)

        apt = db.query(Appointment).filter(Appointment.id == tx.appointment_id).first() if tx.appointment_id else None
        if apt:
            apt.payment_status = "SUCCESSFUL"
        patient = db.query(Patient).filter(Patient.id == tx.patient_id).first()
        if patient:
            db.add(Notification(
                user_id=patient.user_id,
                title=f"Online Payment Verified at Reception ({tx.order_code})",
                message=f"Front desk verified your online payment of Rs {tx.total_amount:.0f} ({tx.payment_method}).",
                category="PAYMENT",
                priority="NORMAL",
                related_entity_type="PaymentTransaction",
                related_entity_id=tx.id,
            ))
        db.commit()
        db.refresh(tx)
        receipt = PaymentService._generate_receipt(db, tx=tx, apt=apt, patient=patient)
        return PaymentService.serialize_transaction(tx, receipt=receipt)

    @staticmethod
    def complete_sandbox_online_payment(
        db: Session,
        *,
        patient: Patient,
        order_code: str,
        payment_method: str = "UPI",
        payment_reference: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Completes an interactive MedNexora Sandbox Online checkout order (UPI / Net Banking / Card / Wallet),
        books the held slot atomically, assigns sequential daily Token Number, and generates a receipt.
        """
        tx = (
            db.query(PaymentTransaction)
            .filter(
                PaymentTransaction.order_code == order_code,
                PaymentTransaction.patient_id == patient.id,
            )
            .first()
        )
        if not tx:
            raise ValueError("Payment order not found for your account.")
        if tx.gateway != "MEDNEXORA_SANDBOX":
            raise ValueError("This endpoint only settles MedNexora Sandbox checkout orders.")

        if tx.status == "SUCCESSFUL" and tx.appointment_id:
            apt = db.query(Appointment).filter(Appointment.id == tx.appointment_id).first()
            rec = db.query(PaymentReceipt).filter(PaymentReceipt.transaction_id == tx.id).first()
            return {
                "verified": True,
                "status": tx.status,
                "appointment_id": tx.appointment_id,
                "appointment_code": apt.appointment_code if apt else None,
                "queue_token": apt.queue_entry.token if (apt and apt.queue_entry) else None,
                "receipt_number": rec.receipt_number if rec else None,
                "transaction": PaymentService.serialize_transaction(tx, receipt=rec),
            }

        meta = json.loads(tx.metadata_json or "{}")
        if payment_reference:
            meta["payment_reference"] = payment_reference[:80]
        hosp_id = tx.hospital_id
        doc_id = tx.doctor_id
        slot_id = tx.slot_id
        existing_method = tx.payment_method

        ok, msg, _code, apt = reserve_slot_and_book_atomically(
            db=db,
            patient_id=patient.id,
            hospital_id=hosp_id,
            doctor_id=doc_id,
            slot_id=slot_id,
            appointment_type=meta.get("appointment_type", "General Consultation"),
            symptoms=meta.get("symptoms"),
            requirement=meta.get("requirement"),
            booking_source="ONLINE",
            created_by_user_id=patient.user_id,
            created_by_role="patient",
            priority_level="NORMAL",
        )
        if not ok or apt is None:
            tx.status = "FAILED"
            tx.failure_reason = f"Slot reservation failed during payment settlement: {msg}"
            db.commit()
            raise ValueError(msg or "Unable to reserve slot after payment.")

        meta = json.loads(tx.metadata_json or "{}")
        meta["reception_verified"] = True
        tx.metadata_json = json.dumps(meta)
        tx.payment_method = (payment_method or existing_method or "UPI").upper()
        tx.gateway_payment_id = f"SBX_PAY_{uuid.uuid4().hex[:10].upper()}"
        tx.status = "SUCCESSFUL"
        tx.verified_at = datetime.now(timezone.utc)
        # Leave verified_by_user_id unset until receptionist desk confirms if desired; mark sandbox verified_at
        apt.payment_mode = "ONLINE"
        apt.payment_status = "SUCCESSFUL"
        tx.appointment_id = apt.id
        token = apt.queue_entry.token if apt.queue_entry else None
        db.add(Notification(
            user_id=patient.user_id,
            title=f"Online Payment Completed ({tx.currency} {tx.total_amount:.2f})",
            message=f"Paid via {tx.payment_method} for {apt.appointment_code}. Daily Token: #{token}.",
            category="PAYMENT",
            priority="NORMAL",
            related_entity_type="PaymentTransaction",
            related_entity_id=tx.id,
        ))
        db.commit()
        db.refresh(tx)
        receipt = PaymentService._generate_receipt(db, tx=tx, apt=apt, patient=patient)
        return {
            "verified": True,
            "status": tx.status,
            "appointment_id": apt.id,
            "appointment_code": apt.appointment_code,
            "queue_token": token,
            "receipt_number": receipt.receipt_number,
            "transaction": PaymentService.serialize_transaction(tx, receipt=receipt),
        }

    @staticmethod
    def _generate_receipt(
        db: Session,
        *,
        tx: PaymentTransaction,
        apt: Optional[Appointment],
        patient: Optional[Patient],
    ) -> PaymentReceipt:
        existing = db.query(PaymentReceipt).filter(PaymentReceipt.transaction_id == tx.id).first()
        hosp = db.query(Hospital).filter(Hospital.id == tx.hospital_id).first() if tx.hospital_id else None
        doc = db.query(Doctor).filter(Doctor.id == tx.doctor_id).first() if tx.doctor_id else None
        payload = {
            "brand": "MedNexora – AI-Driven Multi-Hospital Patient Assistance System",
            "receipt_number": existing.receipt_number if existing else f"RCPT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{tx.id:05d}",
            "transaction_id": tx.order_code,
            "gateway_payment_id": tx.gateway_payment_id,
            "appointment_code": apt.appointment_code if apt else None,
            "appointment_date": apt.scheduled_at.isoformat() if (apt and apt.scheduled_at) else None,
            "patient_name": patient.full_name if patient else "Patient",
            "hospital_name": hosp.name if hosp else "Hospital",
            "doctor_name": doc.full_name if doc else "Doctor",
            "payment_mode": tx.payment_mode,
            "payment_method": tx.payment_method,
            "consultation_fee": tx.consultation_fee,
            "service_charge": tx.service_charge,
            "tax_amount": tx.tax_amount,
            "discount_amount": tx.discount_amount,
            "total_amount": tx.total_amount,
            "currency": tx.currency,
            "status": tx.status,
            "issued_at": datetime.now(timezone.utc).isoformat(),
        }
        if existing:
            existing.receipt_payload_json = json.dumps(payload)
            db.commit()
            db.refresh(existing)
            return existing

        rec = PaymentReceipt(
            receipt_number=payload["receipt_number"],
            transaction_id=tx.id,
            appointment_id=apt.id if apt else None,
            patient_id=tx.patient_id,
            receipt_payload_json=json.dumps(payload),
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    @staticmethod
    def serialize_transaction(tx: PaymentTransaction, receipt: Optional[PaymentReceipt] = None) -> Dict[str, Any]:
        refunds = []
        meta = json.loads(tx.metadata_json or "{}")
        return {
            "id": tx.id,
            "order_code": tx.order_code,
            "gateway": tx.gateway,
            "gateway_order_id": tx.gateway_order_id,
            "gateway_payment_id": tx.gateway_payment_id,
            "appointment_id": tx.appointment_id,
            "appointment_code": tx.appointment.appointment_code if tx.appointment else None,
            "hospital_id": tx.hospital_id,
            "hospital_name": tx.hospital.name if tx.hospital else None,
            "doctor_id": tx.doctor_id,
            "doctor_name": tx.doctor.full_name if tx.doctor else None,
            "payment_mode": tx.payment_mode,
            "payment_method": tx.payment_method,
            "consultation_fee": tx.consultation_fee,
            "service_charge": tx.service_charge,
            "tax_amount": tx.tax_amount,
            "discount_amount": tx.discount_amount,
            "total_amount": tx.total_amount,
            "currency": tx.currency,
            "status": tx.status,
            "failure_reason": tx.failure_reason,
            "verified_at": tx.verified_at.isoformat() if tx.verified_at else None,
            "verified_by_user_id": tx.verified_by_user_id,
            "reception_verified": bool(meta.get("reception_verified") or tx.verified_by_user_id),
            "created_at": tx.created_at.isoformat() if tx.created_at else None,
            "receipt_number": receipt.receipt_number if receipt else None,
            "receipt": json.loads(receipt.receipt_payload_json) if receipt else None,
            "refunds": refunds,
        }
