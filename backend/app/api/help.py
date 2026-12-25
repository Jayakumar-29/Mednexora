import json
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_optional_patient, get_current_user
from app.database.session import get_db
from app.models.appointment import HelpRequest, Appointment, AppointmentStatus
from app.models.hospital import Hospital
from app.models.user import Patient, User, Doctor
from app.schemas.appointment import (
    HelpRequestCreate, HelpRequestOut, AIHelpDeskChatRequest, AIHelpDeskChatResponse
)
from app.services.hospital_ai_assistant import HospitalAIAssistant

router = APIRouter(prefix="/help", tags=["AI Help Desk & Customer Care"])


@router.get("/topics")
def get_help_topics():
    """Small, dependency-free help centre used by the patient dashboard."""
    return [
        {"id": "booking", "title": "Booking and confirmation", "answer": "Choose a doctor and an available time. A confirmation code and queue token are issued only after the database confirms the slot."},
        {"id": "changes", "title": "Cancel or change an appointment", "answer": "Open My Appointments to cancel an upcoming booking. The released time becomes available again for other patients."},
        {"id": "arrival", "title": "Hospital arrival and queue", "answer": "Carry the confirmation code to the hospital. Queue timings are estimates and can change when urgent cases are prioritised."},
        {"id": "emergency", "title": "Medical emergency", "answer": "For severe symptoms or an immediate threat to life, call 108 or 112. Do not wait for an online booking."},
    ]


@router.post("/chat", response_model=AIHelpDeskChatResponse)
def ai_help_desk_chat(
    payload: AIHelpDeskChatRequest,
    patient: Optional[Patient] = Depends(get_optional_patient),
    db: Session = Depends(get_db)
):
    """
    AI Help Desk Conversation Engine powered by HospitalAIAssistant:
    Answers patient questions about appointments, free slots, waiting times,
    hospital details, and emergency triage across 29 Indian languages.
    """
    ai_res = HospitalAIAssistant.chat(
        message=payload.message,
        db=db,
        patient=patient,
        history=payload.conversation_history,
        context={"language": payload.language} if payload.language else None,
    )
    quick_actions = [
        {"label": action, "action": "CALL_108" if "108" in action else "ASK_FOLLOWUP"}
        for action in ai_res.get("suggested_actions", [])[:3]
    ]
    if not quick_actions:
        quick_actions = [{"label": "Connect to Receptionist", "action": "REQUEST_HUMAN"}]

    return AIHelpDeskChatResponse(
        response=ai_res["reply"],
        intent=ai_res.get("detected_intent", "HOSPITAL_ASSISTANCE").lower(),
        suggest_human_handoff=bool(ai_res.get("is_emergency")),
        quick_actions=quick_actions,
    )


@router.post("/request-human", response_model=HelpRequestOut)
def request_human_handoff(
    payload: HelpRequestCreate,
    patient: Optional[Patient] = Depends(get_optional_patient),
    db: Session = Depends(get_db)
):
    """
    Creates a formal Help Request ticket for human receptionist / customer care.
    Generates an automated AI summary of patient problem to save staff time.
    """
    # AI Summary generation
    summary = f"Patient inquiry: {payload.topic}. Details: {payload.message[:200]}"
    if payload.ai_conversation:
        summary += " (Derived from AI help desk chat conversation)"

    help_req = HelpRequest(
        patient_id=patient.id if patient else None,
        category=payload.category,
        topic=payload.topic,
        message=payload.message,
        priority=payload.priority,
        status="OPEN",
        ai_summary=summary,
        ai_conversation=payload.ai_conversation,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    db.add(help_req)
    db.commit()
    db.refresh(help_req)

    return help_req


@router.get("/tickets", response_model=List[HelpRequestOut])
def list_help_tickets(
    status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Lists help requests for the Customer Care / Receptionist panel."""
    query = db.query(HelpRequest)
    if status:
        query = query.filter(HelpRequest.status == status.upper())

    return query.order_by(HelpRequest.created_at.desc()).all()


@router.post("/respond/{ticket_id}")
def respond_to_ticket(
    ticket_id: int,
    staff_response: str,
    new_status: str = "RESOLVED",
    staff_name: str = "Front Desk Officer",
    db: Session = Depends(get_db)
):
    """Staff responses to customer care request."""
    ticket = db.query(HelpRequest).filter(HelpRequest.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")

    ticket.staff_response = staff_response
    ticket.status = new_status.upper()
    ticket.assigned_staff = staff_name
    ticket.updated_at = datetime.now(timezone.utc)
    db.commit()

    return {"success": True, "message": "Ticket updated successfully.", "ticket_id": ticket.id, "status": ticket.status}
