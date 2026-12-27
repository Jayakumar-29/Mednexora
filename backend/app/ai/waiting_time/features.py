from datetime import datetime, date, time, timezone, timedelta
from functools import lru_cache
from typing import Dict, Any, List, Optional, Tuple
import json
import logging
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.appointment import (
    Appointment, AppointmentQueue, AppointmentStatus, AppointmentType,
    DoctorAvailability, DoctorBreak, DoctorLeave, DoctorStatus,
    EmergencyCase, EmergencyArrivalStatus, QueueEvent, QueueEventType
)
from app.models.user import Doctor, Patient
from app.models.hospital import Department

logger = logging.getLogger(__name__)


APPOINTMENT_TYPE_DEFAULT_MINUTES = {
    "General Consultation": 20,
    "Follow-up": 10,
    "Specialist Consultation": 25,
    "Detailed Consultation": 30,
}


class FeatureEngineeringService:
    """
    Collects, transforms, and standardizes multi-dimensional operational
    features for dynamic waiting-time prediction.
    Strictly operational and clinical scheduling telemetry; patient medical notes
    and private health information are NEVER passed into model feature vectors.
    """

    FEATURE_NAMES = [
        "patients_ahead",
        "queue_position",
        "doctor_scheduled_minutes_remaining",
        "doctor_delay_minutes",
        "is_doctor_emergency_duty",
        "is_consultation_in_progress",
        "current_consultation_elapsed_minutes",
        "hist_avg_consultation_duration",
        "recent_3_avg_duration",
        "emergency_cases_ahead",
        "completed_today_count",
        "cancelled_or_noshow_today_count",
        "scheduled_appointment_duration",
        "day_of_week",
        "hour_of_day",
        "minute_of_day",
        "doctor_workload_ratio",
    ]

    @classmethod
    @lru_cache(maxsize=1)
    def get_dataset_statistics(cls) -> Dict[str, Any]:
        """Compute cached consultation duration averages from the 3,101-record patient dataset."""
        try:
            from app.ai.waiting_time.synthetic_data_generator import SyntheticQueueDataGenerator

            df = SyntheticQueueDataGenerator.generate_chronological_dataset()
            by_dept = {
                str(k).lower(): round(float(v), 1)
                for k, v in df.groupby("department")["avg_time"].mean().items()
            }
            by_type = {
                str(k).lower(): round(float(v), 1)
                for k, v in df.groupby("appointment_type")["avg_time"].mean().items()
            }
            by_age_group = {
                str(k).lower(): round(float(v), 1)
                for k, v in df.groupby("age_group")["avg_time"].mean().items()
            }
            by_dept_type = {
                (str(d).lower(), str(t).lower()): round(float(v), 1)
                for (d, t), v in df.groupby(["department", "appointment_type"])["avg_time"].mean().items()
            }
            return {
                "total_records": int(len(df)),
                "overall_avg_time": round(float(df["avg_time"].mean()), 1),
                "overall_wait_time": round(float(df["waiting_time"].mean()), 1),
                "by_dept": by_dept,
                "by_type": by_type,
                "by_age_group": by_age_group,
                "by_dept_type": by_dept_type,
            }
        except Exception as exc:
            logger.warning("Could not compute dataset statistics, using defaults: %s", exc)
            return {
                "total_records": 0,
                "overall_avg_time": 18.0,
                "overall_wait_time": 14.0,
                "by_dept": {},
                "by_type": {},
                "by_age_group": {},
                "by_dept_type": {},
            }

    @classmethod
    def get_dataset_avg_duration(
        cls,
        department: Optional[str] = None,
        appointment_type: Optional[str] = None,
        patient_age: Optional[int] = None,
        doctor_base_minutes: Optional[float] = None,
    ) -> float:
        """Return calibrated average consultation duration using the patient dataset."""
        stats = cls.get_dataset_statistics()
        dept_l = (department or "").strip().lower()
        type_l = (appointment_type or "").strip().lower()

        duration = stats["overall_avg_time"]
        if (dept_l, type_l) in stats["by_dept_type"]:
            duration = stats["by_dept_type"][(dept_l, type_l)]
        elif dept_l in stats["by_dept"]:
            duration = stats["by_dept"][dept_l]
        elif type_l in stats["by_type"]:
            duration = stats["by_type"][type_l]
        elif appointment_type in APPOINTMENT_TYPE_DEFAULT_MINUTES:
            duration = float(APPOINTMENT_TYPE_DEFAULT_MINUTES[appointment_type])

        # Apply patient age-group calibration observed in the dataset
        if patient_age is not None:
            if patient_age < 18:
                duration *= 1.08
            elif patient_age <= 35:
                duration *= 0.96
            elif patient_age >= 60:
                duration *= 1.12

        if doctor_base_minutes and doctor_base_minutes > 0:
            duration = (0.65 * duration) + (0.35 * float(doctor_base_minutes))

        return round(max(8.0, float(duration)), 1)

    @classmethod
    def get_measured_consultation_details(
        cls,
        db: Optional[Session],
        *,
        doctor_id: Optional[int] = None,
        hospital_id: Optional[int] = None,
        department: Optional[str] = None,
        appointment_type: Optional[str] = None,
        patient_age: Optional[int] = None,
        doctor_base_minutes: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Measures average patient consultation duration from actual completed consultations
        ((actual_consultation_end - actual_consultation_start) or actual_duration_minutes).
        Falls back to hospital/department completed patients, then dataset/doctor baseline.
        """
        dataset_avg = cls.get_dataset_avg_duration(
            department=department,
            appointment_type=appointment_type,
            patient_age=patient_age,
            doctor_base_minutes=doctor_base_minutes,
        )
        if db is None:
            return {
                "avg_duration": dataset_avg,
                "recent_3_avg": dataset_avg,
                "sample_count": 0,
                "is_measured": False,
                "source": "dataset_fallback",
            }

        def _extract_durations(rows: List[Appointment]) -> List[float]:
            out: List[float] = []
            for row in rows:
                if row.actual_consultation_start and row.actual_consultation_end:
                    s_dt = row.actual_consultation_start.replace(tzinfo=None)
                    e_dt = row.actual_consultation_end.replace(tzinfo=None)
                    mins = (e_dt - s_dt).total_seconds() / 60.0
                    if 1.0 <= mins <= 180.0:
                        out.append(round(mins, 2))
                        continue
                if row.actual_duration_minutes is not None and 1.0 <= float(row.actual_duration_minutes) <= 180.0:
                    out.append(round(float(row.actual_duration_minutes), 2))
            return out

        if doctor_id:
            doc_completed = (
                db.query(Appointment)
                .filter(
                    Appointment.doctor_id == doctor_id,
                    Appointment.status == AppointmentStatus.COMPLETED.value,
                )
                .order_by(Appointment.actual_consultation_end.desc(), Appointment.id.desc())
                .limit(25)
                .all()
            )
            doc_durs = _extract_durations(doc_completed)
            if doc_durs:
                avg_d = round(sum(doc_durs) / len(doc_durs), 1)
                rec3 = round(sum(doc_durs[:3]) / len(doc_durs[:3]), 1)
                return {
                    "avg_duration": avg_d,
                    "recent_3_avg": rec3,
                    "sample_count": len(doc_durs),
                    "is_measured": True,
                    "source": "doctor_completed_patients",
                }

        if hospital_id:
            q_hosp = db.query(Appointment).filter(
                Appointment.hospital_id == hospital_id,
                Appointment.status == AppointmentStatus.COMPLETED.value,
            )
            if department:
                dept_rows = (
                    q_hosp.filter(Appointment.department == department)
                    .order_by(Appointment.actual_consultation_end.desc(), Appointment.id.desc())
                    .limit(25)
                    .all()
                )
                dept_durs = _extract_durations(dept_rows)
                if dept_durs:
                    avg_d = round(sum(dept_durs) / len(dept_durs), 1)
                    rec3 = round(sum(dept_durs[:3]) / len(dept_durs[:3]), 1)
                    return {
                        "avg_duration": avg_d,
                        "recent_3_avg": rec3,
                        "sample_count": len(dept_durs),
                        "is_measured": True,
                        "source": "department_completed_patients",
                    }
            hosp_rows = q_hosp.order_by(Appointment.actual_consultation_end.desc(), Appointment.id.desc()).limit(25).all()
            hosp_durs = _extract_durations(hosp_rows)
            if hosp_durs:
                avg_d = round(sum(hosp_durs) / len(hosp_durs), 1)
                rec3 = round(sum(hosp_durs[:3]) / len(hosp_durs[:3]), 1)
                return {
                    "avg_duration": avg_d,
                    "recent_3_avg": rec3,
                    "sample_count": len(hosp_durs),
                    "is_measured": True,
                    "source": "hospital_completed_patients",
                }

        return {
            "avg_duration": dataset_avg,
            "recent_3_avg": dataset_avg,
            "sample_count": 0,
            "is_measured": False,
            "source": "dataset_fallback",
        }

    @classmethod
    def get_measured_consultation_avg(
        cls,
        db: Optional[Session],
        *,
        doctor_id: Optional[int] = None,
        hospital_id: Optional[int] = None,
        department: Optional[str] = None,
        appointment_type: Optional[str] = None,
        patient_age: Optional[int] = None,
        doctor_base_minutes: Optional[float] = None,
    ) -> float:
        return float(
            cls.get_measured_consultation_details(
                db,
                doctor_id=doctor_id,
                hospital_id=hospital_id,
                department=department,
                appointment_type=appointment_type,
                patient_age=patient_age,
                doctor_base_minutes=doctor_base_minutes,
            )["avg_duration"]
        )

    @classmethod
    def extract_features_for_appointment(
        cls,
        db: Session,
        appointment_id: int,
        current_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Extracts full feature dictionary and numerical feature vector for an appointment.
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        apt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
        if not apt or not apt.doctor_id:
            return cls._empty_feature_set(current_time)

        doctor_id = apt.doctor_id
        target_date = apt.scheduled_at.date() if apt.scheduled_at else current_time.date()

        # 1. Doctor Availability and Schedule Telemetry
        avail = db.query(DoctorAvailability).filter(
            DoctorAvailability.doctor_id == doctor_id,
            DoctorAvailability.available_date == target_date
        ).first()

        start_hour, start_min = 9, 0
        end_hour, end_min = 17, 0
        base_consult_min = 20
        max_workload = 25
        is_emergency_duty = False

        if avail:
            try:
                sh, sm = map(int, avail.start_time.split(":"))
                start_hour, start_min = sh, sm
            except Exception:
                pass
            try:
                eh, em = map(int, avail.end_time.split(":"))
                end_hour, end_min = eh, em
            except Exception:
                pass
            base_consult_min = avail.consultation_minutes or 20
            max_workload = avail.max_workload or avail.max_patients or 25
            is_emergency_duty = (avail.status == DoctorStatus.EMERGENCY_DUTY.value)

        # Parse type duration if configured
        type_duration_map = APPOINTMENT_TYPE_DEFAULT_MINUTES.copy()
        if avail and avail.consultation_durations_json:
            try:
                configured_map = json.loads(avail.consultation_durations_json)
                if isinstance(configured_map, dict):
                    type_duration_map.update(configured_map)
            except Exception:
                pass

        scheduled_appointment_duration = type_duration_map.get(
            apt.appointment_type, base_consult_min
        )

        sched_start_dt = datetime.combine(target_date, time(start_hour, start_min))
        sched_end_dt = datetime.combine(target_date, time(end_hour, end_min))

        remaining_mins = max(0.0, (sched_end_dt - current_time.replace(tzinfo=None)).total_seconds() / 60.0)

        # Doctor start delay
        first_event = db.query(QueueEvent).filter(
            QueueEvent.doctor_id == doctor_id,
            QueueEvent.event_type.in_([
                QueueEventType.DOCTOR_STARTED_SESSION.value,
                QueueEventType.CONSULTATION_STARTED.value
            ]),
            QueueEvent.timestamp >= datetime.combine(target_date, time(0, 0))
        ).order_by(QueueEvent.timestamp.asc()).first()

        doctor_delay_minutes = 0.0
        if first_event:
            delay = (first_event.timestamp - sched_start_dt).total_seconds() / 60.0
            doctor_delay_minutes = max(0.0, delay)
        elif current_time.replace(tzinfo=None) > sched_start_dt:
            # Doctor hasn't started yet and scheduled start has passed
            doctor_delay_minutes = (current_time.replace(tzinfo=None) - sched_start_dt).total_seconds() / 60.0

        # 2. Queue Telemetry
        target_queue_entry = db.query(AppointmentQueue).filter(
            AppointmentQueue.appointment_id == appointment_id
        ).first()

        target_position = target_queue_entry.queue_position if target_queue_entry else 1

        # Waiting & confirmed appointments ahead on the same day
        day_start = datetime.combine(target_date, time(0, 0))
        day_end = day_start + timedelta(days=1)
        active_same_day = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.id != appointment_id,
            Appointment.scheduled_at >= day_start,
            Appointment.scheduled_at < day_end,
            Appointment.status.in_([
                AppointmentStatus.CONFIRMED.value,
                AppointmentStatus.WAITING.value,
                AppointmentStatus.IN_CONSULTATION.value,
            ])
        ).all()

        if apt.status == AppointmentStatus.IN_CONSULTATION.value:
            patients_ahead = 0
        else:
            patients_ahead = 0
            for other in active_same_day:
                other_q = db.query(AppointmentQueue).filter(
                    AppointmentQueue.appointment_id == other.id
                ).first()
                if other.status == AppointmentStatus.IN_CONSULTATION.value:
                    patients_ahead += 1
                elif target_queue_entry and other_q and other_q.queue_position != target_position:
                    if other_q.queue_position < target_position:
                        patients_ahead += 1
                elif other.scheduled_at and apt.scheduled_at and other.scheduled_at < apt.scheduled_at:
                    patients_ahead += 1
                elif other.scheduled_at == apt.scheduled_at and other.id < apt.id:
                    patients_ahead += 1

        # In-consultation state
        active_in_consult = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status == AppointmentStatus.IN_CONSULTATION.value
        ).first()

        is_consultation_in_progress = (active_in_consult is not None)
        current_consultation_elapsed_minutes = 0.0
        if active_in_consult and active_in_consult.actual_consultation_start:
            elapsed = (current_time.replace(tzinfo=None) - active_in_consult.actual_consultation_start).total_seconds() / 60.0
            current_consultation_elapsed_minutes = max(0.0, elapsed)

        # Emergency cases ahead
        emergency_cases_ahead = db.query(EmergencyCase).filter(
            EmergencyCase.assigned_doctor_id == doctor_id,
            EmergencyCase.arrival_status.in_([
                EmergencyArrivalStatus.INCOMING.value,
                EmergencyArrivalStatus.ARRIVED.value,
                EmergencyArrivalStatus.TRIAGED.value
            ])
        ).count()

        # Completed and Cancelled/No-shows today
        completed_today_count = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status == AppointmentStatus.COMPLETED.value,
            Appointment.scheduled_at >= datetime.combine(target_date, time(0, 0))
        ).count()

        cancelled_or_noshow_today_count = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_([
                AppointmentStatus.CANCELLED.value,
                AppointmentStatus.NO_SHOW.value
            ]),
            Appointment.scheduled_at >= datetime.combine(target_date, time(0, 0))
        ).count()

        # 3. Historical Telemetry (prioritize real completed patient consultation durations)
        patient_rec = db.query(Patient).filter(Patient.id == apt.patient_id).first() if apt.patient_id else None
        patient_age = patient_rec.age if patient_rec and patient_rec.age else None
        measured_info = cls.get_measured_consultation_details(
            db,
            doctor_id=doctor_id,
            hospital_id=apt.hospital_id,
            department=apt.department,
            appointment_type=apt.appointment_type,
            patient_age=patient_age,
            doctor_base_minutes=base_consult_min,
        )
        hist_avg_consultation_duration = float(measured_info["avg_duration"])
        recent_3_avg_duration = float(measured_info["recent_3_avg"])

        # Doctor workload ratio
        total_booked_today = completed_today_count + patients_ahead + (1 if is_consultation_in_progress else 0)
        doctor_workload_ratio = float(min(2.0, total_booked_today / max(1, max_workload)))

        # Time and calendar features
        cur_dt = current_time.replace(tzinfo=None)
        day_of_week = float(cur_dt.weekday())  # 0=Monday, 6=Sunday
        hour_of_day = float(cur_dt.hour)
        minute_of_day = float(cur_dt.hour * 60 + cur_dt.minute)

        features = {
            "patients_ahead": float(patients_ahead),
            "queue_position": float(target_position),
            "doctor_scheduled_minutes_remaining": float(remaining_mins),
            "doctor_delay_minutes": float(doctor_delay_minutes),
            "is_doctor_emergency_duty": 1.0 if is_emergency_duty else 0.0,
            "is_consultation_in_progress": 1.0 if is_consultation_in_progress else 0.0,
            "current_consultation_elapsed_minutes": float(current_consultation_elapsed_minutes),
            "hist_avg_consultation_duration": float(hist_avg_consultation_duration),
            "recent_3_avg_duration": float(recent_3_avg_duration),
            "emergency_cases_ahead": float(emergency_cases_ahead),
            "completed_today_count": float(completed_today_count),
            "cancelled_or_noshow_today_count": float(cancelled_or_noshow_today_count),
            "scheduled_appointment_duration": float(scheduled_appointment_duration),
            "day_of_week": float(day_of_week),
            "hour_of_day": float(hour_of_day),
            "minute_of_day": float(minute_of_day),
            "doctor_workload_ratio": float(doctor_workload_ratio),
        }

        # Convert to aligned numerical feature vector
        vector = [features[name] for name in cls.FEATURE_NAMES]

        return {
            "features": features,
            "vector": vector,
            "feature_names": cls.FEATURE_NAMES,
            "appointment_id": appointment_id,
            "doctor_id": doctor_id,
            "appointment_type": apt.appointment_type,
            "department": apt.department,
            "hospital_id": apt.hospital_id,
            "timestamp": current_time.isoformat(),
        }

    @classmethod
    def _empty_feature_set(cls, current_time: datetime) -> Dict[str, Any]:
        features = {name: 0.0 for name in cls.FEATURE_NAMES}
        features["hist_avg_consultation_duration"] = 20.0
        features["recent_3_avg_duration"] = 20.0
        features["scheduled_appointment_duration"] = 20.0
        features["day_of_week"] = float(current_time.weekday())
        features["hour_of_day"] = float(current_time.hour)
        features["minute_of_day"] = float(current_time.hour * 60 + current_time.minute)
        return {
            "features": features,
            "vector": [features[name] for name in cls.FEATURE_NAMES],
            "feature_names": cls.FEATURE_NAMES,
            "appointment_id": None,
            "doctor_id": None,
            "appointment_type": "General Consultation",
            "department": "General Medicine",
            "hospital_id": None,
            "timestamp": current_time.isoformat(),
        }
