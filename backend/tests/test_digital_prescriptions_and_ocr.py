"""End-to-end tests for the 433-Issue Prescription Engine, Doctor-Patient e-Rx sync, and NexoraLens WinRT OCR."""

import base64
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.prescription_engine import DigitalPrescriptionEngine
from app.api.appointments import _serialize_appointment
from app.api.doctors import (
    DoctorMedicationItem,
    DoctorPrescriptionUploadRequest,
    get_doctor_dashboard_stats,
    get_doctor_prescription_assist,
    upload_doctor_digital_prescription,
)
from app.database.session import Base
from app.models.appointment import Appointment, AppointmentStatus, AppointmentQueue
from app.models.hospital import Hospital, VerificationStatus
from app.models.user import Doctor, Patient, User, UserRole
from app.services.prescription_converter_service import PrescriptionConverterService


class TestDigitalPrescriptionsAndOCR(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        cls.Session = sessionmaker(bind=cls.engine)
        Base.metadata.create_all(bind=cls.engine)

    def test_433_prescription_engine_training_and_guidance(self):
        metrics = DigitalPrescriptionEngine.train_and_save(force_retrain=True)
        self.assertEqual(metrics["total_records"], 433)
        self.assertGreaterEqual(metrics["safety_rules"], 9)
        self.assertGreaterEqual(metrics["category_accuracy"], 95.0)
        self.assertGreaterEqual(metrics["top3_recall"], 95.0)

        assist = DigitalPrescriptionEngine.suggest_for_issue("Acid reflux (GERD)", "heartburn")
        self.assertEqual(assist["health_issue"], "Acid reflux (GERD)")
        self.assertIn("Acid-reducing", assist["medicine_category"])
        self.assertTrue(assist["important_cautions"])
        self.assertTrue(assist["when_to_seek_help"])
        self.assertTrue(assist["safety_note"])

    def test_doctor_portal_uploads_prescription_visible_to_patient(self):
        db = self.Session()
        try:
            doc_user = User(
                username="dr_rx_test",
                password_hash="x",
                role=UserRole.DOCTOR.value,
                mobile_number="9900011223",
                is_active=True,
            )
            pat_user = User(
                username="pat_rx_test",
                password_hash="x",
                role=UserRole.PATIENT.value,
                mobile_number="9900011224",
                is_active=True,
            )
            db.add_all([doc_user, pat_user])
            db.flush()

            hospital = Hospital(
                hospital_code="H-RX-01",
                name="KMCH Multi-Specialty Hospital",
                hospital_type="Multispecialty",
                address="Avinashi Road",
                city="Coimbatore",
                state="Tamil Nadu",
                latitude=11.04,
                longitude=77.03,
                phone="+91 422 4323800",
                working_hours="24 Hours",
                verified_by_mednexora=True,
                verification_status=VerificationStatus.VERIFIED.value,
                approved_for_listing=True,
                active=True,
            )
            db.add(hospital)
            db.flush()

            doctor = Doctor(
                user_id=doc_user.id,
                doctor_id="DOC-RX-1",
                full_name="Dr. Priya Menon",
                specialization="General Medicine",
                hospital_id=hospital.id,
                active=True,
                approved_for_booking=True,
            )
            patient = Patient(
                user_id=pat_user.id,
                full_name="Karthik Subramanian",
                age=34,
                gender="Male",
                blood_group="B+",
            )
            db.add_all([doctor, patient])
            db.flush()

            now = datetime.now(timezone.utc)
            apt = Appointment(
                appointment_code="MED-RX-901",
                patient_id=patient.id,
                hospital_id=hospital.id,
                doctor_id=doctor.id,
                department="General Medicine",
                appointment_type="General Consultation",
                symptoms="Fever and indigestion",
                status=AppointmentStatus.IN_CONSULTATION.value,
                scheduled_at=now,
            )
            db.add(apt)
            db.flush()
            db.add(
                AppointmentQueue(
                    appointment_id=apt.id,
                    token="T-901",
                    queue_position=1,
                    estimated_wait_minutes=0,
                    queue_status="IN_CONSULTATION",
                )
            )
            db.commit()

            assist = get_doctor_prescription_assist(query="Fever", symptoms="high temperature", current_doctor=doctor)
            self.assertEqual(assist["health_issue"], "Fever")

            res = upload_doctor_digital_prescription(
                appointment_id=apt.id,
                payload=DoctorPrescriptionUploadRequest(
                    diagnosis="Viral Fever & Mild Gastritis",
                    patient_plain_summary="Mild seasonal viral fever with stomach acidity; rests safely with hydration.",
                    clinical_advice="Drink 2.5L clean water daily and avoid spicy meals.",
                    follow_up_date="Review in 5 days",
                    cautions="Do not combine other paracetamol products.",
                    vitals={"blood_pressure": "118/78 mmHg", "pulse": "80 bpm", "temperature": "100.2°F", "spo2": "99%"},
                    medications=[
                        DoctorMedicationItem(
                            name="Paracetamol 650mg",
                            brand="Dolo 650",
                            type="Tablet",
                            route="Oral (By Mouth)",
                            dosage="1 Tablet",
                            frequency="Twice daily (1-0-1)",
                            duration="3 Days",
                            meal_relation="AFTER_FOOD",
                            timing={"morning": True, "afternoon": False, "evening": False, "night": True},
                            purpose="Reduces fever and body ache",
                        ),
                        DoctorMedicationItem(
                            name="Pantoprazole 40mg",
                            brand="Pan 40",
                            type="Tablet",
                            route="Oral (By Mouth)",
                            dosage="1 Tablet",
                            frequency="Once daily (1-0-0)",
                            duration="5 Days",
                            meal_relation="BEFORE_FOOD",
                            timing={"morning": True, "afternoon": False, "evening": False, "night": False},
                            purpose="Protects stomach lining",
                        ),
                    ],
                    mark_completed=True,
                ),
                current_doctor=doctor,
                db=db,
            )

            self.assertTrue(res["success"])
            dash = get_doctor_dashboard_stats(target_date=now.date(), current_doctor=doctor, db=db)
            self.assertTrue(dash["active_queue"][0]["has_prescription"])

            patient_serialized = _serialize_appointment(apt, db=db)
            self.assertEqual(patient_serialized["diagnosis"], "Viral Fever & Mild Gastritis")
            rx_obj = json.loads(patient_serialized["prescription"])
            self.assertEqual(len(rx_obj["medications"]), 2)
            self.assertEqual(rx_obj["medications"][0]["purpose"], "Reduces fever and body ache")
            self.assertTrue(len(rx_obj["daily_schedule"]) >= 2)
            self.assertIn("patient_plain_summary", rx_obj)
            self.assertIn("when_to_seek_help", rx_obj)
        finally:
            db.close()

    @unittest.skipUnless(os.name == "nt", "Windows WinRT OCR runs on Windows")
    def test_nexoralens_real_image_winrt_ocr_and_conversion(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = Path(tmpdir) / "real_camera_rx.png"
            ps_script = f"""
Add-Type -AssemblyName System.Drawing
$bmp = New-Object System.Drawing.Bitmap(960, 540)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.Clear([System.Drawing.Color]::White)
$fH = New-Object System.Drawing.Font('Arial', 22, [System.Drawing.FontStyle]::Bold)
$fB = New-Object System.Drawing.Font('Arial', 18)
$g.DrawString('Apollo Medical Centre, Coimbatore', $fH, [System.Drawing.Brushes]::Black, 30, 30)
$g.DrawString('Dr. Arjun Rao, MD', $fB, [System.Drawing.Brushes]::Black, 30, 80)
$g.DrawString('Diagnosis: Typhoid Fever', $fB, [System.Drawing.Brushes]::Black, 30, 130)
$g.DrawString('1. Tab Azithromycin 500mg 1-0-0 After Food 5 Days', $fB, [System.Drawing.Brushes]::Black, 30, 210)
$g.DrawString('2. Tab Dolo 650mg 1-0-1 After Food 3 Days', $fB, [System.Drawing.Brushes]::Black, 30, 270)
$g.DrawString('3. Tab Pan 40mg 1-0-0 Before Food 5 Days', $fB, [System.Drawing.Brushes]::Black, 30, 330)
$g.Dispose()
$bmp.Save('{str(img_path).replace("'", "''")}', [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"""
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", ps_script],
                check=True,
                capture_output=True,
            )
            b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
            data_url = f"data:image/png;base64,{b64}"

        converted = PrescriptionConverterService.convert_prescription(
            image_data=data_url,
            file_name="generic_camera_photo.png",
            patient_name="Ravi Kumar",
        )

        self.assertTrue(
            any(tag in str(converted.get("ocr_engine")) for tag in ("WINRT_OPTICAL_OCR", "TRAINED_MEDNEXORA_TROCR")),
            f"Unexpected ocr_engine: {converted.get('ocr_engine')}",
        )
        self.assertIn("Apollo", converted.get("hospital_name", ""))
        self.assertIn("Arjun Rao", converted.get("doctor_name", ""))
        self.assertIn("Typhoid", converted.get("diagnosis", ""))

        med_names = " ".join((m.get("brand") or m.get("name") or "") for m in converted["medications"]).lower()
        self.assertIn("azithromycin", med_names)
        self.assertIn("dolo", med_names)
        self.assertIn("pan", med_names)
        self.assertGreaterEqual(len(converted["daily_schedule"]), 2)
        self.assertTrue(converted.get("cautions"))
