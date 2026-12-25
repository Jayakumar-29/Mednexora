from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.models.appointment import (
    AppointmentSlot, SlotStatus, AppointmentType, DoctorAvailability, DoctorStatus
)
from app.models.user import Doctor
from app.models.hospital import Hospital
from app.ai.appointment_engine.wait_time import WaitTimePredictor
from app.ai.appointment_engine.slot_optimizer import SlotOptimizer


class AppointmentRecommender:
    """
    AI Recommendation engine that analyzes patient preferences, doctor queue load,
    consultation durations, and historical wait times to recommend the optimal slot.
    Generates genuine clinical and operational explainability factors.
    """

    @classmethod
    def recommend_best_slot(
        cls,
        db: Session,
        hospital_id: Optional[int] = None,
        department_name: Optional[str] = None,
        doctor_id: Optional[int] = None,
        target_date: Optional[date] = None,
        preferred_time_range: Optional[str] = None,  # e.g., "16:00-18:00" or "morning" or "evening"
        appointment_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Ranks available slots across doctors and returns top recommended slot with explanations.
        """
        # Ensure expired holds are cleared
        SlotOptimizer.release_expired_holds(db)

        lookup_date = target_date or datetime.now(timezone.utc).date()

        # Build candidate query
        query = db.query(AppointmentSlot).filter(
            AppointmentSlot.slot_date == lookup_date,
            AppointmentSlot.status == SlotStatus.AVAILABLE.value
        )

        if hospital_id:
            query = query.filter(AppointmentSlot.hospital_id == hospital_id)
        if doctor_id:
            query = query.filter(AppointmentSlot.doctor_id == doctor_id)

        slots = query.order_by(AppointmentSlot.starts_at.asc()).all()

        # If no slots found for this day, generate slots dynamically for the target doctors
        if not slots and doctor_id:
            doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
            if doctor and doctor.hospital_id:
                SlotOptimizer.generate_slots_for_doctor_day(
                    db, doctor_id, doctor.hospital_id, lookup_date
                )
                slots = db.query(AppointmentSlot).filter(
                    AppointmentSlot.doctor_id == doctor_id,
                    AppointmentSlot.slot_date == lookup_date,
                    AppointmentSlot.status == SlotStatus.AVAILABLE.value
                ).order_by(AppointmentSlot.starts_at.asc()).all()

        if not slots:
            return {
                "found": False,
                "message": "No slots currently available matching your criteria for this date.",
                "recommendation": None,
                "alternative_options": []
            }

        # Parse preferred time range
        pref_start_min = None
        pref_end_min = None
        if preferred_time_range:
            clean = preferred_time_range.lower()
            if "morning" in clean:
                pref_start_min, pref_end_min = 9 * 60, 12 * 60
            elif "afternoon" in clean:
                pref_start_min, pref_end_min = 12 * 60, 16 * 60
            elif "evening" in clean:
                pref_start_min, pref_end_min = 16 * 60, 20 * 60
            elif "-" in preferred_time_range:
                try:
                    parts = preferred_time_range.split("-")
                    s_h, s_m = [int(x) for x in parts[0].strip().split(":")]
                    e_h, e_m = [int(x) for x in parts[1].strip().split(":")]
                    pref_start_min = s_h * 60 + s_m
                    pref_end_min = e_h * 60 + e_m
                except Exception:
                    pass

        # Score candidate slots
        scored_slots = []
        for s in slots:
            score = 100
            reasons = []

            # 1. Doctor status check
            doctor = db.query(Doctor).filter(Doctor.id == s.doctor_id).first()
            hospital = db.query(Hospital).filter(Hospital.id == s.hospital_id).first()

            avail = db.query(DoctorAvailability).filter(
                DoctorAvailability.doctor_id == s.doctor_id,
                DoctorAvailability.available_date == s.slot_date
            ).first()

            if avail and avail.status == DoctorStatus.EMERGENCY_DUTY.value:
                continue  # Skip doctors currently tied to emergency duty

            reasons.append("Doctor is active and on regular duty")

            # 2. Time preference match
            try:
                s_h, s_m = [int(x) for x in s.start_time.split(":")]
                slot_minute = s_h * 60 + s_m
                if pref_start_min is not None and pref_end_min is not None:
                    if pref_start_min <= slot_minute <= pref_end_min:
                        score += 50
                        reasons.append(f"Fits within your preferred time window ({preferred_time_range})")
                    else:
                        score -= 20
            except Exception:
                pass

            # 3. Wait time & Queue load factor
            wait_info = WaitTimePredictor.predict_wait_time(db, s.doctor_id)
            wait_mins = wait_info["estimated_wait_minutes"]
            patients_ahead = wait_info["patients_ahead"]

            if wait_mins <= 15:
                score += 30
                reasons.append("Shorter expected waiting time (under 15 mins)")
            elif wait_mins <= 30:
                score += 15
                reasons.append("Manageable queue with minimal expected delay")
            else:
                score -= 10

            if patients_ahead <= 2:
                reasons.append("Current doctor queue load is low")

            # 4. Suitable duration
            expected_dur = SlotOptimizer.get_duration_for_type(appointment_type, s.duration_minutes)
            reasons.append(f"Optimized consultation duration: {expected_dur} minutes")

            # 5. Hospital Rating
            if hospital and hospital.mednexora_rating >= 4.5:
                score += 10
                reasons.append(f"High patient satisfaction rating ({hospital.mednexora_rating} / 5)")

            scored_slots.append({
                "slot": s,
                "score": score,
                "reasons": reasons,
                "wait_info": wait_info,
                "doctor": doctor,
                "hospital": hospital
            })

        scored_slots.sort(key=lambda x: x["score"], reverse=True)

        if not scored_slots:
            return {
                "found": False,
                "message": "No slots currently available after applying clinical safety checks.",
                "recommendation": None,
                "alternative_options": []
            }

        top = scored_slots[0]
        alternatives = scored_slots[1:4]

        def format_entry(item):
            s = item["slot"]
            d = item["doctor"]
            h = item["hospital"]
            return {
                "slot_id": s.id,
                "doctor_id": s.doctor_id,
                "doctor_name": d.full_name if d else "Specialist",
                "doctor_specialization": d.specialization if d else "General Medicine",
                "hospital_id": s.hospital_id,
                "hospital_name": h.name if h else "MedNexora Hospital",
                "date": str(s.slot_date),
                "start_time": s.start_time,
                "end_time": s.end_time,
                "duration_minutes": s.duration_minutes,
                "match_score": item["score"],
                "why_this_slot": item["reasons"],
                "estimated_wait_minutes": item["wait_info"]["estimated_wait_minutes"],
                "wait_disclaimer": item["wait_info"]["disclaimer"]
            }

        return {
            "found": True,
            "recommendation": format_entry(top),
            "alternative_options": [format_entry(a) for a in alternatives]
        }
