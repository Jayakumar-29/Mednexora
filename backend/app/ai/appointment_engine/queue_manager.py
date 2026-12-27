from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.models.appointment import (
    Appointment, AppointmentQueue, AppointmentStatus, AppointmentHistory
)


class QueueManager:
    """
    Manages token numbering, live consultation queue progression,
    and priority handling for emergency clinical delays.
    """

    @classmethod
    def generate_token(cls, db: Session, hospital_id: int, date_obj) -> str:
        """
        Generates a sequential daily queue token per hospital starting from 1
        each calendar day (e.g., '1', '2', ..., '10'), resetting to '1' on the next day.
        """
        start_of_day = datetime.combine(date_obj, datetime.min.time())
        end_of_day = datetime.combine(date_obj, datetime.max.time())
        rows = (
            db.query(AppointmentQueue.token)
            .join(Appointment, AppointmentQueue.appointment_id == Appointment.id)
            .filter(
                Appointment.hospital_id == hospital_id,
                Appointment.scheduled_at >= start_of_day,
                Appointment.scheduled_at <= end_of_day,
            )
            .all()
        )
        max_seq = 0
        for (tok,) in rows:
            t = str(tok or "").strip()
            if t.isdigit():
                val = int(t)
                if val > max_seq:
                    max_seq = val
        return str(max_seq + 1)

    @classmethod
    def assign_queue_position(
        cls,
        db: Session,
        appointment: Appointment
    ) -> AppointmentQueue:
        """
        Calculates queue position and creates or updates queue entry.
        """
        existing = db.query(AppointmentQueue).filter(
            AppointmentQueue.appointment_id == appointment.id
        ).first()

        if existing:
            return existing

        # Count how many currently in waiting queue for this doctor
        pos = db.query(AppointmentQueue).join(Appointment).filter(
            Appointment.doctor_id == appointment.doctor_id,
            Appointment.status.in_([AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value])
        ).count() + 1

        token = cls.generate_token(db, appointment.hospital_id or 1, appointment.scheduled_at.date())

        queue_entry = AppointmentQueue(
            appointment_id=appointment.id,
            token=token,
            queue_position=pos,
            estimated_wait_minutes=pos * 20,
            queue_status="WAITING",
            checked_in_at=datetime.now(timezone.utc)
        )
        db.add(queue_entry)
        db.commit()
        db.refresh(queue_entry)
        return queue_entry

    @classmethod
    def advance_queue(
        cls,
        db: Session,
        doctor_id: int,
        action: str,  # "CALL_NEXT", "START_CONSULTATION", "COMPLETE", "MARK_NO_SHOW", "EMERGENCY_DELAY"
        appointment_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Advances the doctor's queue state safely.
        """
        now = datetime.now(timezone.utc)

        if action == "CALL_NEXT" or action == "START_CONSULTATION":
            # If there's an ongoing consultation, complete it or flag
            active = db.query(Appointment).filter(
                Appointment.doctor_id == doctor_id,
                Appointment.status == AppointmentStatus.IN_CONSULTATION.value
            ).first()

            target_apt = None
            if appointment_id:
                target_apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
            else:
                target_apt = db.query(Appointment).join(AppointmentQueue).filter(
                    Appointment.doctor_id == doctor_id,
                    Appointment.status.in_([AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value])
                ).order_by(AppointmentQueue.queue_position.asc()).first()

            if not target_apt:
                return {"success": False, "message": "No patients currently waiting in queue."}

            if active and active.id != target_apt.id:
                active.status = AppointmentStatus.COMPLETED.value
                db.add(AppointmentHistory(
                    appointment_id=active.id,
                    status="COMPLETED",
                    note="Automatically marked completed when next patient entered."
                ))

            target_apt.status = AppointmentStatus.IN_CONSULTATION.value
            if target_apt.queue_entry:
                target_apt.queue_entry.queue_status = "IN_CONSULTATION"

            db.add(AppointmentHistory(
                appointment_id=target_apt.id,
                status="IN_CONSULTATION",
                note="Doctor started consultation."
            ))
            db.commit()
            return {"success": True, "message": f"Patient {target_apt.appointment_code} called into consultation room.", "appointment_id": target_apt.id}

        elif action == "COMPLETE":
            target_apt = db.query(Appointment).filter(
                Appointment.id == appointment_id
            ).first() if appointment_id else db.query(Appointment).filter(
                Appointment.doctor_id == doctor_id,
                Appointment.status == AppointmentStatus.IN_CONSULTATION.value
            ).first()

            if not target_apt:
                return {"success": False, "message": "No active consultation to complete."}

            target_apt.status = AppointmentStatus.COMPLETED.value
            if target_apt.queue_entry:
                target_apt.queue_entry.queue_status = "COMPLETED"

            db.add(AppointmentHistory(
                appointment_id=target_apt.id,
                status="COMPLETED",
                note="Doctor concluded patient consultation."
            ))
            db.commit()
            return {"success": True, "message": f"Appointment {target_apt.appointment_code} completed successfully."}

        elif action == "MARK_NO_SHOW":
            if not appointment_id:
                return {"success": False, "message": "Appointment ID required for No-Show."}
            apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
            if apt:
                apt.status = AppointmentStatus.NO_SHOW.value
                if apt.queue_entry:
                    apt.queue_entry.queue_status = "NO_SHOW"
                db.add(AppointmentHistory(
                    appointment_id=apt.id,
                    status="NO_SHOW",
                    note="Patient did not arrive for scheduled slot."
                ))
                db.commit()
                return {"success": True, "message": "Marked as No-Show."}

        return {"success": False, "message": f"Unknown queue action: {action}"}
