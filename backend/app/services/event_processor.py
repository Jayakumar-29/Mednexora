"""
MedNexora Real-Time Queue Event Processor.
Processes clinical queue transitions, emergency insertions, doctor availability shifts,
and emits real-time Server-Sent Events (SSE) to connected patient and doctor portals.
"""
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
import json
import logging
import asyncio
from sqlalchemy.orm import Session

from app.models.appointment import (
    Appointment, AppointmentQueue, AppointmentStatus, DoctorAvailability,
    DoctorStatus, EmergencyCase, EmergencyArrivalStatus, EmergencyPriority,
    QueueEvent, QueueEventType, WaitingTimeActual, WaitingTimePrediction
)
from app.models.user import Doctor
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine

logger = logging.getLogger(__name__)


class QueueEventBus:
    """
    In-memory async pub-sub bus for real-time queue synchronization and SSE.
    """
    _subscribers: Dict[int, List[asyncio.Queue]] = {}

    @classmethod
    def subscribe(cls, appointment_id: int) -> asyncio.Queue:
        q = asyncio.Queue()
        if appointment_id not in cls._subscribers:
            cls._subscribers[appointment_id] = []
        cls._subscribers[appointment_id].append(q)
        return q

    @classmethod
    def unsubscribe(cls, appointment_id: int, q: asyncio.Queue):
        if appointment_id in cls._subscribers:
            if q in cls._subscribers[appointment_id]:
                cls._subscribers[appointment_id].remove(q)
            if not cls._subscribers[appointment_id]:
                del cls._subscribers[appointment_id]

    @classmethod
    async def publish(cls, appointment_id: int, payload: Dict[str, Any]):
        if appointment_id in cls._subscribers:
            for q in cls._subscribers[appointment_id]:
                await q.put(payload)


class QueueEventProcessor:
    """
    Transactional processor for all queue transitions and dynamic recalculations.
    """

    @classmethod
    def process_event(
        cls,
        db: Session,
        event_type: str,
        doctor_id: int,
        appointment_id: Optional[int] = None,
        hospital_id: Optional[int] = None,
        payload: Optional[Dict[str, Any]] = None,
        event_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Executes transactional state changes, records QueueEvent,
        and recalculates waiting times for affected appointments.
        """
        if event_time is None:
            event_time = datetime.now(timezone.utc)
        if payload is None:
            payload = {}

        event_type_str = str(event_type).upper()
        affected_appointment_ids: List[int] = []

        try:
            # 1. Dispatch Event Type
            if event_type_str == QueueEventType.DOCTOR_STARTED_SESSION.value:
                cls._handle_doctor_started(db, doctor_id, event_time, payload)

            elif event_type_str == QueueEventType.PATIENT_CHECKED_IN.value:
                if appointment_id:
                    cls._handle_patient_checked_in(db, appointment_id, event_time)
                    affected_appointment_ids.append(appointment_id)

            elif event_type_str == QueueEventType.CONSULTATION_STARTED.value:
                if appointment_id:
                    cls._handle_consultation_started(db, appointment_id, doctor_id, event_time)
                    affected_appointment_ids.append(appointment_id)

            elif event_type_str == QueueEventType.CONSULTATION_COMPLETED.value:
                if appointment_id:
                    cls._handle_consultation_completed(db, appointment_id, event_time, payload)
                    affected_appointment_ids.append(appointment_id)

            elif event_type_str == QueueEventType.PATIENT_CANCELLED.value:
                if appointment_id:
                    cls._handle_patient_cancelled(db, appointment_id, event_time, payload)
                    affected_appointment_ids.append(appointment_id)

            elif event_type_str == QueueEventType.PATIENT_NO_SHOW.value:
                if appointment_id:
                    cls._handle_patient_no_show(db, appointment_id, event_time, payload)
                    affected_appointment_ids.append(appointment_id)

            elif event_type_str in [QueueEventType.EMERGENCY_ADDED.value, QueueEventType.EMERGENCY_PRIORITIZED.value]:
                cls._handle_emergency_added(db, doctor_id, payload, event_time)

            elif event_type_str == QueueEventType.EMERGENCY_COMPLETED.value:
                cls._handle_emergency_completed(db, doctor_id, payload, event_time)

            elif event_type_str == QueueEventType.DOCTOR_DELAY_RECORDED.value:
                delay_mins = float(payload.get("delay_minutes", 15.0))
                cls._handle_doctor_delay(db, doctor_id, delay_mins, event_time)

            elif event_type_str == QueueEventType.DOCTOR_BREAK_STARTED.value:
                cls._handle_doctor_break(db, doctor_id, True, event_time)

            elif event_type_str == QueueEventType.DOCTOR_BREAK_ENDED.value:
                cls._handle_doctor_break(db, doctor_id, False, event_time)

            # Re-order and compact queue for this doctor
            cls._reorder_queue(db, doctor_id)

            # 2. Record Immutable Event Log
            q_event = QueueEvent(
                event_type=event_type_str,
                doctor_id=doctor_id,
                hospital_id=hospital_id,
                appointment_id=appointment_id,
                payload_json=json.dumps(payload),
                timestamp=event_time
            )
            db.add(q_event)
            db.commit()

            # 3. Recalculate predictions for all active waiting appointments for this doctor
            active_waiting = db.query(Appointment).filter(
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_([
                    AppointmentStatus.WAITING.value,
                    AppointmentStatus.CONFIRMED.value
                ])
            ).all()

            updated_predictions = {}
            for apt in active_waiting:
                pred = HybridWaitingTimeEngine.predict(
                    db=db,
                    appointment_id=apt.id,
                    persist_prediction=True,
                    current_time=event_time
                )
                updated_predictions[apt.id] = pred

                # Async publish to SSE subscribers
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(QueueEventBus.publish(apt.id, pred))
                except RuntimeError:
                    pass

            return {
                "status": "success",
                "event_type": event_type_str,
                "doctor_id": doctor_id,
                "appointment_id": appointment_id,
                "recalculated_count": len(updated_predictions),
                "predictions": updated_predictions
            }

        except Exception as e:
            db.rollback()
            logger.error(f"Error processing queue event {event_type_str}: {e}", exc_info=True)
            raise e

    # --- Internal Event Handlers ---

    @classmethod
    def _handle_doctor_started(cls, db: Session, doctor_id: int, now: datetime, payload: Dict):
        today = now.date()
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == today
        ).first()
        if avail:
            avail.status = DoctorStatus.AVAILABLE.value

    @classmethod
    def _handle_patient_checked_in(cls, db: Session, appointment_id: int, now: datetime):
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if apt:
            apt.status = AppointmentStatus.WAITING.value
            apt.actual_arrival_time = now

            # Ensure entry in AppointmentQueue
            q_entry = db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == appointment_id).first()
            if not q_entry:
                # count existing queue
                pos = db.query(AppointmentQueue).join(Appointment).filter(
                    Appointment.doctor_id == apt.doctor_id,
                    Appointment.status.in_([AppointmentStatus.WAITING.value, AppointmentStatus.IN_CONSULTATION.value])
                ).count() + 1
                q_entry = AppointmentQueue(
                    appointment_id=appointment_id,
                    token=f"T-{appointment_id}",
                    queue_position=pos,
                    estimated_wait_minutes=pos * 20,
                    queue_status="WAITING",
                    checked_in_at=now
                )
                db.add(q_entry)
            else:
                q_entry.queue_status = "WAITING"
                q_entry.checked_in_at = now

    @classmethod
    def _handle_consultation_started(cls, db: Session, appointment_id: int, doctor_id: int, now: datetime):
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if apt:
            apt.status = AppointmentStatus.IN_CONSULTATION.value
            apt.actual_consultation_start = now

            # Calculate actual waiting time before consultation started
            if apt.actual_arrival_time:
                wait_mins = max(0.0, (now - apt.actual_arrival_time).total_seconds() / 60.0)
            elif apt.scheduled_at:
                wait_mins = max(0.0, (now - apt.scheduled_at).total_seconds() / 60.0)
            else:
                wait_mins = 0.0
            apt.actual_wait_minutes = round(wait_mins, 2)

            q_entry = db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == appointment_id).first()
            if q_entry:
                q_entry.queue_status = "IN_CONSULTATION"
                q_entry.estimated_wait_minutes = 0

    @classmethod
    def _handle_consultation_completed(cls, db: Session, appointment_id: int, now: datetime, payload: Dict):
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if apt:
            apt.status = AppointmentStatus.COMPLETED.value
            apt.actual_consultation_end = now

            if apt.actual_consultation_start:
                duration = max(1.0, (now - apt.actual_consultation_start).total_seconds() / 60.0)
                apt.actual_duration_minutes = round(duration, 2)
            else:
                apt.actual_duration_minutes = float(payload.get("actual_duration", 20.0))

            # Record in WaitingTimeActual for ML error evaluation
            actual_wait = apt.actual_wait_minutes or 0.0
            last_pred = db.query(WaitingTimePrediction).filter(
                WaitingTimePrediction.appointment_id == appointment_id
            ).order_by(WaitingTimePrediction.created_at.desc()).first()

            pred_error = round(actual_wait - last_pred.predicted_wait_minutes, 2) if last_pred else None

            actual_record = WaitingTimeActual(
                appointment_id=appointment_id,
                doctor_id=apt.doctor_id,
                scheduled_time=apt.scheduled_at,
                actual_consultation_start=apt.actual_consultation_start or now,
                actual_consultation_end=now,
                actual_wait_minutes=actual_wait,
                actual_consultation_duration=apt.actual_duration_minutes,
                prediction_id=last_pred.id if last_pred else None,
                prediction_error=pred_error,
                created_at=now
            )
            db.add(actual_record)

            # Remove from active queue
            q_entry = db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == appointment_id).first()
            if q_entry:
                db.delete(q_entry)

    @classmethod
    def _handle_patient_cancelled(cls, db: Session, appointment_id: int, now: datetime, payload: Dict):
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if apt:
            apt.status = AppointmentStatus.CANCELLED.value
            q_entry = db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == appointment_id).first()
            if q_entry:
                db.delete(q_entry)

    @classmethod
    def _handle_patient_no_show(cls, db: Session, appointment_id: int, now: datetime, payload: Dict):
        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if apt:
            apt.status = AppointmentStatus.NO_SHOW.value
            q_entry = db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == appointment_id).first()
            if q_entry:
                db.delete(q_entry)

    @classmethod
    def _handle_emergency_added(cls, db: Session, doctor_id: int, payload: Dict, now: datetime):
        today = now.date()
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == today
        ).first()
        if avail:
            avail.status = DoctorStatus.EMERGENCY_DUTY.value

    @classmethod
    def _handle_emergency_completed(cls, db: Session, doctor_id: int, payload: Dict, now: datetime):
        today = now.date()
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == today
        ).first()
        if avail:
            avail.status = DoctorStatus.AVAILABLE.value

    @classmethod
    def _handle_doctor_delay(cls, db: Session, doctor_id: int, delay_mins: float, now: datetime):
        # Logged in queue events; features service picks up the doctor delay
        pass

    @classmethod
    def _handle_doctor_break(cls, db: Session, doctor_id: int, is_start: bool, now: datetime):
        today = now.date()
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == today
        ).first()
        if avail:
            avail.status = DoctorStatus.UNAVAILABLE.value if is_start else DoctorStatus.AVAILABLE.value

    @classmethod
    def _reorder_queue(cls, db: Session, doctor_id: int):
        """
        Compacts queue positions sequentially starting from 1 for waiting patients.
        """
        waiting_entries = db.query(AppointmentQueue).join(
            Appointment, Appointment.id == AppointmentQueue.appointment_id
        ).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_([AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value])
        ).order_by(AppointmentQueue.queue_position.asc()).all()

        pos = 1
        for entry in waiting_entries:
            entry.queue_position = pos
            pos += 1
