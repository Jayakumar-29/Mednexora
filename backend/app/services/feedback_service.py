"""
Post-Consultation Feedback & AI Sentiment Analysis Service.

Enforces consultation-completion gating, computes rich per-consultation sentiment
analysis, and calculates each doctor's individual average rating strictly from
completed consultations (starting from 0.0 when no feedback exists).
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.appointment import Appointment, AppointmentStatus
from app.models.support import HospitalFeedback
from app.models.user import Doctor


_POSITIVE_WORDS = {
    "good", "great", "excellent", "amazing", "wonderful", "kind", "patient",
    "thorough", "helpful", "clear", "fast", "quick", "accurate", "polite",
    "caring", "compassionate", "clean", "best", "happy", "satisfied", "calm",
    "explained", "professional", "smooth", "spot-on", "ontime", "timely",
    "recommend", "fantastic", "comforting", "gentle", "listen", "listened",
}

_NEGATIVE_WORDS = {
    "bad", "poor", "slow", "delay", "delayed", "late", "rude", "unhappy",
    "terrible", "awful", "worst", "hate", "rushed", "confused", "unfriendly",
    "dirty", "crowded", "ignored", "careless", "long wait", "waiting long",
    "disappointed", "pain", "noisy", "broken", "inaccurate", "wrong", "problem",
}

_ASPECT_KEYWORDS = {
    "Doctor Care": ("doctor", "dr.", "explain", "explained", "listen", "listened", "care", "bedside", "diagnosis", "prescription", "gentle", "kind", "rushed", "rude"),
    "Wait Time & Queue": ("wait", "waiting", "queue", "token", "delay", "delayed", "late", "fast", "quick", "on time", "minutes", "prediction"),
    "Clinic & Staff": ("staff", "nurse", "reception", "clean", "facility", "hospital", "room", "hygiene", "parking", "crowded"),
    "Communication & Rx": ("clear", "understand", "medicine", "dosage", "prescription", "follow", "advice", "summary"),
}


class FeedbackSentimentService:
    """Computes post-consultation sentiment telemetry and individual doctor ratings."""

    @staticmethod
    def analyze_feedback(
        *,
        rating: int,
        wait_time_rating: Optional[int],
        category: Optional[str],
        comment: str,
        doctor_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate structured sentiment classification, confidence score, aspect tags, and summary."""
        clean_comment = (comment or "").strip()
        lower = clean_comment.lower()
        tokens = set(re.findall(r"[a-z]+", lower))

        pos_hits = len(tokens & _POSITIVE_WORDS)
        neg_hits = len(tokens & _NEGATIVE_WORDS)
        for phrase in ("long wait", "waiting long", "on time", "spot on"):
            if phrase in lower:
                if phrase == "long wait" or phrase == "waiting long":
                    neg_hits += 1
                else:
                    pos_hits += 1

        wait_val = float(wait_time_rating if wait_time_rating is not None else rating)
        base_score = ((float(rating) * 0.72) + (wait_val * 0.28)) / 5.0 * 100.0
        lex_shift = (pos_hits - neg_hits) * 6.5
        score = round(max(8.0, min(99.0, base_score + lex_shift)), 1)

        if rating <= 2 or (neg_hits >= 2 and rating <= 3) or score < 48.0:
            sentiment = "NEEDS_ATTENTION"
        elif rating >= 4 and neg_hits <= pos_hits and score >= 68.0:
            sentiment = "POSITIVE"
        else:
            sentiment = "NEUTRAL"

        detected_aspects: List[Dict[str, str]] = []
        for aspect_label, kws in _ASPECT_KEYWORDS.items():
            if any(k in lower for k in kws):
                aspect_tone = (
                    "positive"
                    if sentiment == "POSITIVE"
                    else ("critical" if sentiment == "NEEDS_ATTENTION" else "mixed")
                )
                detected_aspects.append({"aspect": aspect_label, "tone": aspect_tone})

        if not detected_aspects:
            cat_label = {
                "DOCTOR_CARE": "Doctor Care",
                "WAIT_TIME": "Wait Time & Queue",
                "FACILITIES": "Clinic & Staff",
            }.get((category or "").upper(), "Overall Consultation")
            detected_aspects.append({
                "aspect": cat_label,
                "tone": "positive" if sentiment == "POSITIVE" else ("critical" if sentiment == "NEEDS_ATTENTION" else "mixed"),
            })

        doc_ref = doctor_name or "the attending clinician"
        if sentiment == "POSITIVE":
            summary = (
                f"Positive consultation experience ({score:.0f}% Neural Care Resonance): "
                f"Patient rated {doc_ref} {rating}/5 with wait-time accuracy {int(wait_val)}/5."
            )
        elif sentiment == "NEEDS_ATTENTION":
            summary = (
                f"Constructive feedback flagged for review ({score:.0f}% Neural Care Resonance): "
                f"Rated {rating}/5 overall and {int(wait_val)}/5 for wait accuracy."
            )
        else:
            summary = (
                f"Balanced consultation feedback ({score:.0f}% Neural Care Resonance): "
                f"Rated {rating}/5 with {int(wait_val)}/5 wait-time accuracy."
            )

        return {
            "sentiment": sentiment,
            "sentiment_score": score,
            "sentiment_summary": summary,
            "aspect_tags": detected_aspects,
        }

    @staticmethod
    def get_doctor_rating_map(
        db: Session,
        doctor_ids: Optional[List[int]] = None,
    ) -> Dict[int, Dict[str, Any]]:
        """
        Compute individual average ratings per doctor strictly from feedback linked
        to COMPLETED consultations. Doctors with no reviews return rating 0.0 and count 0.
        """
        query = (
            db.query(
                HospitalFeedback.doctor_id,
                func.count(HospitalFeedback.id),
                func.avg(HospitalFeedback.rating),
                func.avg(HospitalFeedback.wait_time_rating),
                func.avg(HospitalFeedback.sentiment_score),
            )
            .join(Appointment, HospitalFeedback.appointment_id == Appointment.id)
            .filter(
                HospitalFeedback.doctor_id.isnot(None),
                Appointment.status == AppointmentStatus.COMPLETED.value,
            )
        )
        if doctor_ids is not None:
            if not doctor_ids:
                return {}
            query = query.filter(HospitalFeedback.doctor_id.in_(doctor_ids))

        rows = query.group_by(HospitalFeedback.doctor_id).all()

        # Compute positive counts per doctor separately for clean SQLite compatibility
        pos_query = (
            db.query(
                HospitalFeedback.doctor_id,
                func.count(HospitalFeedback.id),
            )
            .join(Appointment, HospitalFeedback.appointment_id == Appointment.id)
            .filter(
                HospitalFeedback.doctor_id.isnot(None),
                Appointment.status == AppointmentStatus.COMPLETED.value,
                HospitalFeedback.sentiment == "POSITIVE",
            )
        )
        if doctor_ids is not None:
            pos_query = pos_query.filter(HospitalFeedback.doctor_id.in_(doctor_ids))
        pos_counts = {int(doc_id): int(cnt or 0) for doc_id, cnt in pos_query.group_by(HospitalFeedback.doctor_id).all()}

        result: Dict[int, Dict[str, Any]] = {}
        for doc_id, count_val, avg_rating, avg_wait, avg_score in rows:
            total = int(count_val or 0)
            did = int(doc_id)
            pos = pos_counts.get(did, 0)
            result[did] = {
                "rating": round(float(avg_rating or 0.0), 1) if total > 0 else 0.0,
                "review_count": total,
                "wait_rating_avg": round(float(avg_wait or 0.0), 1) if total > 0 else 0.0,
                "sentiment_score_avg": round(float(avg_score or 0.0), 1) if total > 0 else 0.0,
                "positive_percentage": round((pos / total) * 100.0, 1) if total > 0 else 0.0,
            }

        if doctor_ids:
            for did in doctor_ids:
                if int(did) not in result:
                    result[int(did)] = {
                        "rating": 0.0,
                        "review_count": 0,
                        "wait_rating_avg": 0.0,
                        "sentiment_score_avg": 0.0,
                        "positive_percentage": 0.0,
                    }
        return result

    @staticmethod
    def get_single_doctor_stats(db: Session, doctor_id: int) -> Dict[str, Any]:
        rating_map = FeedbackSentimentService.get_doctor_rating_map(db, [doctor_id])
        return rating_map.get(
            int(doctor_id),
            {
                "rating": 0.0,
                "review_count": 0,
                "wait_rating_avg": 0.0,
                "sentiment_score_avg": 0.0,
                "positive_percentage": 0.0,
            },
        )

    @staticmethod
    def serialize_feedback(f: HospitalFeedback) -> Dict[str, Any]:
        try:
            aspect_tags = json.loads(f.aspect_tags) if f.aspect_tags else []
        except Exception:
            aspect_tags = []

        doc_name = f.doctor.full_name if f.doctor else "Specialist Clinician"
        hosp_name = f.hospital.name if f.hospital else "MedNexora Partner Hospital"
        apt_code = f.appointment.appointment_code if f.appointment else None
        department = f.appointment.department if f.appointment else (f.doctor.specialization if f.doctor else "General Medicine")

        # Backfill structured sentiment if legacy row didn't store sentiment_score/summary
        if f.sentiment_score is None or not f.sentiment_summary:
            computed = FeedbackSentimentService.analyze_feedback(
                rating=f.rating,
                wait_time_rating=f.wait_time_rating,
                category=f.category,
                comment=f.comment or "",
                doctor_name=doc_name,
            )
            score = computed["sentiment_score"]
            summary = computed["sentiment_summary"]
            if not aspect_tags:
                aspect_tags = computed["aspect_tags"]
        else:
            score = round(float(f.sentiment_score), 1)
            summary = f.sentiment_summary

        return {
            "id": f.id,
            "hospital_id": f.hospital_id,
            "hospital_name": hosp_name,
            "doctor_id": f.doctor_id,
            "doctor_name": doc_name,
            "doctor_specialization": f.doctor.specialization if f.doctor else department,
            "appointment_id": f.appointment_id,
            "appointment_code": apt_code,
            "department": department,
            "rating": f.rating,
            "wait_time_rating": f.wait_time_rating if f.wait_time_rating is not None else f.rating,
            "category": f.category or "DOCTOR_CARE",
            "comment": f.comment or "",
            "sentiment": f.sentiment or "POSITIVE",
            "sentiment_score": score,
            "sentiment_summary": summary,
            "aspect_tags": aspect_tags,
            "created_at": f.created_at.strftime("%d %b %Y, %I:%M %p") if f.created_at else "Recent",
        }
