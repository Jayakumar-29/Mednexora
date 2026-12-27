"""
MedNexora Schedule Baseline Fallback Estimator.
Operationally grounded, transparent, deterministic calculation.
"""
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
import json
import logging
from sqlalchemy.orm import Session

from app.models.appointment import (
    Appointment, AppointmentQueue, AppointmentStatus, DoctorAvailability,
    DoctorStatus, EmergencyCase, EmergencyArrivalStatus
)
from app.models.user import Doctor
from app.ai.waiting_time.features import FeatureEngineeringService, APPOINTMENT_TYPE_DEFAULT_MINUTES

logger = logging.getLogger(__name__)


class BaselineWaitTimeEstimator:
    """
    Transparent, deterministic rule-based scheduling estimate that does not
    claim ML/DL inference when models are uncalibrated or data is insufficient.
    """

    DISCLAIMER = "Estimated — not guaranteed"
    MODEL_TYPE = "SCHEDULE_BASELINE"
    VERSION = "v1.0-deterministic"

    @classmethod
    def calculate_estimate(
        cls,
        db: Session,
        appointment_id: int,
        current_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Computes the operationally grounded schedule baseline estimate.
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not apt or not apt.doctor_id:
            return {
                "estimated_wait_minutes": 15.0,
                "predicted_consultation_start": (current_time + timedelta(minutes=15)).isoformat(),
                "expected_preceding_completion": (current_time + timedelta(minutes=15)).isoformat(),
                "model_type": cls.MODEL_TYPE,
                "model_version": cls.VERSION,
                "confidence_interval_low": 10.0,
                "confidence_interval_high": 25.0,
                "patients_ahead": 0,
                "top_factors": ["Default schedule assumption (Doctor record missing)"],
                "disclaimer": cls.DISCLAIMER,
                "is_synthetic": False,
                "is_ml": False,
            }

        doctor_id = apt.doctor_id
        target_date = apt.scheduled_at.date() if apt.scheduled_at else current_time.date()

        # Doctor Availability
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == target_date
        ).first()

        base_duration = avail.consultation_minutes if avail else 20
        type_durations = APPOINTMENT_TYPE_DEFAULT_MINUTES.copy()
        if avail and avail.consultation_durations_json:
            try:
                loaded = json.loads(avail.consultation_durations_json)
                if isinstance(loaded, dict):
                    type_durations.update(loaded)
            except Exception:
                pass

        target_duration = type_durations.get(apt.appointment_type, base_duration)

        # Queue Entry
        target_entry = db.query(AppointmentQueue).filter(
            AppointmentQueue.appointment_id == appointment_id
        ).first()

        target_pos = target_entry.queue_position if target_entry else 1

        # Preceding active appointments on the same day (CONFIRMED, WAITING, IN_CONSULTATION)
        day_start = datetime.combine(target_date, datetime.min.time())
        day_end = day_start + timedelta(days=1)
        same_day_active = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.id != appointment_id,
            Appointment.scheduled_at >= day_start,
            Appointment.scheduled_at < day_end,
            Appointment.status.in_([
                AppointmentStatus.CONFIRMED.value,
                AppointmentStatus.WAITING.value,
                AppointmentStatus.IN_CONSULTATION.value,
            ]),
        ).all()

        preceding_apts = []
        if apt.status != AppointmentStatus.IN_CONSULTATION.value:
            for other in same_day_active:
                other_q = db.query(AppointmentQueue).filter(
                    AppointmentQueue.appointment_id == other.id
                ).first()
                if other.status == AppointmentStatus.IN_CONSULTATION.value:
                    preceding_apts.append(other)
                elif target_entry and other_q and other_q.queue_position != target_pos:
                    if other_q.queue_position < target_pos:
                        preceding_apts.append(other)
                elif other.scheduled_at and apt.scheduled_at and other.scheduled_at < apt.scheduled_at:
                    preceding_apts.append(other)
                elif other.scheduled_at == apt.scheduled_at and other.id < apt.id:
                    preceding_apts.append(other)

        patients_ahead_count = len(preceding_apts)
        measured_details = FeatureEngineeringService.get_measured_consultation_details(
            db,
            doctor_id=doctor_id,
            hospital_id=apt.hospital_id,
            department=apt.department,
            appointment_type=apt.appointment_type,
            doctor_base_minutes=base_duration,
        )
        dataset_avg = float(measured_details["avg_duration"])

        # Sum expected duration of patients waiting/confirmed ahead (excluding active IN_CONSULTATION handled below)
        queue_expected_minutes = 0.0
        for p_apt in preceding_apts:
            if p_apt.status in (AppointmentStatus.WAITING.value, AppointmentStatus.CONFIRMED.value):
                if measured_details["is_measured"]:
                    dur = dataset_avg
                elif p_apt.appointment_type in type_durations:
                    dur = float(type_durations[p_apt.appointment_type])
                else:
                    dur = FeatureEngineeringService.get_dataset_avg_duration(
                        department=p_apt.department,
                        appointment_type=p_apt.appointment_type,
                        doctor_base_minutes=base_duration,
                    )
                queue_expected_minutes += dur

        # Active consultation remaining time
        active_apt = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status == AppointmentStatus.IN_CONSULTATION.value
        ).first()

        active_remaining_minutes = 0.0
        active_elapsed = 0.0
        top_factors = []

        if active_apt:
            active_expected_dur = type_durations.get(active_apt.appointment_type, base_duration)
            if active_apt.actual_consultation_start:
                active_elapsed = (current_time.replace(tzinfo=None) - active_apt.actual_consultation_start).total_seconds() / 60.0
                if active_elapsed >= active_expected_dur:
                    # Overrun: dynamic incremental addition
                    overrun = active_elapsed - active_expected_dur
                    active_remaining_minutes = max(3.0, 5.0)  # estimate ~5 mins to wrap up
                    top_factors.append(f"Current consultation running {int(overrun)} min longer than scheduled")
                else:
                    active_remaining_minutes = max(2.0, active_expected_dur - active_elapsed)
            else:
                active_remaining_minutes = active_expected_dur / 2.0
            queue_expected_minutes += active_remaining_minutes
            top_factors.append(f"Consultation currently in progress (~{int(active_remaining_minutes)}m remaining)")

        # Doctor lateness
        if avail:
            try:
                sh, sm = map(int, avail.start_time.split(":"))
                sched_start = datetime.combine(target_date, datetime.min.time()).replace(hour=sh, minute=sm)
                cur_naive = current_time.replace(tzinfo=None)
                if cur_naive > sched_start and (patients_ahead_count > 0 or active_apt is None):
                    # Check if doctor has started session
                    if avail.status != DoctorStatus.AVAILABLE.value and avail.status != DoctorStatus.IN_CONSULTATION.value:
                        lateness = max(0.0, (cur_naive - sched_start).total_seconds() / 60.0)
                        if lateness > 5:
                            top_factors.append(f"Doctor started shift {int(lateness)} min later than scheduled")
            except Exception:
                pass

        # Emergency delay
        active_emergencies = db.query(EmergencyCase).filter(
            EmergencyCase.assigned_doctor_id == doctor_id,
            EmergencyCase.arrival_status.in_([
                EmergencyArrivalStatus.INCOMING.value,
                EmergencyArrivalStatus.ARRIVED.value,
                EmergencyArrivalStatus.TRIAGED.value
            ])
        ).count()

        emergency_delay = 0.0
        if active_emergencies > 0:
            emergency_delay = active_emergencies * 25.0  # standard emergency triage allocation
            queue_expected_minutes += emergency_delay
            top_factors.append(f"Doctor responding to {active_emergencies} critical emergency patient(s)")

        if patients_ahead_count > 0:
            top_factors.append(f"{patients_ahead_count} patient(s) ahead in queue")
        elif not active_apt and active_emergencies == 0:
            top_factors.append("You are next in line; room is available")

        # Bounds check
        final_estimate = max(0.0, round(queue_expected_minutes, 1))

        # Projected timestamps
        projected_start = current_time + timedelta(minutes=final_estimate)
        expected_preceding = projected_start

        # Prediction interval (heuristic 20% margin for baseline)
        margin = max(3.0, round(final_estimate * 0.20, 1))
        ci_low = max(0.0, round(final_estimate - margin, 1))
        ci_high = round(final_estimate + margin + 2.0, 1)

        return {
            "estimated_wait_minutes": final_estimate,
            "avg_time": dataset_avg,
            "predicted_consultation_start": projected_start.isoformat(),
            "expected_preceding_completion": expected_preceding.isoformat(),
            "model_type": cls.MODEL_TYPE,
            "model_version": cls.VERSION,
            "confidence_interval_low": ci_low,
            "confidence_interval_high": ci_high,
            "patients_ahead": patients_ahead_count,
            "top_factors": top_factors,
            "disclaimer": cls.DISCLAIMER,
            "is_synthetic": False,
            "is_ml": False,
        }
