"""
AI Personal Health Assistant REST API (`/api/patient-assistant`).
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_patient
from app.database.session import get_db
from app.models.patient_portal import AIConversation, AIMessage
from app.models.user import Patient
from app.services.personal_health_assistant_service import (
    PersonalHealthAssistantService,
    SUGGESTED_QUESTIONS,
)

router = APIRouter(prefix="/patient-assistant", tags=["AI Personal Health Assistant"])


class ChatSendPayload(BaseModel):
    conversation_id: Optional[int] = None
    message: str = Field(..., min_length=1, max_length=2000)
    language: Optional[str] = "en"
    use_patient_context: Optional[bool] = None


class PrepareConsultationPayload(BaseModel):
    reported_concerns: Optional[str] = None
    conversation_id: Optional[int] = None
    share_with_doctor_id: Optional[int] = None


@router.get("/conversations")
def list_conversations(
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AIConversation)
        .filter(AIConversation.patient_id == current_patient.id)
        .order_by(AIConversation.updated_at.desc(), AIConversation.id.desc())
        .all()
    )
    return {
        "consent_ai_history": bool(getattr(current_patient, "consent_ai_history", False)),
        "suggested_questions": SUGGESTED_QUESTIONS,
        "conversations": [
            {
                "id": c.id,
                "title": c.title,
                "language": c.language,
                "use_patient_context": c.use_patient_context,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in rows
        ],
    }


@router.post("/conversations")
def create_new_conversation(
    title: str = "New Health Consultation",
    language: str = "en",
    use_patient_context: bool = False,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    conv = AIConversation(
        patient_id=current_patient.id,
        title=title.strip() or "New Health Consultation",
        language=language,
        use_patient_context=bool(use_patient_context and getattr(current_patient, "consent_ai_history", False)),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": conv.id,
        "title": conv.title,
        "language": conv.language,
        "use_patient_context": conv.use_patient_context,
        "messages": [],
    }


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: int,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    conv = db.query(AIConversation).filter(
        AIConversation.id == conversation_id,
        AIConversation.patient_id == current_patient.id,
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = (
        db.query(AIMessage)
        .filter(AIMessage.conversation_id == conv.id)
        .order_by(AIMessage.id.asc())
        .all()
    )
    return {
        "id": conv.id,
        "title": conv.title,
        "language": conv.language,
        "use_patient_context": conv.use_patient_context,
        "messages": [PersonalHealthAssistantService.serialize_message(m) for m in msgs],
    }


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    conv = db.query(AIConversation).filter(
        AIConversation.id == conversation_id,
        AIConversation.patient_id == current_patient.id,
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"success": True}


@router.post("/chat")
def send_personal_assistant_message(
    payload: ChatSendPayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    try:
        return PersonalHealthAssistantService.send_message(
            db,
            patient=current_patient,
            conversation_id=payload.conversation_id,
            message=payload.message,
            language=payload.language,
            use_patient_context=payload.use_patient_context,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/prepare-consultation")
def prepare_for_my_consultation(
    payload: PrepareConsultationPayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    try:
        return PersonalHealthAssistantService.prepare_consultation_summary(
            db,
            patient=current_patient,
            reported_concerns=payload.reported_concerns,
            conversation_id=payload.conversation_id,
            share_with_doctor_id=payload.share_with_doctor_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
