"""
Patient, Webhook & Receipt Payment API Router (`/api/payments`).
"""
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_patient
from app.database.session import get_db
from app.models.patient_portal import PaymentReceipt, PaymentTransaction, RefundRecord
from app.models.user import Patient
from app.services.payment_service import PaymentService

router = APIRouter(prefix="/payments", tags=["Payments"])


class CreateOrderPayload(BaseModel):
    hospital_id: int
    doctor_id: int
    slot_id: int
    appointment_type: str = "General Consultation"
    symptoms: Optional[str] = None
    requirement: Optional[str] = None
    payment_mode: str = "ONLINE"  # ONLINE | PAY_AT_HOSPITAL
    payment_method: str = "UPI"
    use_sandbox: bool = False


class SandboxCompletePayload(BaseModel):
    order_code: str
    payment_method: str = "UPI"  # UPI | NET_BANKING | CARD | WALLET
    payment_reference: Optional[str] = None


class VerifyPaymentPayload(BaseModel):
    gateway_order_id: str
    gateway_payment_id: str
    gateway_signature: str


class RefundRequestPayload(BaseModel):
    transaction_id: int
    reason: str = Field(..., min_length=3, max_length=500)
    cancel_appointment_too: bool = True


@router.get("/config")
def get_payment_gateway_config():
    """Return gateway readiness (never exposes secrets) and cancellation/refund policy."""
    return PaymentService.get_gateway_config()


@router.get("/quote")
def get_appointment_fee_quote(
    hospital_id: int = Query(...),
    doctor_id: int = Query(...),
    slot_id: Optional[int] = Query(None),
    appointment_type: str = Query("General Consultation"),
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    """Compute consultation fee breakdown from real DB doctor/service rates."""
    try:
        return PaymentService.compute_fee_quote(
            db,
            hospital_id=hospital_id,
            doctor_id=doctor_id,
            slot_id=slot_id,
            appointment_type=appointment_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/orders")
def create_appointment_payment_order(
    payload: CreateOrderPayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    """
    Create a payment order (Razorpay if configured) or book directly via PAY_AT_HOSPITAL.
    Never simulates fake online payment confirmation.
    """
    try:
        return PaymentService.create_payment_order(
            db,
            patient=current_patient,
            hospital_id=payload.hospital_id,
            doctor_id=payload.doctor_id,
            slot_id=payload.slot_id,
            appointment_type=payload.appointment_type,
            symptoms=payload.symptoms,
            requirement=payload.requirement,
            payment_mode=payload.payment_mode,
            payment_method=payload.payment_method,
            use_sandbox=payload.use_sandbox,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/verify")
def verify_online_payment(
    payload: VerifyPaymentPayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    """Verify Razorpay HMAC signature + gateway payment status before confirming booking."""
    try:
        return PaymentService.verify_razorpay_payment(
            db,
            patient=current_patient,
            gateway_order_id=payload.gateway_order_id,
            gateway_payment_id=payload.gateway_payment_id,
            gateway_signature=payload.gateway_signature,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/sandbox/complete")
def complete_sandbox_online_payment(
    payload: SandboxCompletePayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    """Complete interactive Sandbox Checkout (UPI / Net Banking / Card / Wallet) and book appointment."""
    try:
        return PaymentService.complete_sandbox_online_payment(
            db,
            patient=current_patient,
            order_code=payload.order_code,
            payment_method=payload.payment_method,
            payment_reference=payload.payment_reference,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default="", alias="X-Razorpay-Signature"),
    db: Session = Depends(get_db),
):
    """Verified Razorpay webhook handler for reliable capture/failure/refund reconciliation."""
    raw = await request.body()
    try:
        return PaymentService.handle_razorpay_webhook(db, raw_body=raw, signature=x_razorpay_signature)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/history")
def get_patient_payment_history(
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    """Return full transaction, receipt, and refund history for the signed-in patient."""
    txs = (
        db.query(PaymentTransaction)
        .options(
            joinedload(PaymentTransaction.hospital),
            joinedload(PaymentTransaction.doctor),
            joinedload(PaymentTransaction.appointment),
        )
        .filter(PaymentTransaction.patient_id == current_patient.id)
        .order_by(PaymentTransaction.id.desc())
        .all()
    )
    receipts_by_tx = {
        r.transaction_id: r
        for r in db.query(PaymentReceipt).filter(PaymentReceipt.patient_id == current_patient.id).all()
    }
    refunds_by_tx: dict[int, list] = {}
    for rf in db.query(RefundRecord).filter(RefundRecord.patient_id == current_patient.id).order_by(RefundRecord.id.desc()).all():
        refunds_by_tx.setdefault(rf.transaction_id, []).append({
            "refund_code": rf.refund_code,
            "requested_amount": rf.requested_amount,
            "refunded_amount": rf.refunded_amount,
            "eligibility_status": rf.eligibility_status,
            "status": rf.status,
            "reason": rf.reason,
            "created_at": rf.created_at.isoformat() if rf.created_at else None,
        })

    rows = []
    for tx in txs:
        item = PaymentService.serialize_transaction(tx, receipt=receipts_by_tx.get(tx.id))
        item["refunds"] = refunds_by_tx.get(tx.id, [])
        item["refund_eligibility"] = PaymentService.evaluate_refund_eligibility(db, tx=tx)
        rows.append(item)
    return {"transactions": rows, "total": len(rows)}


@router.get("/receipt/{transaction_id}")
def get_payment_receipt(
    transaction_id: int,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    tx = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.id == transaction_id, PaymentTransaction.patient_id == current_patient.id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    rec = db.query(PaymentReceipt).filter(PaymentReceipt.transaction_id == tx.id).first()
    if not rec:
        rec = PaymentService._generate_receipt(db, tx=tx, apt=tx.appointment, patient=current_patient)
    return PaymentService.serialize_transaction(tx, receipt=rec)["receipt"]


@router.post("/refund")
def submit_refund_request(
    payload: RefundRequestPayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    """Evaluate eligibility and process refund request on eligible online transactions."""
    try:
        return PaymentService.request_refund(
            db,
            patient=current_patient,
            transaction_id=payload.transaction_id,
            reason=payload.reason,
            cancel_appointment_too=payload.cancel_appointment_too,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
