"""Tests for the 29-language HospitalAIAssistant and AI/Help endpoints."""

from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.ai import (
    AIChatRequest,
    UITranslateRequest,
    chat_with_ai_care_assistant,
    list_supported_indian_languages,
    translate_ui_strings,
)
from app.api.appointments import get_live_queue_overview, get_my_appointments
from app.api.help import ai_help_desk_chat
from app.database.session import Base
from app.models.appointment import (
    Appointment,
    AppointmentQueue,
    AppointmentSlot,
    AppointmentStatus,
    DoctorAvailability,
    DoctorStatus,
    SlotStatus,
)
from app.models.hospital import Department, Hospital, Treatment, VerificationStatus
from app.models.user import Doctor, Patient, User, UserRole
from app.schemas.appointment import AIHelpDeskChatRequest
from app.services import indian_languages


class TestHospitalAIAssistant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        cls.Session = sessionmaker(bind=cls.engine)
        Base.metadata.create_all(bind=cls.engine)

        db = cls.Session()
        h = Hospital(
            hospital_code="KMCH-CBE-01",
            name="Kovai Medical Center and Hospital (KMCH)",
            hospital_type="Super Specialty Tertiary Care",
            ownership_category="Private",
            address="99, Avinashi Road, Peelamedu",
            area="Peelamedu",
            city="Coimbatore",
            district="Coimbatore",
            state="Tamil Nadu",
            postal_code="641014",
            latitude=11.0427,
            longitude=77.0371,
            phone="+91 422 4323800",
            emergency_phone="108",
            working_hours="Mon-Sun: 24 Hours Open",
            emergency_available=True,
            is_24x7=True,
            icu_available=True,
            pharmacy_available=True,
            laboratory_available=True,
            ambulance_available=True,
            blood_bank_available=True,
            parking_available=True,
            accessibility_facilities=True,
            total_beds=1000,
            verified_by_mednexora=True,
            verification_status=VerificationStatus.VERIFIED.value,
            approved_for_listing=True,
            active=True,
        )
        db.add(h)
        db.flush()

        dept = Department(hospital_id=h.id, name="Cardiology", description="Heart care", available=True, emergency_available=True)
        db.add(dept)
        db.flush()
        db.add(Treatment(department_id=dept.id, hospital_id=h.id, treatment_name="Heart consultation", estimated_cost="₹800"))

        doc_user = User(username="dr_arun", password_hash="x", role=UserRole.DOCTOR.value, is_active=True)
        pat_user = User(username="patient_ravi", password_hash="x", role=UserRole.PATIENT.value, is_active=True)
        db.add_all([doc_user, pat_user])
        db.flush()

        doc = Doctor(user_id=doc_user.id, doctor_id="DOC-101", full_name="Dr. Arun Kumar", specialization="Cardiology", hospital_id=h.id, active=True, approved_for_booking=True)
        pat = Patient(user_id=pat_user.id, full_name="Ravi S", location="Coimbatore", latitude=11.0168, longitude=76.9558)
        db.add_all([doc, pat])
        db.flush()

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        db.add(
            DoctorAvailability(
                doctor_id=doc.id,
                available_date=now.date(),
                status=DoctorStatus.AVAILABLE.value,
                consultation_minutes=15,
            )
        )

        slot1_start = now + timedelta(hours=2)
        slot2_start = now + timedelta(hours=4)
        slot1 = AppointmentSlot(
            doctor_id=doc.id,
            hospital_id=h.id,
            slot_date=slot1_start.date(),
            start_time=slot1_start.strftime("%H:%M"),
            end_time=(slot1_start + timedelta(minutes=20)).strftime("%H:%M"),
            starts_at=slot1_start,
            capacity=2,
            booked_count=1,
            status=SlotStatus.AVAILABLE.value,
        )
        slot2 = AppointmentSlot(
            doctor_id=doc.id,
            hospital_id=h.id,
            slot_date=slot2_start.date(),
            start_time=slot2_start.strftime("%H:%M"),
            end_time=(slot2_start + timedelta(minutes=20)).strftime("%H:%M"),
            starts_at=slot2_start,
            capacity=2,
            booked_count=0,
            status=SlotStatus.AVAILABLE.value,
        )
        db.add_all([slot1, slot2])
        db.flush()

        apt = Appointment(
            appointment_code="APT-TEST-01",
            patient_id=pat.id,
            hospital_id=h.id,
            doctor_id=doc.id,
            slot_id=slot1.id,
            department="Cardiology",
            scheduled_at=slot1.starts_at,
            status=AppointmentStatus.CONFIRMED.value,
        )
        db.add(apt)
        db.flush()
        db.add(
            AppointmentQueue(
                appointment_id=apt.id,
                token="CAR-004",
                queue_position=2,
                estimated_wait_minutes=18,
            )
        )
        db.commit()
        cls.patient_id = pat.id
        db.close()

    def test_29_indian_languages_registered(self):
        data = list_supported_indian_languages()
        self.assertEqual(data["total"], 29)
        codes = {item["code"] for item in data["languages"]}
        for expected in ("en", "hi", "te", "ta", "kn", "ml", "mr", "bn", "gu", "pa", "or", "as", "ur", "tcy", "lus"):
            self.assertIn(expected, codes)

    def test_hospital_pov_questions_return_full_db_grounded_guidance(self):
        db = self.Session()
        try:
            patient = db.query(Patient).filter(Patient.id == self.patient_id).first()

            # 1. Booking question
            r_book = chat_with_ai_care_assistant(
                AIChatRequest(message="How to book an appointment?", language="en"),
                patient=patient,
                db=db,
            )
            self.assertIn("How to Book a Hospital Appointment", r_book["reply"])
            self.assertIn("Kovai Medical Center and Hospital", r_book["reply"])
            self.assertIn("### Key Points", r_book["reply"])
            self.assertNotIn("Key Points in English", r_book["reply"])

            # 1B. Tablet / medication query returns concise medical info without booking bloat
            r_tab = chat_with_ai_care_assistant(
                AIChatRequest(message="What is Dolo 650 tablet used for and when to take it?", language="en"),
                patient=patient,
                db=db,
            )
            self.assertIn("Paracetamol 650mg", r_tab["reply"])
            self.assertIn("### Key Points", r_tab["reply"])
            self.assertNotIn("How to Book a Hospital Appointment", r_tab["reply"])

            # 2. Free slots question
            r_slots = chat_with_ai_care_assistant(
                AIChatRequest(message="When will be the free slots?", language="en"),
                patient=patient,
                db=db,
            )
            self.assertIn("Dr. Arun Kumar", r_slots["reply"])
            self.assertIn("Cardiology", r_slots["reply"])

            # 3. Waiting time question (uses logged-in patient's live appointment & token)
            r_wait = chat_with_ai_care_assistant(
                AIChatRequest(message="How much time do I have to wait for my appointment?", language="en"),
                patient=patient,
                db=db,
            )
            self.assertIn("APT-TEST-01", r_wait["reply"])
            self.assertIn("CAR-004", r_wait["reply"])

            # 4. Hospital info question
            r_hosp = chat_with_ai_care_assistant(
                AIChatRequest(message="Tell me everything about KMCH hospital departments and fees", language="en"),
                patient=patient,
                db=db,
            )
            self.assertIn("₹800", r_hosp["reply"])
            self.assertIn("1000 Beds", r_hosp["reply"])
        finally:
            db.close()

    def test_multilingual_response_includes_language_and_english_key_points(self):
        db = self.Session()
        try:
            patient = db.query(Patient).filter(Patient.id == self.patient_id).first()
            with patch.object(indian_languages, "_translate_chunk_google", side_effect=lambda chunk, tl: f"[{tl}] {chunk}"):
                for code in ("te", "ta", "kn", "hi"):
                    payload = chat_with_ai_care_assistant(
                        AIChatRequest(
                            message="How do I book an appointment and check free slots?",
                            language=code,
                        ),
                        patient=patient,
                        db=db,
                    )
                    self.assertEqual(payload["language"], code)
                    self.assertIn("### Key Points", payload["reply"])
                    self.assertIn(f"[{code}]", payload["reply"])
        finally:
            db.close()

    def test_help_chat_also_uses_grounded_assistant(self):
        db = self.Session()
        try:
            patient = db.query(Patient).filter(Patient.id == self.patient_id).first()
            body = ai_help_desk_chat(
                AIHelpDeskChatRequest(message="When will be the free slots at KMCH?"),
                patient=patient,
                db=db,
            )
            self.assertIn("Dr. Arun Kumar", body.response)
            self.assertIn("### Key Points", body.response)
        finally:
            db.close()

    def test_translate_ui_endpoint_preserves_order_and_confirms_language(self):
        with patch.object(
            indian_languages,
            "_translate_chunk_google",
            side_effect=lambda chunk, tl: " ||| ".join(
                f"[{tl}] {part.strip()}" for part in chunk.split("|||")
            ),
        ):
            res = translate_ui_strings(
                UITranslateRequest(
                    target_language="ta",
                    texts=["Book Hospitals", "Emergency Help", "Patient Dashboard"],
                )
            )
        self.assertTrue(res["confirmed"])
        self.assertEqual(res["language"], "ta")
        self.assertEqual(res["language_name"], "Tamil")
        self.assertEqual(res["language_native"], "தமிழ்")
        self.assertTrue(res["live_translated"])
        self.assertEqual(res["translations"]["Book Hospitals"], "[ta] Book Hospitals")
        self.assertEqual(res["translations"]["Emergency Help"], "[ta] Emergency Help")

    def test_waiting_time_avg_time_and_patients_ahead_accuracy(self):
        db = self.Session()
        try:
            patient = db.query(Patient).filter(Patient.id == self.patient_id).first()
            apts = get_my_appointments(patient=patient, db=db)
            self.assertGreaterEqual(len(apts), 1)
            apt = apts[0]
            self.assertIn("waiting_time", apt)
            self.assertIn("avg_time", apt)
            self.assertIn("patients_ahead", apt)
            self.assertGreaterEqual(apt["avg_time"], 10.0)
            self.assertEqual(apt["patients_ahead"], 0)

            overview = get_live_queue_overview(city="Coimbatore", limit=5, db=db)
            self.assertEqual(overview["dataset_records"], 3101)
            self.assertGreaterEqual(len(overview["hospitals"]), 1)
            h_item = overview["hospitals"][0]
            self.assertEqual(h_item["patients_ahead"], 1)
            self.assertGreaterEqual(h_item["avg_time"], 10)
        finally:
            db.close()
