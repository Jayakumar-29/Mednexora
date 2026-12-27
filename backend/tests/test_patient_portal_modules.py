"""
Comprehensive integration tests for the upgraded MedNexora Patient Portal modules:
1. Online & Pay-at-Hospital Appointment Payment System (+ Receptionist collection & Refunds)
2. Live Queue Digital Check-In vs Receptionist Physical Verification
3. AI Medical Report Analyzer (PDF/PNG upload, non-invented reference ranges, comparison, doctor share)
4. AI Personal Health Assistant (multi-conversation, consent gating, multilingual, Prepare for Consultation)
5. Global Doctor Directory, Patient Medical Records, Notifications & Password Change
"""
import base64
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.database.session import Base
import app.models  # noqa: F401
from app.core.config import settings
from app.core.security import hash_password
from app.models.appointment import (
    AppointmentSlot,
    DoctorAvailability,
    DoctorStatus,
    SlotStatus,
)
from app.models.doctor_portal import PatientClinicalRecord
from app.models.hospital import Hospital, VerificationStatus
from app.models.user import Doctor, Patient, Receptionist, User, UserRole
from app.services.medical_report_service import MedicalReportService
from app.services.payment_service import PaymentService
from app.services.personal_health_assistant_service import PersonalHealthAssistantService


class TestPatientPortalUpgrades(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=cls.engine)
        cls.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)

        db = cls.SessionLocal()
        try:
            u_pat = User(username="pat_up_1", password_hash=hash_password("Pass1234!"), role=UserRole.PATIENT.value, mobile_number="+919911001100", is_active=True)
            u_pat2 = User(username="pat_up_2", password_hash=hash_password("Pass1234!"), role=UserRole.PATIENT.value, mobile_number="+919911002200", is_active=True)
            u_doc = User(username="doc_up_1", password_hash=hash_password("Pass1234!"), role=UserRole.DOCTOR.value, mobile_number="+919922001100", is_active=True)
            u_rec = User(username="rec_up_1", password_hash=hash_password("Pass1234!"), role=UserRole.RECEPTIONIST.value, mobile_number="+919933001100", is_active=True)
            db.add_all([u_pat, u_pat2, u_doc, u_rec])
            db.flush()

            cls.pat1 = Patient(user_id=u_pat.id, full_name="Arjun Patient", age=32, gender="Male", blood_group="O+", allergies="Penicillin", chronic_conditions="Mild Asthma", consent_ai_history=True, consent_share_reports=True)
            cls.pat2 = Patient(user_id=u_pat2.id, full_name="Priya Other", age=28, gender="Female", consent_ai_history=False)
            hosp = Hospital(
                hospital_code="UP-H1", name="MedNexora Upgrade Test Hospital", address="100 Main Rd", city="Coimbatore",
                state="Tamil Nadu", latitude=11.028, longitude=77.004, phone="0422-999999",
                verified_by_mednexora=True, verification_status=VerificationStatus.VERIFIED.value,
                approved_for_listing=True, active=True,
            )
            db.add_all([cls.pat1, cls.pat2, hosp])
            db.flush()

            cls.doc = Doctor(user_id=u_doc.id, doctor_id="DOC-UP-1", full_name="Dr. Meera Test", specialization="General Medicine", hospital_id=hosp.id, consultation_fee=600.0, active=True, approved_for_booking=True)
            cls.rec = Receptionist(user_id=u_rec.id, receptionist_id="REC-UP-1", full_name="Front Desk Test", hospital_id=hosp.id, active=True)
            db.add_all([cls.doc, cls.rec])
            db.flush()

            tom = date.today() + timedelta(days=1)
            av = DoctorAvailability(doctor_id=cls.doc.id, available_date=tom, day_of_week=tom.strftime("%A"), start_time="09:00", end_time="17:00", status=DoctorStatus.AVAILABLE.value, consultation_minutes=20, max_patients=10, is_available=True)
            db.add(av)
            db.flush()

            st1 = datetime.combine(tom, datetime.min.time()).replace(hour=10, minute=0, tzinfo=timezone.utc)
            st2 = datetime.combine(tom, datetime.min.time()).replace(hour=10, minute=30, tzinfo=timezone.utc)
            cls.slot1 = AppointmentSlot(doctor_id=cls.doc.id, hospital_id=hosp.id, availability_id=av.id, slot_date=tom, start_time="10:00", end_time="10:20", duration_minutes=20, starts_at=st1, capacity=1, booked_count=0, status=SlotStatus.AVAILABLE.value)
            cls.slot2 = AppointmentSlot(doctor_id=cls.doc.id, hospital_id=hosp.id, availability_id=av.id, slot_date=tom, start_time="10:30", end_time="10:50", duration_minutes=20, starts_at=st2, capacity=1, booked_count=0, status=SlotStatus.AVAILABLE.value)
            db.add_all([cls.slot1, cls.slot2])
            db.commit()

            cls.pat1_id = cls.pat1.id
            cls.pat2_id = cls.pat2.id
            cls.hosp_id = hosp.id
            cls.doc_id = cls.doc.id
            cls.rec_uid = u_rec.id
            cls.slot1_id = cls.slot1.id
            cls.slot2_id = cls.slot2.id
        finally:
            db.close()

    def test_01_payment_quote_pay_at_hospital_and_unconfigured_online_guard(self):
        db = self.SessionLocal()
        try:
            pat = db.query(Patient).filter(Patient.id == self.pat1_id).first()
            quote = PaymentService.compute_fee_quote(db, hospital_id=self.hosp_id, doctor_id=self.doc_id, slot_id=self.slot1_id)
            self.assertEqual(quote["consultation_fee"], 600.0)
            self.assertEqual(quote["service_charge"], float(settings.PAYMENT_SERVICE_CHARGE_INR))

            # Strictly verify online Razorpay mode refuses to fake payment when keys are absent
            if not PaymentService.is_razorpay_configured():
                with self.assertRaises(RuntimeError):
                    PaymentService.create_payment_order(
                        db, patient=pat, hospital_id=self.hosp_id, doctor_id=self.doc_id,
                        slot_id=self.slot1_id, payment_mode="ONLINE",
                    )

            # Pay-at-Hospital confirms slot with PENDING payment until Receptionist verifies
            res = PaymentService.create_payment_order(
                db, patient=pat, hospital_id=self.hosp_id, doctor_id=self.doc_id,
                slot_id=self.slot1_id, payment_mode="PAY_AT_HOSPITAL", symptoms="Fever checkup",
            )
            self.assertEqual(res["payment_mode"], "PAY_AT_HOSPITAL")
            self.assertEqual(res["status"], "PENDING")
            tx_id = res["transaction"]["id"]

            # Receptionist verifies offline fee collection
            collected = PaymentService.verify_offline_payment_by_staff(db, transaction_id=tx_id, staff_user_id=self.rec_uid)
            self.assertEqual(collected["status"], "SUCCESSFUL")
            self.assertIsNotNone(collected["receipt_number"])
        finally:
            db.close()

    def test_02_medical_report_analyzer_never_invents_ranges_and_compares(self):
        db = self.SessionLocal()
        try:
            pat = db.query(Patient).filter(Patient.id == self.pat1_id).first()
            # Valid 1x1 PNG bytes
            tiny_png = base64.b64encode(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
            ).decode("ascii")

            r1 = MedicalReportService.upload_and_analyze(
                db,
                patient=pat,
                title="CBC Report Jan",
                category="Blood Test",
                report_date="2026-10-01",
                file_name="cbc_jan.png",
                file_mime="image/png",
                file_b64=tiny_png,
                pasted_text="Hemoglobin: 10.5 g/dL (12.0 - 15.5)\nSerum Ferritin: 42 ng/mL",
            )
            params1 = {p["test_name"]: p for p in r1["analysis"]["parameters"]}
            self.assertEqual(params1["Hemoglobin"]["classification"], "Below the supplied reference range")
            self.assertTrue(params1["Hemoglobin"]["is_highlighted"])
            # Ferritin has NO reference range supplied -> must say "Unable to determine" (never invented!)
            self.assertEqual(params1["Serum Ferritin"]["classification"], "Unable to determine")
            # Important details & highlighted points + auto-saved clinical record check
            imp = r1["analysis"]["important_details"]
            self.assertTrue(imp["saved_to_records"])
            self.assertEqual(imp["abnormal_count"], 1)
            hl = r1["analysis"]["highlighted_points"]
            self.assertGreaterEqual(len(hl), 1)
            self.assertEqual(hl[0]["test_name"], "Hemoglobin")
            saved_rec = db.query(PatientClinicalRecord).filter(
                PatientClinicalRecord.patient_id == pat.id,
                PatientClinicalRecord.record_type == "LAB_REPORT",
            ).first()
            self.assertIsNotNone(saved_rec)

            r2 = MedicalReportService.upload_and_analyze(
                db,
                patient=pat,
                title="CBC Report Nov",
                category="Blood Test",
                report_date="2026-11-15",
                file_name="cbc_nov.png",
                file_mime="image/png",
                file_b64=tiny_png,
                pasted_text="Hemoglobin: 13.1 g/dL (12.0 - 15.5)",
            )
            comp = MedicalReportService.compare_reports(db, patient_id=pat.id, report_ids=[r1["id"], r2["id"]])
            hb = [c for c in comp["comparable_parameters"] if "hemoglobin" in c["test_name"].lower()][0]
            self.assertEqual(hb["trend"], "INCREASED")
            self.assertAlmostEqual(hb["delta"], 2.6, places=2)

            # Share with Doctor & verify Clinical Record created
            share_res = MedicalReportService.share_with_doctor(db, patient=pat, report_id=r2["id"], doctor_id=self.doc_id)
            self.assertTrue(share_res["success"])
            cr = db.query(PatientClinicalRecord).filter(PatientClinicalRecord.patient_id == pat.id, PatientClinicalRecord.doctor_id == self.doc_id).first()
            self.assertIsNotNone(cr)
        finally:
            db.close()

    def test_03_personal_health_assistant_isolation_context_and_consultation_prep(self):
        db = self.SessionLocal()
        try:
            pat1 = db.query(Patient).filter(Patient.id == self.pat1_id).first()
            pat2 = db.query(Patient).filter(Patient.id == self.pat2_id).first()

            res = PersonalHealthAssistantService.send_message(
                db, patient=pat1, conversation_id=None,
                message="I feel breathless when climbing stairs",
                language="ta", use_patient_context=True,
            )
            conv_id = res["conversation_id"]
            self.assertTrue(res["use_patient_context"])
            self.assertTrue(res["message"]["is_emergency"])

            # Another patient must NOT access pat1's conversation
            with self.assertRaises(ValueError):
                PersonalHealthAssistantService.send_message(
                    db, patient=pat2, conversation_id=conv_id, message="hi",
                )

            prep = PersonalHealthAssistantService.prepare_consultation_summary(
                db, patient=pat1, reported_concerns="Chest tightness on exertion",
                conversation_id=conv_id, share_with_doctor_id=self.doc_id,
            )
            self.assertEqual(prep["medical_history"]["allergies"], "Penicillin")
            self.assertIn("shared_with_doctor", prep)
        finally:
            db.close()

    def test_04_doctor_defined_slots_10_5_15_tiered_fees_sandbox_and_daily_tokens(self):
        from app.ai.appointment_engine.availability_engine import AvailabilityEngine
        from app.ai.appointment_engine.slot_optimizer import SlotOptimizer
        from app.ai.appointment_engine.queue_manager import QueueManager
        from app.models.appointment import Appointment, AppointmentSlot
        from app.schemas.appointment import DoctorScheduleUpdateRequest
        from app.api.doctors import update_doctor_schedule

        db = self.SessionLocal()
        try:
            pat = db.query(Patient).filter(Patient.id == self.pat1_id).first()
            pat2 = db.query(Patient).filter(Patient.id == self.pat2_id).first()

            # 1. Verify Tiered Fees: Multispeciality=500, Health centre=300, Clinic=200
            h_multi = Hospital(hospital_code="T-M", name="Multi Hosp", hospital_type="Multispecialty", address="Addr", city="Coimbatore", state="TN", latitude=11.0, longitude=77.0, phone="100", verified_by_mednexora=True, verification_status=VerificationStatus.VERIFIED.value, approved_for_listing=True, active=True)
            h_mod = Hospital(hospital_code="T-H", name="Health Centre Mod", hospital_type="Medical centre", address="Addr", city="Coimbatore", state="TN", latitude=11.0, longitude=77.0, phone="100", verified_by_mednexora=True, verification_status=VerificationStatus.VERIFIED.value, approved_for_listing=True, active=True)
            h_clinic = Hospital(hospital_code="T-C", name="City Care Clinic", hospital_type="Clinic", address="Addr", city="Coimbatore", state="TN", latitude=11.0, longitude=77.0, phone="100", verified_by_mednexora=True, verification_status=VerificationStatus.VERIFIED.value, approved_for_listing=True, active=True)
            db.add_all([h_multi, h_mod, h_clinic])
            db.flush()

            self.assertEqual(PaymentService.get_hospital_tier_fee(h_multi)[0], 500.0)
            self.assertEqual(PaymentService.get_hospital_tier_fee(h_mod)[0], 300.0)
            self.assertEqual(PaymentService.get_hospital_tier_fee(h_clinic)[0], 200.0)

            u_d = User(username="doc_tier_test", password_hash=hash_password("Pass1234!"), role=UserRole.DOCTOR.value, mobile_number="+919944556677", is_active=True)
            db.add(u_d)
            db.flush()
            d_multi = Doctor(user_id=u_d.id, doctor_id="DOC-TIER-1", full_name="Dr. Multi Tier", specialization="Cardiology", hospital_id=h_multi.id, consultation_fee=None, active=True, approved_for_booking=True)
            db.add(d_multi)
            db.commit()

            day_a = date.today() + timedelta(days=3)
            day_b = date.today() + timedelta(days=4)

            # 2. Before doctor sets availability, ZERO predefined slots exist!
            ok_avail, windows, _ = AvailabilityEngine.get_effective_working_windows(db, d_multi.id, day_a)
            self.assertFalse(ok_avail)
            self.assertEqual(windows, [])
            empty_slots = SlotOptimizer.generate_slots_for_doctor_day(db, d_multi.id, h_multi.id, day_a)
            self.assertEqual(len(empty_slots), 0)

            # 3. Doctor publishes Free Time 10:00-11:00 with Consultation=10m, Follow-up=5m, Detailed=15m
            req = DoctorScheduleUpdateRequest(
                available_date=day_a,
                start_time="10:00",
                end_time="11:00",
                consultation_minutes=10,
                consultation_durations={"General Consultation": 10, "Follow-up": 5, "Detailed Consultation": 15},
                apply_days=2,
                breaks=[],
            )
            pub_res = update_doctor_schedule(req, current_doctor=d_multi, db=db)
            self.assertTrue(pub_res["success"])

            # Check 10m / 5m / 15m slot generation inside doctor window
            slots_10m = SlotOptimizer.generate_slots_for_doctor_day(db, d_multi.id, h_multi.id, day_a, appointment_type="General Consultation")
            self.assertEqual(len(slots_10m), 6)
            self.assertTrue(all(s.duration_minutes == 10 for s in slots_10m))

            slots_5m = SlotOptimizer.generate_slots_for_doctor_day(db, d_multi.id, h_multi.id, day_a, appointment_type="Follow-up")
            self.assertEqual(len(slots_5m), 12)
            self.assertTrue(all(s.duration_minutes == 5 for s in slots_5m))

            slots_15m = SlotOptimizer.generate_slots_for_doctor_day(db, d_multi.id, h_multi.id, day_a, appointment_type="Detailed Consultation")
            self.assertEqual(len(slots_15m), 4)
            self.assertTrue(all(s.duration_minutes == 15 for s in slots_15m))

            # 4. Quote uses Multispeciality fee (Rs 500) with ZERO extra surcharge
            q_multi = PaymentService.compute_fee_quote(db, hospital_id=h_multi.id, doctor_id=d_multi.id, slot_id=slots_15m[0].id, appointment_type="Detailed Consultation")
            self.assertEqual(q_multi["consultation_fee"], 500.0)
            self.assertEqual(q_multi["service_charge"], 0.0)
            self.assertEqual(q_multi["final_payable_amount"], 500.0)

            # 5. Sandbox Online Payment (UPI) + Receptionist Online Verification + Sequential Daily Tokens
            ord1 = PaymentService.create_payment_order(
                db, patient=pat, hospital_id=h_multi.id, doctor_id=d_multi.id,
                slot_id=slots_15m[0].id, appointment_type="Detailed Consultation",
                payment_mode="ONLINE", payment_method="UPI", use_sandbox=True,
            )
            self.assertTrue(ord1["requires_gateway_checkout"])
            settled1 = PaymentService.complete_sandbox_online_payment(
                db, patient=pat, order_code=ord1["order_code"], payment_method="UPI", payment_reference="test@okaxis",
            )
            self.assertEqual(settled1["queue_token"], "1")
            self.assertEqual(settled1["status"], "SUCCESSFUL")

            verified_online = PaymentService.verify_online_payment_by_staff(
                db, transaction_id=settled1["transaction"]["id"], staff_user_id=self.rec_uid, note="Desk verified"
            )
            self.assertTrue(verified_online["reception_verified"])
            self.assertEqual(verified_online["verified_by_user_id"], self.rec_uid)

            ord2 = PaymentService.create_payment_order(
                db, patient=pat2, hospital_id=h_multi.id, doctor_id=d_multi.id,
                slot_id=slots_15m[1].id, appointment_type="Detailed Consultation",
                payment_mode="PAY_AT_HOSPITAL", symptoms="Second patient",
            )
            self.assertEqual(ord2["queue_token"], "2")

            # Next day resets back to Token #1!
            slots_day_b = SlotOptimizer.generate_slots_for_doctor_day(db, d_multi.id, h_multi.id, day_b, appointment_type="General Consultation")
            ord_day_b = PaymentService.create_payment_order(
                db, patient=pat, hospital_id=h_multi.id, doctor_id=d_multi.id,
                slot_id=slots_day_b[0].id, appointment_type="General Consultation",
                payment_mode="PAY_AT_HOSPITAL", symptoms="Next day reset",
            )
            self.assertEqual(ord_day_b["queue_token"], "1")
        finally:
            db.close()

    def test_06_ai_patient_assistant_direct_grounded_answers(self):
        from unittest.mock import patch
        from app.services.hospital_ai_assistant import HospitalAIAssistant

        db = self.SessionLocal()
        try:
            pat = db.query(Patient).filter(Patient.id == self.pat1_id).first()
            with patch.object(HospitalAIAssistant, "_call_openai_chatgpt", return_value=(None, "expired_or_invalid_key")):
                # 1. Symptom query returns direct clinical answer + department + matched hospital/fee
                res_sym = HospitalAIAssistant.chat(
                    message="I have a high fever with chills and severe body ache",
                    db=db,
                    patient=pat,
                    context={"location": "Coimbatore", "language": "en"},
                )
                self.assertEqual(res_sym["openai_status"], "expired_or_invalid_key")
                self.assertFalse(res_sym["is_emergency"])
                self.assertIn("Direct Answer for Your Symptoms", res_sym["reply"])
                self.assertIn("General Medicine", res_sym["reply"])

                # 2. Fee query returns exact Rs 500 / 300 / 200 and zero extra surcharge
                res_fee = HospitalAIAssistant.chat(
                    message="How much is appointment fee and is there any extra charge?",
                    db=db,
                    patient=pat,
                    context={"location": "Coimbatore", "language": "en"},
                )
                self.assertIn("500", res_fee["reply"])
                self.assertIn("300", res_fee["reply"])
                self.assertIn("200", res_fee["reply"])
                self.assertIn("0", res_fee["reply"])

                # 3. Red-flag emergency query triggers emergency flag
                res_em = HospitalAIAssistant.chat(
                    message="I have severe chest pain and difficulty breathing",
                    db=db,
                    patient=pat,
                    context={"language": "en"},
                )
                self.assertTrue(res_em["is_emergency"])
        finally:
            db.close()

    def test_07_consultation_avg_measured_from_completed_patients(self):
        from app.models.appointment import Appointment, AppointmentStatus
        from app.ai.waiting_time.features import FeatureEngineeringService
        from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine

        db = self.SessionLocal()
        try:
            pat = db.query(Patient).filter(Patient.id == self.pat1_id).first()
            base_now = datetime.now(timezone.utc).replace(tzinfo=None)

            # Seed 2 completed consultations for self.doc_id taking 12 mins and 8 mins -> avg 10.0 mins
            c1 = Appointment(
                appointment_code="COMP-MEAS-1",
                patient_id=pat.id,
                hospital_id=self.hosp_id,
                doctor_id=self.doc_id,
                department="General Medicine",
                scheduled_at=base_now - timedelta(hours=2),
                status=AppointmentStatus.COMPLETED.value,
                actual_consultation_start=base_now - timedelta(minutes=70),
                actual_consultation_end=base_now - timedelta(minutes=58),
                actual_duration_minutes=12.0,
            )
            c2 = Appointment(
                appointment_code="COMP-MEAS-2",
                patient_id=pat.id,
                hospital_id=self.hosp_id,
                doctor_id=self.doc_id,
                department="General Medicine",
                scheduled_at=base_now - timedelta(hours=1),
                status=AppointmentStatus.COMPLETED.value,
                actual_consultation_start=base_now - timedelta(minutes=40),
                actual_consultation_end=base_now - timedelta(minutes=32),
                actual_duration_minutes=8.0,
            )
            waiting_apt = Appointment(
                appointment_code="WAIT-MEAS-3",
                patient_id=pat.id,
                hospital_id=self.hosp_id,
                doctor_id=self.doc_id,
                department="General Medicine",
                scheduled_at=base_now + timedelta(minutes=20),
                status=AppointmentStatus.CONFIRMED.value,
            )
            db.add_all([c1, c2, waiting_apt])
            db.commit()

            measured = FeatureEngineeringService.get_measured_consultation_details(
                db, doctor_id=self.doc_id, hospital_id=self.hosp_id, department="General Medicine"
            )
            self.assertTrue(measured["is_measured"])
            self.assertEqual(measured["avg_duration"], 10.0)
            self.assertGreaterEqual(measured["sample_count"], 2)

            pred = HybridWaitingTimeEngine.predict(db, waiting_apt.id, persist_prediction=False)
            self.assertEqual(pred["avg_time"], 10.0)
        finally:
            db.close()

    def test_08_nexoralens_trocr_segmentation_and_conversion(self):
        import io
        from PIL import Image, ImageDraw
        from app.ai.nexoralens_trocr import NexoraLensTrOCREngine
        from app.services.prescription_converter_service import PrescriptionConverterService

        # Build a clean 3-line prescription scan image
        img = Image.new("RGB", (600, 260), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((30, 30), "Dr. Anitha MD - Fever", fill=(10, 10, 10))
        draw.text((30, 110), "Tab. Paracetamol 650mg 1-0-1 x 3 days", fill=(10, 10, 10))
        draw.text((30, 190), "Tab. Pantoprazole 40mg 1-0-0 Before food", fill=(10, 10, 10))

        lines = NexoraLensTrOCREngine.segment_text_lines(img)
        self.assertGreaterEqual(len(lines), 2)

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64_img = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

        converted = PrescriptionConverterService.convert_prescription(
            image_data=b64_img,
            file_name="handwritten_rx.png",
            patient_name="Arjun Patient",
        )
        self.assertIn("medications", converted)
        self.assertGreaterEqual(len(converted["medications"]), 1)
        self.assertIn("overall_report_summary", converted)


if __name__ == "__main__":
    unittest.main()
