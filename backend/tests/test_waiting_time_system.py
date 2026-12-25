"""
MedNexora AI/ML/DL & Real-Time Scheduling Automated Test Suite.
Verifies all 20 clinical scenarios and architectural requirements specified
in the Master Implementation Plan.
"""
import unittest
import os
import json
from datetime import datetime, date, time, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import Base
from app.models.user import User, Patient, Doctor, Admin, UserRole
from app.models.hospital import Hospital, Department
from app.models.appointment import (
    Appointment, AppointmentQueue, AppointmentSlot, AppointmentStatus, AppointmentType,
    DoctorAvailability, DoctorBreak, DoctorLeave, DoctorStatus, EmergencyCase,
    EmergencyArrivalStatus, EmergencyPriority, QueueEvent, QueueEventType,
    WaitingTimePrediction, WaitingTimeActual, MLModelRegistry, LLMInteraction
)
from app.ai.waiting_time.features import FeatureEngineeringService, APPOINTMENT_TYPE_DEFAULT_MINUTES
from app.ai.waiting_time.baseline_estimator import BaselineWaitTimeEstimator
from app.ai.waiting_time.ml_models import MLModelManager
from app.ai.waiting_time.dl_models import DLModelManager
from app.ai.waiting_time.hybrid_engine import HybridWaitingTimeEngine
from app.services.event_processor import QueueEventProcessor
from app.llm.service import LLMPatientService
from app.llm.safety import ClinicalSafetyInterceptor
from app.llm.schemas import PatientIntentType, ClinicalUrgency


class TestMedNexoraWaitingTimeSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Use an in-memory SQLite database for test isolation
        cls.engine = create_engine("sqlite:///:memory:", echo=False)
        cls.Session = sessionmaker(bind=cls.engine)
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", echo=False)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()

        # Seed test hospital and doctor
        self.hospital = Hospital(
            hospital_code="KMCH-01", name="Kovai Medical Center", hospital_type="Tertiary",
            address="Avinashi Road", city="Coimbatore", latitude=11.04, longitude=77.03,
            phone="+91 422 4323800", verified_by_mednexora=True, verification_status="VERIFIED"
        )
        self.db.add(self.hospital)
        self.db.flush()

        self.doc_user = User(username="dr_sharma", password_hash="hash", role=UserRole.DOCTOR.value, mobile_number="9999900001")
        self.db.add(self.doc_user)
        self.db.flush()

        self.doctor = Doctor(
            user_id=self.doc_user.id, doctor_id="DOC1001", full_name="Dr. Rajesh Sharma",
            specialization="Cardiology", hospital_id=self.hospital.id, active=True, approved_for_booking=True
        )
        self.db.add(self.doctor)
        self.db.flush()

        # Seed patient
        self.pat_user = User(username="pat_john", password_hash="hash", role=UserRole.PATIENT.value, mobile_number="9999900002")
        self.db.add(self.pat_user)
        self.db.flush()

        self.patient = Patient(user_id=self.pat_user.id, full_name="John Doe", location="Coimbatore")
        self.db.add(self.patient)

        # Seed today's doctor availability (9:00 AM - 5:00 PM, 20m duration)
        today = datetime.now(timezone.utc).date()
        self.avail = DoctorAvailability(
            doctor_id=self.doctor.id,
            available_date=today,
            day_of_week=today.strftime("%A"),
            start_time="09:00",
            end_time="17:00",
            consultation_minutes=20,
            status=DoctorStatus.AVAILABLE.value,
            is_available=True
        )
        self.db.add(self.avail)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)

    # --- Scenario 1: Standard Queue Progression ---
    def test_scenario_01_standard_queue_progression(self):
        today = datetime.now(timezone.utc).date()
        # Create 3 waiting appointments
        apts = []
        for i in range(1, 4):
            apt = Appointment(
                appointment_code=f"APT-01-{i}", patient_id=self.patient.id, hospital_id=self.hospital.id,
                doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
                scheduled_at=datetime.combine(today, time(9, (i - 1) * 20))
            )
            self.db.add(apt)
            self.db.flush()
            q = AppointmentQueue(appointment_id=apt.id, token=f"T-10{i}", queue_position=i, estimated_wait_minutes=i*20, queue_status="WAITING")
            self.db.add(q)
            apts.append(apt)
        self.db.commit()

        # Patient 3 has 2 patients ahead -> expected wait ~40m
        pred = HybridWaitingTimeEngine.predict(self.db, apts[2].id, preferred_model="BASELINE", persist_prediction=False)
        self.assertEqual(pred["patients_ahead"], 2)
        self.assertAlmostEqual(pred["estimated_wait_minutes"], 40.0, delta=5.0)

    # --- Scenario 2: Doctor Starts Late ---
    def test_scenario_02_doctor_lateness(self):
        today = datetime.now(timezone.utc).date()
        apt = Appointment(
            appointment_code="APT-02-1", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
            scheduled_at=datetime.combine(today, time(9, 0))
        )
        self.db.add(apt)
        self.db.flush()
        q = AppointmentQueue(appointment_id=apt.id, token="T-201", queue_position=1, estimated_wait_minutes=20, queue_status="WAITING")
        self.db.add(q)
        self.db.commit()

        # Doctor was scheduled at 9:00 AM, but current time is 9:25 AM and doctor hasn't started
        late_clock = datetime.combine(today, time(9, 25)).replace(tzinfo=timezone.utc)
        features = FeatureEngineeringService.extract_features_for_appointment(self.db, apt.id, current_time=late_clock)
        self.assertGreaterEqual(features["features"]["doctor_delay_minutes"], 25.0)

    # --- Scenario 3: Consultation Overrun ---
    def test_scenario_03_consultation_overrun(self):
        today = datetime.now(timezone.utc).date()
        # Active appointment in consultation started 35 mins ago (overrun by 15 mins)
        active_apt = Appointment(
            appointment_code="APT-03-ACTIVE", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.IN_CONSULTATION.value,
            scheduled_at=datetime.combine(today, time(9, 0)),
            actual_consultation_start=datetime.combine(today, time(9, 0))
        )
        self.db.add(active_apt)

        # Next waiting appointment
        next_apt = Appointment(
            appointment_code="APT-03-NEXT", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
            scheduled_at=datetime.combine(today, time(9, 20))
        )
        self.db.add(next_apt)
        self.db.flush()
        self.db.add(AppointmentQueue(appointment_id=next_apt.id, token="T-302", queue_position=2, estimated_wait_minutes=20, queue_status="WAITING"))
        self.db.commit()

        # Evaluate estimate at 9:35 AM (35 mins elapsed)
        clock_35m = datetime.combine(today, time(9, 35)).replace(tzinfo=timezone.utc)
        estimate = BaselineWaitTimeEstimator.calculate_estimate(self.db, next_apt.id, current_time=clock_35m)
        self.assertTrue(any("running" in factor.lower() for factor in estimate["top_factors"]))

    # --- Scenario 4: Fast Consultation ---
    def test_scenario_04_fast_consultation(self):
        today = datetime.now(timezone.utc).date()
        apt1 = Appointment(
            appointment_code="APT-04-1", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.IN_CONSULTATION.value,
            scheduled_at=datetime.combine(today, time(9, 0)), actual_consultation_start=datetime.combine(today, time(9, 0))
        )
        self.db.add(apt1)
        self.db.flush()

        # Consultation completed early in 12m
        end_time = datetime.combine(today, time(9, 12))
        QueueEventProcessor.process_event(
            self.db, event_type=QueueEventType.CONSULTATION_COMPLETED.value, doctor_id=self.doctor.id,
            appointment_id=apt1.id, event_time=end_time
        )
        self.assertEqual(apt1.status, AppointmentStatus.COMPLETED.value)
        self.assertAlmostEqual(apt1.actual_duration_minutes, 12.0, delta=1.0)

    # --- Scenario 5: Emergency Patient Arrival ---
    def test_scenario_05_emergency_patient_arrival(self):
        today = datetime.now(timezone.utc).date()
        apt = Appointment(
            appointment_code="APT-05-WAITING", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
            scheduled_at=datetime.combine(today, time(10, 0))
        )
        self.db.add(apt)
        self.db.flush()
        self.db.add(AppointmentQueue(appointment_id=apt.id, token="T-501", queue_position=1, estimated_wait_minutes=15, queue_status="WAITING"))
        self.db.commit()

        # Emergency case inserted
        emg = EmergencyCase(
            case_id="EMG-TEST-05", hospital_id=self.hospital.id, assigned_doctor_id=self.doctor.id,
            patient_name="Emergency Victim", patient_phone="911", patient_symptoms="Severe hemorrhage",
            arrival_status=EmergencyArrivalStatus.ARRIVED.value, priority=EmergencyPriority.CRITICAL.value
        )
        self.db.add(emg)
        self.db.commit()

        pred = BaselineWaitTimeEstimator.calculate_estimate(self.db, apt.id)
        # Waiting time must reflect emergency surge delay
        self.assertGreaterEqual(pred["estimated_wait_minutes"], 25.0)
        self.assertTrue(any("emergency" in f.lower() for f in pred["top_factors"]))

    # --- Scenario 6: Patient No-Show ---
    def test_scenario_06_patient_no_show(self):
        today = datetime.now(timezone.utc).date()
        apt1 = Appointment(
            appointment_code="APT-06-1", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
            scheduled_at=datetime.combine(today, time(9, 0))
        )
        apt2 = Appointment(
            appointment_code="APT-06-2", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
            scheduled_at=datetime.combine(today, time(9, 20))
        )
        self.db.add_all([apt1, apt2])
        self.db.flush()
        self.db.add(AppointmentQueue(appointment_id=apt1.id, token="T-601", queue_position=1, estimated_wait_minutes=20, queue_status="WAITING"))
        self.db.add(AppointmentQueue(appointment_id=apt2.id, token="T-602", queue_position=2, estimated_wait_minutes=40, queue_status="WAITING"))
        self.db.commit()

        # Patient 1 marked NO_SHOW
        QueueEventProcessor.process_event(
            self.db, event_type=QueueEventType.PATIENT_NO_SHOW.value, doctor_id=self.doctor.id,
            appointment_id=apt1.id
        )
        self.assertEqual(apt1.status, AppointmentStatus.NO_SHOW.value)
        # Patient 2 queue position compacted to 1
        q2 = self.db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == apt2.id).first()
        self.assertEqual(q2.queue_position, 1)

    # --- Scenario 7: Patient Cancellation ---
    def test_scenario_07_patient_cancellation(self):
        today = datetime.now(timezone.utc).date()
        apt = Appointment(
            appointment_code="APT-07-CANCEL", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.CONFIRMED.value,
            scheduled_at=datetime.combine(today, time(11, 0))
        )
        self.db.add(apt)
        self.db.flush()
        self.db.add(AppointmentQueue(appointment_id=apt.id, token="T-701", queue_position=1, estimated_wait_minutes=20, queue_status="CONFIRMED"))
        self.db.commit()

        QueueEventProcessor.process_event(
            self.db, event_type=QueueEventType.PATIENT_CANCELLED.value, doctor_id=self.doctor.id,
            appointment_id=apt.id
        )
        self.assertEqual(apt.status, AppointmentStatus.CANCELLED.value)
        q = self.db.query(AppointmentQueue).filter(AppointmentQueue.appointment_id == apt.id).first()
        self.assertIsNone(q)

    # --- Scenario 8: Doctor Break / Rest ---
    def test_scenario_08_doctor_break(self):
        QueueEventProcessor.process_event(
            self.db, event_type=QueueEventType.DOCTOR_BREAK_STARTED.value, doctor_id=self.doctor.id
        )
        avail = self.db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == self.doctor.id).first()
        self.assertEqual(avail.status, DoctorStatus.UNAVAILABLE.value)

        QueueEventProcessor.process_event(
            self.db, event_type=QueueEventType.DOCTOR_BREAK_ENDED.value, doctor_id=self.doctor.id
        )
        self.db.refresh(avail)
        self.assertEqual(avail.status, DoctorStatus.AVAILABLE.value)

    # --- Scenario 9: Doctor Availability Change & Conflict Detection ---
    def test_scenario_09_availability_change_and_conflict(self):
        today = datetime.now(timezone.utc).date()
        # Appointment confirmed at 4:30 PM
        apt = Appointment(
            appointment_code="APT-09-CONFLICT", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.CONFIRMED.value,
            scheduled_at=datetime.combine(today, time(16, 30))
        )
        self.db.add(apt)
        self.db.commit()

        # Doctor shifts end time earlier to 3:00 PM (15:00)
        from app.schemas.appointment import DoctorScheduleUpdateRequest
        req = DoctorScheduleUpdateRequest(
            available_date=today, start_time="09:00", end_time="15:00", consultation_minutes=20, breaks=[]
        )
        from app.api.doctors import update_doctor_schedule
        res = update_doctor_schedule(req, current_doctor=self.doctor, db=self.db)
        self.assertGreaterEqual(res["conflicts_identified"], 1)

    # --- Scenario 10: Varying Durations by Appointment Type ---
    def test_scenario_10_varying_appointment_type_durations(self):
        today = datetime.now(timezone.utc).date()
        avail = self.db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == self.doctor.id).first()
        avail.consultation_durations_json = json.dumps({
            "General Consultation": 20, "Follow-up": 10, "Specialist Consultation": 25, "Detailed Consultation": 30
        })
        self.db.commit()

        # Create follow-up appointment ahead
        apt_followup = Appointment(
            appointment_code="APT-10-FU", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", appointment_type="Follow-up",
            status=AppointmentStatus.WAITING.value, scheduled_at=datetime.combine(today, time(9, 0))
        )
        apt_target = Appointment(
            appointment_code="APT-10-TGT", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", appointment_type="General Consultation",
            status=AppointmentStatus.WAITING.value, scheduled_at=datetime.combine(today, time(9, 20))
        )
        self.db.add_all([apt_followup, apt_target])
        self.db.flush()
        self.db.add(AppointmentQueue(appointment_id=apt_followup.id, token="T-FU", queue_position=1, estimated_wait_minutes=10, queue_status="WAITING"))
        self.db.add(AppointmentQueue(appointment_id=apt_target.id, token="T-TGT", queue_position=2, estimated_wait_minutes=20, queue_status="WAITING"))
        self.db.commit()

        est = BaselineWaitTimeEstimator.calculate_estimate(self.db, apt_target.id)
        # Preceding is a 10 min follow-up -> target wait should be 10m (not default 20m)
        self.assertAlmostEqual(est["estimated_wait_minutes"], 10.0, delta=2.0)

    # --- Scenario 11: Emergency Duty Interruption ---
    def test_scenario_11_emergency_duty_interruption(self):
        QueueEventProcessor.process_event(
            self.db, event_type=QueueEventType.EMERGENCY_ADDED.value, doctor_id=self.doctor.id
        )
        avail = self.db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == self.doctor.id).first()
        self.assertEqual(avail.status, DoctorStatus.EMERGENCY_DUTY.value)

    # --- Scenario 12: Recovery After Emergency ---
    def test_scenario_12_recovery_after_emergency(self):
        QueueEventProcessor.process_event(
            self.db, event_type=QueueEventType.EMERGENCY_COMPLETED.value, doctor_id=self.doctor.id
        )
        avail = self.db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == self.doctor.id).first()
        self.assertEqual(avail.status, DoctorStatus.AVAILABLE.value)

    # --- Scenario 13: Zero Queue Wait ---
    def test_scenario_13_zero_queue_wait(self):
        today = datetime.now(timezone.utc).date()
        apt = Appointment(
            appointment_code="APT-13-EMPTY", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
            scheduled_at=datetime.combine(today, time(10, 0))
        )
        self.db.add(apt)
        self.db.flush()
        self.db.add(AppointmentQueue(appointment_id=apt.id, token="T-13", queue_position=1, estimated_wait_minutes=0, queue_status="WAITING"))
        self.db.commit()

        pred = HybridWaitingTimeEngine.predict(self.db, apt.id, persist_prediction=False)
        self.assertEqual(pred["patients_ahead"], 0)
        self.assertAlmostEqual(pred["estimated_wait_minutes"], 0.0, delta=2.0)

    # --- Scenario 14: Linear Regression Baseline Evaluation ---
    def test_scenario_14_linear_regression_evaluation(self):
        ml_results = MLModelManager.train_and_evaluate_all(save_artifacts=False)
        lr = ml_results["results"]["LINEAR_REGRESSION"]
        self.assertIn("mae", lr)
        self.assertIn("rmse", lr)
        self.assertIn("r2", lr)
        self.assertGreater(lr["training_samples"], 50)

    # --- Scenario 15: Random Forest Regressor Evaluation ---
    def test_scenario_15_random_forest_evaluation(self):
        ml_results = MLModelManager.train_and_evaluate_all(save_artifacts=False)
        rf = ml_results["results"]["RANDOM_FOREST"]
        self.assertIn("mae", rf)
        self.assertLess(rf["mae"], 15.0)

    # --- Scenario 16: Gradient Boosting Regressor Evaluation ---
    def test_scenario_16_gradient_boosting_evaluation(self):
        ml_results = MLModelManager.train_and_evaluate_all(save_artifacts=False)
        gb = ml_results["results"]["GRADIENT_BOOSTING"]
        self.assertIn("mae", gb)
        self.assertLess(gb["mae"], 15.0)

    # --- Scenario 17: LSTM Sequential Queue Delay Evaluation ---
    def test_scenario_17_lstm_sequence_evaluation(self):
        dl_results = DLModelManager.train_and_evaluate_dl(epochs=5, save_artifacts=False)
        lstm = dl_results["results"]["LSTM"]
        self.assertIn("mae", lstm)
        self.assertGreater(lstm["training_samples"], 50)

    # --- Scenario 18: GRU Sequential Queue Delay Evaluation ---
    def test_scenario_18_gru_sequence_evaluation(self):
        dl_results = DLModelManager.train_and_evaluate_dl(epochs=5, save_artifacts=False)
        gru = dl_results["results"]["GRU"]
        self.assertIn("mae", gru)
        self.assertGreater(gru["training_samples"], 50)

    # --- Scenario 19: LLM Patient Intent Parsing & Grounded Explainer ---
    def test_scenario_19_llm_intent_parsing_and_grounded_explainer(self):
        today = datetime.now(timezone.utc).date()
        apt = Appointment(
            appointment_code="APT-19-EXPLAIN", patient_id=self.patient.id, hospital_id=self.hospital.id,
            doctor_id=self.doctor.id, department="Cardiology", status=AppointmentStatus.WAITING.value,
            scheduled_at=datetime.combine(today, time(10, 0))
        )
        self.db.add(apt)
        self.db.flush()
        self.db.add(AppointmentQueue(appointment_id=apt.id, token="T-19", queue_position=2, estimated_wait_minutes=25, queue_status="WAITING"))
        self.db.commit()

        # Intent parsing
        parsed = LLMPatientService.understand_patient_request(self.db, "Why is my consultation delayed?", appointment_id=apt.id)
        self.assertEqual(parsed.intent, PatientIntentType.EXPLAIN_DELAY)
        self.assertIn("Rajesh Sharma", parsed.explanation)

        # Grounded Explainer
        explained = LLMPatientService.explain_waiting_time(self.db, apt.id)
        self.assertIn("Rajesh Sharma", explained.doctor_name)
        self.assertEqual(explained.disclaimer, "Estimated — not guaranteed")

    # --- Scenario 20: Clinical Safety Emergency Keyword Triage Interception ---
    def test_scenario_20_safety_triage_interception(self):
        is_emg, symptom = ClinicalSafetyInterceptor.evaluate("Doctor, I have crushing chest pain and shortness of breath!")
        self.assertTrue(is_emg)
        self.assertIn("chest pain", symptom.lower())

        resp = LLMPatientService.understand_patient_request(self.db, "Patient is experiencing severe bleeding from leg")
        self.assertEqual(resp.urgency, ClinicalUrgency.CRITICAL_EMERGENCY)
        self.assertTrue(resp.safety_escalation)
        self.assertIn("108", resp.emergency_contact)


if __name__ == "__main__":
    unittest.main()
