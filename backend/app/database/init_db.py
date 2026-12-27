import json
import logging
import os
import uuid
from datetime import date, datetime, timedelta, time, timezone
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.permissions import ALL_PERMISSION_KEYS
from app.ai.clinical_engine import ClinicalIntelligenceEngine
from app.database.session import Base, engine, SessionLocal
from app.database.hospital_directory_seed import seed_starter_hospital_directory
from app.database.hospital_clinical_assignment import assign_health_issues_to_all_hospitals
from app.models.user import User, Patient, Doctor, Admin, Receptionist, UserRole
from app.models.hospital import Hospital, HospitalImage, Department, Treatment, ImageType, VerificationStatus
from app.models.support import HospitalFacility, HospitalFeedback
from app.models.doctor_portal import PatientClinicalRecord, DoctorHoliday, DoctorSessionLog
from app.models.admin_portal import (
    HospitalVerificationDocument,
    SystemSetting,
    NotificationAnnouncement,
    ComplaintRecord,
)
from app.models.receptionist_emergency import (
    ReceptionistSessionLog,
    UrgentAppointmentRequest,
    EmergencyStatusHistory,
    EmergencyNotificationLog,
)
from app.models.appointment import (
    DoctorAvailability, DoctorBreak, DoctorLeave, AppointmentSlot, Appointment,
    AppointmentQueue, AppointmentStatus, AppointmentType, SlotStatus, DoctorStatus,
    EmergencyCase, EmergencyArrivalStatus, EmergencyPriority, HelpRequest, Notification
)
from app.ai.appointment_engine.slot_optimizer import SlotOptimizer
from app.ai.appointment_engine.queue_manager import QueueManager

logger = logging.getLogger(__name__)


def init_db(db: Session = None):
    """
    Creates all database tables and seeds comprehensive multi-hospital,
    treatment, doctor schedule, emergency, and help desk records.
    """
    Base.metadata.create_all(bind=engine)
    _apply_compatible_schema_updates()

    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        # Check if already seeded with rich dataset
        existing_admin = db.query(User).filter(User.username == "admin").first()
        hospital_count = db.query(Hospital).count()
        if existing_admin and hospital_count >= 8:
            logger.info("Database already populated with %d hospitals and core users.", hospital_count)
            if os.getenv("SKIP_STARTUP_SEED", "").strip().lower() in {"1", "true", "yes"}:
                logger.info("SKIP_STARTUP_SEED is enabled; skipping startup backfill and AI pre-warm.")
                return
            admin_profile = db.query(Admin).filter(Admin.user_id == existing_admin.id).first()
            if admin_profile and not admin_profile.permissions:
                admin_profile.access_level = "SUPER_ADMIN"
                admin_profile.permissions = json.dumps(ALL_PERMISSION_KEYS)
                admin_profile.allowed_cities = json.dumps(["ALL"])
                db.commit()
            seed_starter_hospital_directory(db)
            try:
                ClinicalIntelligenceEngine.initialize()
                assign_health_issues_to_all_hospitals(db)
            except Exception as cli_err:
                logger.warning(f"Clinical engine/assignment startup step skipped: {cli_err}")
            try:
                from app.api.hospitals import ensure_hospital_has_doctors, ensure_complete_doctor_details

                for h_row in db.query(Hospital).filter(Hospital.active.is_(True)).all():
                    ensure_hospital_has_doctors(db, h_row)
                hosp_map = {h.id: h for h in db.query(Hospital).all()}
                for idx_d, d_row in enumerate(db.query(Doctor).all(), start=1):
                    ensure_complete_doctor_details(db, d_row, hosp_map.get(d_row.hospital_id), idx_d)
                db.commit()
            except Exception as doc_sync_err:
                logger.warning(f"Doctor backfill notice: {doc_sync_err}")
            _ensure_slots_and_emergencies(db)
            _ensure_receptionists(db)
            return

        logger.info("Seeding comprehensive MedNexora multi-hospital ecosystem...")

        # 1. Seed Admin User
        if not existing_admin:
            admin_user = User(
                username="admin",
                password_hash=hash_password("AdminPassword123!"),
                role=UserRole.ADMIN.value,
                mobile_number="9900000001",
                is_active=True
            )
            db.add(admin_user)
            db.flush()
            admin_profile = Admin(
                user_id=admin_user.id,
                access_level="SUPER_ADMIN",
                permissions=json.dumps(ALL_PERMISSION_KEYS),
                allowed_cities=json.dumps(["ALL"]),
            )
            db.add(admin_profile)
            db.commit()

        # 2. Seed Realistic Multi-Hospital Dataset (12 Comprehensive Hospitals)
        hospitals_seed = [
            {
                "code": "KMCH-CBE-01",
                "name": "Kovai Medical Center and Hospital (KMCH)",
                "type": "Super Specialty Tertiary Care",
                "desc": "A premier 1000-bed multi-disciplinary super-specialty hospital with advanced multi-organ transplant units and a 24/7 Level-1 trauma center.",
                "address": "99, Avinashi Road, Civil Aerodrome Post, Peelamedu",
                "area": "Peelamedu",
                "city": "Coimbatore",
                "district": "Coimbatore",
                "state": "Tamil Nadu",
                "postal_code": "641014",
                "lat": 11.0427,
                "lng": 77.0371,
                "place_id": "ChIJ_zXn8qjOqDsRvKx1gP6hY7A",
                "phone": "+91 422 4323800",
                "emergency_phone": "+91 422 4323801",
                "website": "https://www.kmchhospitals.com",
                "maps_url": "https://maps.google.com/?q=11.0427,77.0371",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 1000,
                "ext_rating": 4.6,
                "ext_count": 4820,
                "med_rating": 4.8,
                "med_count": 520,
                "image_url": "https://images.unsplash.com/photo-1587351021759-3e566b6af7cc?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1587351021759-3e566b6af7cc?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Main Hospital Campus & Entrance"),
                    ("https://images.unsplash.com/photo-1519494026892-80bbd2d6fd0d?auto=format&fit=crop&w=1200&q=80", ImageType.RECEPTION.value, "Central Patient Admissions & Help Desk"),
                    ("https://images.unsplash.com/photo-1516549655169-df83a0774514?auto=format&fit=crop&w=1200&q=80", ImageType.EMERGENCY.value, "24/7 Red-Zone Resuscitation Bay"),
                    ("https://images.unsplash.com/photo-1579684385127-1ef15d508118?auto=format&fit=crop&w=1200&q=80", ImageType.ICU.value, "Cardiac Intensive Care Unit (CCU)"),
                ],
                "departments": [
                    ("Cardiology", "Advanced interventional cardiology, electrophysiology, and open heart surgery.", [
                        ("Heart consultation", "Comprehensive diagnostic evaluation by senior cardiologists", "Consultation", False, True, "₹800"),
                        ("ECG (12-Lead)", "Electrocardiogram for arrhythmia and ischemia detection", "Diagnostic", True, False, "₹350"),
                        ("Echocardiogram (2D Echo)", "High-resolution Doppler ultrasound for cardiac wall motion", "Diagnostic", False, True, "₹2,200"),
                        ("Cardiac evaluation & TMT", "Treadmill stress test with real-time hemodynamic monitoring", "Procedure", False, True, "₹1,800"),
                        ("Cardiology follow-up", "Periodic monitoring of blood pressure and stent status", "Consultation", False, True, "₹500"),
                    ]),
                    ("Dermatology", "Comprehensive medical dermatology, allergy patch testing, and laser therapy.", [
                        ("Skin consultation", "Evaluation of rashes, dermatitis, psoriasis, and lesions", "Consultation", False, True, "₹650"),
                        ("Skin allergy assessment", "Skin prick and patch test for environmental allergies", "Diagnostic", False, True, "₹1,500"),
                        ("Acne & scar treatment", "Therapeutic and clinical dermatological care", "Procedure", False, True, "₹1,200"),
                    ]),
                    ("Orthopedics", "Joint replacement center, complex trauma, and sports medicine.", [
                        ("Orthopedic consultation", "Evaluation of joint stiffness, arthritis, and spine conditions", "Consultation", False, True, "₹750"),
                        ("Digital X-Ray & Bone density", "Dual-energy X-ray absorptiometry for osteopenia", "Diagnostic", False, False, "₹900"),
                        ("Fracture stabilization", "Emergency reduction and casting for acute bone fractures", "Procedure", True, False, "₹3,500"),
                    ]),
                    ("Neurology", "Comprehensive stroke center with 24/7 mechanical thrombectomy.", [
                        ("Neurology consultation", "Clinical evaluation for migraines, neuropathy, and seizures", "Consultation", False, True, "₹900"),
                        ("EEG / Nerve conduction study", "Electrophysiological diagnostic recording", "Diagnostic", False, True, "₹2,400"),
                    ]),
                    ("General Medicine", "Primary healthcare, diabetes management, and infectious disease care.", [
                        ("General health consultation", "Comprehensive primary health check by General Physician", "Consultation", False, True, "₹500"),
                        ("Routine check-up & vitals", "Preventive vital metrics and basic blood chemistry review", "Diagnostic", False, False, "₹400"),
                    ]),
                    ("Emergency Medicine", "Level 1 trauma triage, rapid resuscitation, and ambulance dispatch.", [
                        ("Emergency trauma care", "Immediate critical intervention and stabilization", "Emergency", True, False, "₹2,000"),
                    ]),
                ]
            },
            {
                "code": "PSG-CBE-02",
                "name": "PSG Hospitals",
                "type": "Multispeciality Academic Medical Center",
                "desc": "A premier 1400-bed teaching hospital equipped with advanced diagnostic labs, comprehensive oncology, and multi-disciplinary specialty departments.",
                "address": "Avinashi Road, Peelamedu",
                "area": "Peelamedu",
                "city": "Coimbatore",
                "district": "Coimbatore",
                "state": "Tamil Nadu",
                "postal_code": "641004",
                "lat": 11.0268,
                "lng": 77.0028,
                "place_id": "ChIJb7c1OQ7PqDsRk3uJ7_yFw_k",
                "phone": "+91 422 2570170",
                "emergency_phone": "+91 422 2590100",
                "website": "https://www.psghospitals.com",
                "maps_url": "https://maps.google.com/?q=11.0268,77.0028",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 1400,
                "ext_rating": 4.5,
                "ext_count": 3940,
                "med_rating": 4.7,
                "med_count": 415,
                "image_url": "https://images.unsplash.com/photo-1519494026892-80bbd2d6fd0d?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1519494026892-80bbd2d6fd0d?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Main Hospital Block"),
                    ("https://images.unsplash.com/photo-1587351021759-3e566b6af7cc?auto=format&fit=crop&w=1200&q=80", ImageType.INTERIOR.value, "Outpatient Clinical Corridors"),
                    ("https://images.unsplash.com/photo-1516549655169-df83a0774514?auto=format&fit=crop&w=1200&q=80", ImageType.EMERGENCY.value, "Emergency Triage Wing"),
                ],
                "departments": [
                    ("Dermatology", "Medical, surgical, and pediatric dermatology clinic.", [
                        ("Skin consultation", "Skin examinations and biopsy evaluations", "Consultation", False, True, "₹600"),
                        ("Patch allergy test", "Comprehensive multi-allergen patch diagnostic", "Diagnostic", False, True, "₹1,400"),
                    ]),
                    ("Pediatrics", "Neonatal and pediatric care with specialized pediatric ICU.", [
                        ("Pediatric consultation", "Child wellness check and growth assessment", "Consultation", False, True, "₹600"),
                        ("Child immunization", "Standard WHO vaccination protocols", "Procedure", False, True, "₹450"),
                    ]),
                    ("Cardiology", "Clinical and preventive cardiology clinic.", [
                        ("Heart consultation", "Specialist cardiac consultation", "Consultation", False, True, "₹750"),
                        ("ECG", "Standard 12-lead diagnostic electrocardiogram", "Diagnostic", True, False, "₹300"),
                    ]),
                    ("General Medicine", "Inpatient and outpatient comprehensive clinical care.", [
                        ("General health consultation", "Health evaluation and prescription management", "Consultation", False, True, "₹450"),
                    ]),
                    ("Emergency Medicine", "Round-the-clock emergency medical response unit.", [
                        ("Emergency trauma care", "Immediate medical stabilization", "Emergency", True, False, "₹1,800"),
                    ]),
                ]
            },
            {
                "code": "GANGA-CBE-03",
                "name": "Ganga Medical Centre & Hospitals",
                "type": "Orthopedic & Trauma Super Specialty",
                "desc": "Internationally acclaimed center for orthopedics, trauma, spine surgery, and plastic microsurgery with zero-delay casualty services.",
                "address": "313, Mettupalayam Road, Saibaba Colony",
                "area": "Saibaba Colony",
                "city": "Coimbatore",
                "district": "Coimbatore",
                "state": "Tamil Nadu",
                "postal_code": "641043",
                "lat": 11.0232,
                "lng": 76.9535,
                "place_id": "ChIJc7s-5WzPqDsRO5zH7U1B8xA",
                "phone": "+91 422 2485000",
                "emergency_phone": "+91 422 2485100",
                "website": "https://www.gangahospital.com",
                "maps_url": "https://maps.google.com/?q=11.0232,76.9535",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 650,
                "ext_rating": 4.8,
                "ext_count": 6120,
                "med_rating": 4.9,
                "med_count": 780,
                "image_url": "https://images.unsplash.com/photo-1516549655169-df83a0774514?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1516549655169-df83a0774514?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Hospital Main Entrance"),
                    ("https://images.unsplash.com/photo-1579684385127-1ef15d508118?auto=format&fit=crop&w=1200&q=80", ImageType.FACILITY.value, "State-of-the-Art Robotic Surgical Suites"),
                ],
                "departments": [
                    ("Orthopedics", "Pioneering center for joint reconstruction, arthroscopy, and spine care.", [
                        ("Orthopedic consultation", "Spine, knee, and hip evaluation by senior surgeon", "Consultation", False, True, "₹800"),
                        ("Digital X-Ray & Bone scan", "High-definition bone morphology scan", "Diagnostic", False, False, "₹700"),
                        ("Fracture stabilization", "Emergency splinting, closed reduction, and surgical repair", "Procedure", True, False, "₹3,000"),
                    ]),
                    ("Emergency Medicine", "Dedicated 24/7 polytrauma response unit with rapid CT scanners.", [
                        ("Emergency trauma care", "Acute limb salvage and critical resuscitation", "Emergency", True, False, "₹2,500"),
                    ]),
                    ("General Medicine", "Pre-operative evaluation and medical stabilization.", [
                        ("General health consultation", "Medical evaluation for musculoskeletal patients", "Consultation", False, True, "₹500"),
                    ]),
                ]
            },
            {
                "code": "GKNM-CBE-04",
                "name": "G. Kuppuswamy Naidu Memorial Hospital (GKNM)",
                "type": "Multispeciality Cardiac & Oncology Center",
                "desc": "A legendary non-profit medical institution celebrated for exceptional cardiac sciences, oncology, obstetrics, and high-standard patient care.",
                "address": "P.N. Palayam, Pappanaickenpalayam",
                "area": "P.N. Palayam",
                "city": "Coimbatore",
                "district": "Coimbatore",
                "state": "Tamil Nadu",
                "postal_code": "641037",
                "lat": 11.0116,
                "lng": 76.9749,
                "place_id": "ChIJc5c-7WjPqDsRQ6zH8U2C8xA",
                "phone": "+91 422 4305300",
                "emergency_phone": "+91 422 4305301",
                "website": "https://www.gknmhospital.org",
                "maps_url": "https://maps.google.com/?q=11.0116,76.9749",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 600,
                "ext_rating": 4.6,
                "ext_count": 3150,
                "med_rating": 4.7,
                "med_count": 340,
                "image_url": "https://images.unsplash.com/photo-1586773860418-d37222d8fce3?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1586773860418-d37222d8fce3?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Main Hospital Complex"),
                    ("https://images.unsplash.com/photo-1519494026892-80bbd2d6fd0d?auto=format&fit=crop&w=1200&q=80", ImageType.RECEPTION.value, "Outpatient Registration & Lounge"),
                ],
                "departments": [
                    ("Cardiology", "Distinguished cardiology, heart failure clinic, and pediatric cardiac surgery.", [
                        ("Heart consultation", "Cardiac clinical check-up with senior cardiologist", "Consultation", False, True, "₹700"),
                        ("ECG (12-Lead)", "Instant digital ECG trace", "Diagnostic", True, False, "₹300"),
                        ("Echocardiogram", "2D Color Doppler echocardiography", "Diagnostic", False, True, "₹2,000"),
                    ]),
                    ("Obstetrics & Gynecology", "Maternity wing, high-risk obstetric monitoring, and fertility clinic.", [
                        ("Gynecological consultation", "Reproductive health and antenatal review", "Consultation", False, True, "₹650"),
                        ("Pelvic ultrasound", "High-frequency obstetrical and pelvic scan", "Diagnostic", False, True, "₹1,600"),
                    ]),
                    ("General Medicine", "Comprehensive chronic disease management.", [
                        ("General health consultation", "Preventive care and general health review", "Consultation", False, True, "₹450"),
                    ]),
                    ("Emergency Medicine", "24/7 cardiac ICU and acute casualty services.", [
                        ("Emergency trauma care", "Critical resuscitation and emergency stroke protocol", "Emergency", True, False, "₹2,000"),
                    ]),
                ]
            },
            {
                "code": "ROYAL-CBE-05",
                "name": "Royal Care Super Speciality Hospital",
                "type": "Super Specialty Tertiary Care",
                "desc": "Next-generation 500-bed tertiary facility known for state-of-the-art neurology, cardiology, critical care, and robotic surgery suites.",
                "address": "1/520, L&T Bypass Road, Neelambur",
                "area": "Neelambur",
                "city": "Coimbatore",
                "district": "Coimbatore",
                "state": "Tamil Nadu",
                "postal_code": "641062",
                "lat": 11.0665,
                "lng": 77.0850,
                "place_id": "ChIJc8u-8W3PqDsRP7zH9U3D9xB",
                "phone": "+91 422 2227000",
                "emergency_phone": "+91 422 2227100",
                "website": "https://www.royalcarehospital.in",
                "maps_url": "https://maps.google.com/?q=11.0665,77.0850",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 500,
                "ext_rating": 4.7,
                "ext_count": 2840,
                "med_rating": 4.8,
                "med_count": 310,
                "image_url": "https://images.unsplash.com/photo-1538108149393-fbbd81895907?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1538108149393-fbbd81895907?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Main Hospital Glass Facade"),
                    ("https://images.unsplash.com/photo-1579684385127-1ef15d508118?auto=format&fit=crop&w=1200&q=80", ImageType.ICU.value, "Advanced 50-bed Critical Care ICU"),
                ],
                "departments": [
                    ("Neurology", "Comprehensive neuro-intensive care, acute stroke management, and neuro-rehabilitation.", [
                        ("Neurology consultation", "Clinical assessment for stroke, seizure, and headache", "Consultation", False, True, "₹850"),
                        ("EEG / Nerve conduction study", "Diagnostic neurophysiology recording", "Diagnostic", False, True, "₹2,500"),
                    ]),
                    ("Cardiology", "Interventional catheterization and cardiac bypass care.", [
                        ("Heart consultation", "Cardiac diagnostics and risk stratification", "Consultation", False, True, "₹800"),
                        ("ECG", "12-lead digital electrocardiogram", "Diagnostic", True, False, "₹350"),
                    ]),
                    ("Emergency Medicine", "24/7 rapid casualty with dedicated cardiac catheterization lab.", [
                        ("Emergency trauma care", "Polytrauma and acute medical stabilization", "Emergency", True, False, "₹2,200"),
                    ]),
                ]
            },
            {
                "code": "SRK-CBE-06",
                "name": "Sri Ramakrishna Hospital",
                "type": "Multispeciality Hospital",
                "desc": "A 700-bed multi-specialty institution providing high-standard healthcare across oncology, cardiology, neurology, and pediatrics for over 45 years.",
                "address": "395, Sarojini Naidu Road, Siddhapudur",
                "area": "Siddhapudur",
                "city": "Coimbatore",
                "district": "Coimbatore",
                "state": "Tamil Nadu",
                "postal_code": "641044",
                "lat": 11.0185,
                "lng": 76.9792,
                "place_id": "ChIJc4u-6WjPqDsRQ5zH8U1C8xA",
                "phone": "+91 422 4500000",
                "emergency_phone": "+91 422 4500100",
                "website": "https://www.sriramakrishnahospital.com",
                "maps_url": "https://maps.google.com/?q=11.0185,76.9792",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 700,
                "ext_rating": 4.6,
                "ext_count": 3410,
                "med_rating": 4.7,
                "med_count": 390,
                "image_url": "https://images.unsplash.com/photo-1512678080530-7760d81faba6?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1512678080530-7760d81faba6?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Main Hospital Campus"),
                ],
                "departments": [
                    ("Pediatrics", "Pediatric intensive care, neonatology, and immunization clinic.", [
                        ("Pediatric consultation", "Comprehensive pediatric development and health check", "Consultation", False, True, "₹550"),
                        ("Child immunization", "Routine and optional pediatric vaccines", "Procedure", False, True, "₹400"),
                    ]),
                    ("Dermatology", "Medical skin conditions, eczema, and allergy treatments.", [
                        ("Skin consultation", "Dermatologic assessment and biopsy", "Consultation", False, True, "₹600"),
                    ]),
                    ("Emergency Medicine", "24/7 dedicated trauma resuscitation unit.", [
                        ("Emergency trauma care", "Immediate medical stabilization", "Emergency", True, False, "₹1,900"),
                    ]),
                ]
            },
            {
                "code": "APOLLO-CHE-07",
                "name": "Apollo Hospitals, Greams Road",
                "type": "Super Specialty Tertiary Care",
                "desc": "Flagship 600-bed hospital recognized globally for cardiac surgeries, organ transplants, robotics, and oncology.",
                "address": "21 Greams Lane, Off Greams Road, Thousand Lights",
                "area": "Thousand Lights",
                "city": "Chennai",
                "district": "Chennai",
                "state": "Tamil Nadu",
                "postal_code": "600006",
                "lat": 13.0604,
                "lng": 80.2505,
                "place_id": "ChIJc123_Apollo_Chennai",
                "phone": "+91 44 28290200",
                "emergency_phone": "+91 44 1066",
                "website": "https://www.apollohospitals.com",
                "maps_url": "https://maps.google.com/?q=13.0604,80.2505",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 600,
                "ext_rating": 4.6,
                "ext_count": 8900,
                "med_rating": 4.8,
                "med_count": 850,
                "image_url": "https://images.unsplash.com/photo-1587351021759-3e566b6af7cc?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1587351021759-3e566b6af7cc?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Main Apollo Flagship Tower"),
                ],
                "departments": [
                    ("Cardiology", "Comprehensive cardiology, TAVI, and heart transplant.", [
                        ("Heart consultation", "Senior interventional cardiology review", "Consultation", False, True, "₹1,200"),
                        ("ECG", "Digital 12-lead ECG", "Diagnostic", True, False, "₹450"),
                    ]),
                    ("Emergency Medicine", "24/7 Level 1 Trauma with Apollo 1066 air ambulance coordination.", [
                        ("Emergency trauma care", "Rapid resuscitation and surgical triage", "Emergency", True, False, "₹3,000"),
                    ]),
                ]
            },
            {
                "code": "MANIPAL-BLR-08",
                "name": "Manipal Hospital, Old Airport Road",
                "type": "Super Specialty Tertiary Care",
                "desc": "A 600-bed tertiary healthcare giant offering multi-specialty care, organ transplantation, cardiology, and oncology.",
                "address": "98, HAL Old Airport Rd, Kodihalli",
                "area": "HAL Old Airport Road",
                "city": "Bengaluru",
                "district": "Bengaluru Urban",
                "state": "Karnataka",
                "postal_code": "560017",
                "lat": 12.9587,
                "lng": 77.6534,
                "place_id": "ChIJc124_Manipal_BLR",
                "phone": "+91 80 25024444",
                "emergency_phone": "+91 80 25023333",
                "website": "https://www.manipalhospitals.com",
                "maps_url": "https://maps.google.com/?q=12.9587,77.6534",
                "working_hours": "Mon-Sun: 24 Hours Open",
                "is_24x7": True,
                "total_beds": 600,
                "ext_rating": 4.5,
                "ext_count": 7200,
                "med_rating": 4.7,
                "med_count": 640,
                "image_url": "https://images.unsplash.com/photo-1519494026892-80bbd2d6fd0d?auto=format&fit=crop&w=1200&q=80",
                "gallery": [
                    ("https://images.unsplash.com/photo-1519494026892-80bbd2d6fd0d?auto=format&fit=crop&w=1200&q=80", ImageType.EXTERIOR.value, "Main Manipal Campus"),
                ],
                "departments": [
                    ("Cardiology", "Advanced heart sciences, electrophysiology, and bypass surgeries.", [
                        ("Heart consultation", "Specialist cardiology review", "Consultation", False, True, "₹1,000"),
                    ]),
                    ("Orthopedics", "Joint replacements, robotic knee surgeries, and sports rehabilitation.", [
                        ("Orthopedic consultation", "Musculoskeletal surgical consultation", "Consultation", False, True, "₹950"),
                    ]),
                    ("Emergency Medicine", "24/7 dedicated acute emergency care.", [
                        ("Emergency trauma care", "Emergency stabilization", "Emergency", True, False, "₹2,500"),
                    ]),
                ]
            }
        ]

        created_hospitals = []
        for h_data in hospitals_seed:
            existing_h = db.query(Hospital).filter(Hospital.name == h_data["name"]).first()
            if existing_h:
                created_hospitals.append(existing_h)
                continue

            h = Hospital(
                hospital_code=h_data["code"],
                name=h_data["name"],
                hospital_type=h_data["type"],
                description=h_data["desc"],
                address=h_data["address"],
                area=h_data["area"],
                city=h_data["city"],
                district=h_data["district"],
                state=h_data["state"],
                postal_code=h_data["postal_code"],
                latitude=h_data["lat"],
                longitude=h_data["lng"],
                external_place_id=h_data["place_id"],
                phone=h_data["phone"],
                emergency_phone=h_data["emergency_phone"],
                website=h_data["website"],
                google_maps_url=h_data["maps_url"],
                working_hours=h_data["working_hours"],
                emergency_available=True,
                is_24x7=h_data["is_24x7"],
                pharmacy_available=True,
                laboratory_available=True,
                ambulance_available=True,
                icu_available=True,
                blood_bank_available=True,
                diagnostic_facilities=True,
                parking_available=True,
                accessibility_facilities=True,
                total_beds=h_data["total_beds"],
                external_rating=h_data["ext_rating"],
                external_rating_count=h_data["ext_count"],
                mednexora_rating=h_data["med_rating"],
                mednexora_rating_count=h_data["med_count"],
                rating=h_data["med_rating"],
                verified_by_mednexora=True,
                verification_status=VerificationStatus.VERIFIED.value,
                image_url=h_data["image_url"],
                verified_at=datetime.now(timezone.utc)
            )
            db.add(h)
            db.flush()
            created_hospitals.append(h)

            # Add Gallery Images
            order = 1
            for img_url, img_type, caption in h_data.get("gallery", []):
                db.add(HospitalImage(
                    hospital_id=h.id,
                    image_url=img_url,
                    image_type=img_type,
                    caption=caption,
                    display_order=order,
                    source="MedNexora Verified"
                ))
                order += 1

            # Add Facilities
            facilities_list = [
                "24/7 Emergency Trauma Bay",
                "Intensive Care Units (ICU / CCU)",
                "24-Hour In-House Pharmacy",
                "Advanced NABL Diagnostic Lab",
                "Advanced Blood Bank & Component Separation",
                "Fleet of GPS-Tracked ALS Ambulances",
                "Wheelchair & Stretcher Accessibility",
                "Multi-Level Covered Parking"
            ]
            for f_name in facilities_list:
                db.add(HospitalFacility(hospital_id=h.id, name=f_name))

            # Add Departments & Verified Treatments
            for dept_name, dept_desc, treatments_list in h_data.get("departments", []):
                dept = Department(
                    hospital_id=h.id,
                    name=dept_name,
                    description=dept_desc,
                    available=True,
                    emergency_available=(dept_name in ["Emergency Medicine", "Cardiology", "Neurology"])
                )
                db.add(dept)
                db.flush()

                for t_name, t_desc, t_cat, t_emerg, t_apt_req, t_cost in treatments_list:
                    db.add(Treatment(
                        department_id=dept.id,
                        hospital_id=h.id,
                        treatment_name=t_name,
                        description=t_desc,
                        treatment_category=t_cat,
                        emergency_supported=t_emerg,
                        appointment_required=t_apt_req,
                        available=True,
                        estimated_cost=t_cost
                    ))

        db.commit()

        # 3. Seed Registered Doctors with Diverse Schedules & Specialties
        doctors_info = [
            {
                "username": "dr.rajesh",
                "doctor_id": "DOC1001",
                "full_name": "Dr. Rajesh Sharma, MD, DM",
                "specialization": "Cardiology",
                "hospital_id": created_hospitals[0].id,  # KMCH
                "start_time": "16:00",
                "end_time": "20:00",
                "consult_mins": 20,
                "breaks": [("18:00", "18:15", "Evening Tea Break")]
            },
            {
                "username": "dr.anita",
                "doctor_id": "DOC1002",
                "full_name": "Dr. Anita Menon, MD (Derm)",
                "specialization": "Dermatology",
                "hospital_id": created_hospitals[1].id,  # PSG
                "start_time": "09:00",
                "end_time": "14:00",
                "consult_mins": 15,
                "breaks": [("11:30", "11:45", "Mid-Morning Break")]
            },
            {
                "username": "dr.kumar",
                "doctor_id": "DOC1003",
                "full_name": "Dr. Suresh Kumar, MS (Ortho)",
                "specialization": "Orthopedics",
                "hospital_id": created_hospitals[2].id,  # Ganga
                "start_time": "10:00",
                "end_time": "17:00",
                "consult_mins": 20,
                "breaks": [("13:00", "13:30", "Lunch Break")]
            },
            {
                "username": "dr.priya",
                "doctor_id": "DOC1004",
                "full_name": "Dr. Priya Sundaram, DM (Neuro)",
                "specialization": "Neurology",
                "hospital_id": created_hospitals[4].id,  # Royal Care
                "start_time": "14:00",
                "end_time": "19:00",
                "consult_mins": 25,
                "breaks": [("16:30", "16:45", "Clinical Rounds")]
            },
            {
                "username": "dr.siddharth",
                "doctor_id": "DOC1005",
                "full_name": "Dr. Siddharth Verma, MD",
                "specialization": "General Medicine",
                "hospital_id": created_hospitals[3].id,  # GKNM
                "start_time": "09:00",
                "end_time": "16:00",
                "consult_mins": 15,
                "breaks": [("12:30", "13:00", "Lunch")]
            },
            {
                "username": "dr.lakshmi",
                "doctor_id": "DOC1006",
                "full_name": "Dr. Lakshmi Narayanan, MD (Peds)",
                "specialization": "Pediatrics",
                "hospital_id": created_hospitals[5].id,  # Sri Ramakrishna
                "start_time": "10:00",
                "end_time": "15:00",
                "consult_mins": 15,
                "breaks": [("12:45", "13:00", "Break")]
            }
        ]

        created_doctors = []
        for d_info in doctors_info:
            existing_doc = db.query(User).filter(User.username == d_info["username"]).first()
            if existing_doc:
                doc_prof = db.query(Doctor).filter(Doctor.user_id == existing_doc.id).first()
                if doc_prof:
                    created_doctors.append(doc_prof)
                continue

            doc_user = User(
                username=d_info["username"],
                password_hash=hash_password("DoctorPassword123!"),
                role=UserRole.DOCTOR.value,
                mobile_number=f"980000{d_info['doctor_id'][-4:]}",
                is_active=True
            )
            db.add(doc_user)
            db.flush()

            doc_profile = Doctor(
                user_id=doc_user.id,
                doctor_id=d_info["doctor_id"],
                full_name=d_info["full_name"],
                specialization=d_info["specialization"],
                hospital_id=d_info["hospital_id"]
            )
            db.add(doc_profile)
            db.flush()
            created_doctors.append(doc_profile)

        # 4. Seed Test Patient
        existing_patient = db.query(User).filter(User.username == "patient_demo").first()
        patient_profile = None
        if not existing_patient:
            patient_user = User(
                username="patient_demo",
                password_hash=hash_password("PatientPassword123!"),
                role=UserRole.PATIENT.value,
                mobile_number="9876543210",
                is_active=True
            )
            db.add(patient_user)
            db.flush()

            patient_profile = Patient(
                user_id=patient_user.id,
                full_name="Rahul Verma",
                date_of_birth="1992-05-14",
                gender="Male",
                location="Peelamedu, Coimbatore",
                latitude=11.0280,
                longitude=77.0040
            )
            db.add(patient_profile)
            db.flush()
        else:
            patient_profile = db.query(Patient).filter(Patient.user_id == existing_patient.id).first()

        db.commit()

        # 5. Seed Initial Active Emergency Cases (for Doctor & Admin Portals)
        _ensure_slots_and_emergencies(db, patient_profile, created_hospitals, created_doctors)
        _ensure_receptionists(db)

        # 5b. Seed full 143-hospital starter directory across 7 cities & assign 433 clinical health issues
        seed_starter_hospital_directory(db)
        ClinicalIntelligenceEngine.initialize()
        assign_health_issues_to_all_hospitals(db)

        # 6. Seed 50 Coimbatore Doctors across all 6 hospitals (without predefined slots)
        try:
            from seed_50_coimbatore_doctors import seed_doctors
            seed_doctors()
        except Exception as seed_err:
            logger.warning(f"Notice: seed_50_coimbatore_doctors skipped: {seed_err}")

        # 6b. Ensure ALL 143 hospitals have clinicians with hospital-tier fee structure (500/300/200)
        try:
            from app.api.hospitals import ensure_hospital_has_doctors
            from app.services.payment_service import PaymentService

            all_hosps = db.query(Hospital).filter(Hospital.active.is_(True)).all()
            for h_row in all_hosps:
                ensure_hospital_has_doctors(db, h_row)
                tier_fee, _ = PaymentService.get_hospital_tier_fee(h_row)
                for doc_row in db.query(Doctor).filter(Doctor.hospital_id == h_row.id).all():
                    doc_row.consultation_fee = tier_fee
            db.commit()
        except Exception as tier_err:
            logger.warning(f"Notice: doctor tier fee sync skipped: {tier_err}")

        logger.info("MedNexora database initialization completed successfully.")

    except Exception as e:
        db.rollback()
        logger.error(f"Error initializing database: {e}", exc_info=True)
        raise e
    finally:
        if close_db:
            db.close()


def _apply_compatible_schema_updates() -> None:
    """Apply small additive upgrades for development databases without data loss.

    Production deployments should use a versioned migration tool, but this
    project historically initialises its SQLite development database from the
    model metadata.  These additions prevent older local databases from
    failing when the new listing and booking controls are introduced.
    """
    inspector = inspect(engine)
    additions = {
        "hospitals": {
            "approved_for_listing": "BOOLEAN NOT NULL DEFAULT 1",
            "active": "BOOLEAN NOT NULL DEFAULT 1",
            "ownership_category": "VARCHAR(100)",
            "specializations_text": "TEXT",
            "verification_note": "VARCHAR(255)",
        },
        "admins": {
            "access_level": "VARCHAR(50) NOT NULL DEFAULT 'SUPER_ADMIN'",
            "permissions": "TEXT",
            "allowed_cities": "TEXT",
        },
        "doctors": {
            "active": "BOOLEAN NOT NULL DEFAULT 1",
            "approved_for_booking": "BOOLEAN NOT NULL DEFAULT 1",
            "verification_status": "VARCHAR(30) DEFAULT 'VERIFIED'",
            "verification_note": "VARCHAR(255)",
            "qualification": "VARCHAR(200)",
            "experience_years": "INTEGER",
            "registration_number": "VARCHAR(100)",
            "department": "VARCHAR(150)",
            "consultation_fee": "FLOAT",
            "email": "VARCHAR(150)",
            "languages": "VARCHAR(255)",
            "bio": "TEXT",
            "photo_url": "TEXT",
            "available_hours_summary": "VARCHAR(200)",
            "max_patients_per_slot": "INTEGER DEFAULT 1",
            "two_factor_enabled": "BOOLEAN NOT NULL DEFAULT 0",
            "notification_prefs_json": "TEXT",
            "privacy_prefs_json": "TEXT",
            "display_prefs_json": "TEXT",
            "ai_prefs_json": "TEXT",
        },
        "departments": {
            "verified_by_admin": "BOOLEAN NOT NULL DEFAULT 1",
            "specialty_category": "VARCHAR(100)",
        },
        "admin_audit_logs": {
            "admin_username": "VARCHAR(100)",
            "module": "VARCHAR(60)",
            "action_status": "VARCHAR(30) DEFAULT 'SUCCESS'",
            "ip_address": "VARCHAR(60)",
        },
        "doctor_availability": {
            "consultation_durations_json": "TEXT",
            "daily_working_duration": "INTEGER",
            "max_workload": "INTEGER DEFAULT 25",
            "special_notes": "TEXT",
        },
        "patients": {
            "age": "INTEGER",
            "area": "VARCHAR(255)",
            "blood_group": "VARCHAR(10)",
            "emergency_contact_name": "VARCHAR(150)",
            "emergency_contact_phone": "VARCHAR(30)",
            "photo_url": "TEXT",
            "preferred_language": "VARCHAR(20) DEFAULT 'en'",
            "allergies": "TEXT",
            "chronic_conditions": "TEXT",
            "past_surgeries": "TEXT",
            "notification_prefs_json": "TEXT",
            "privacy_prefs_json": "TEXT",
            "consent_ai_history": "BOOLEAN NOT NULL DEFAULT 0",
            "consent_share_reports": "BOOLEAN NOT NULL DEFAULT 1",
        },
        "appointment_queue": {
            "patient_checked_in_online": "BOOLEAN NOT NULL DEFAULT 0",
            "patient_checked_in_at": "DATETIME",
            "physical_arrival_verified": "BOOLEAN NOT NULL DEFAULT 0",
            "physical_verified_by_user_id": "INTEGER",
            "physical_verified_at": "DATETIME",
        },
        "appointments": {
            "actual_arrival_time": "DATETIME",
            "actual_consultation_start": "DATETIME",
            "actual_consultation_end": "DATETIME",
            "actual_wait_minutes": "FLOAT",
            "actual_duration_minutes": "FLOAT",
            "is_emergency": "BOOLEAN NOT NULL DEFAULT 0",
            "emergency_severity": "VARCHAR(30)",
            "prescription": "TEXT",
            "diagnosis": "VARCHAR(255)",
            "priority_level": "VARCHAR(30) DEFAULT 'NORMAL'",
            "consultation_instructions": "TEXT",
            "follow_up_date": "VARCHAR(40)",
            "booking_source": "VARCHAR(30) DEFAULT 'ONLINE'",
            "created_by_user_id": "INTEGER",
            "created_by_role": "VARCHAR(30) DEFAULT 'patient'",
            "urgent_reason": "TEXT",
            "urgent_approval_status": "VARCHAR(30)",
            "urgent_approved_by_doctor_id": "INTEGER",
            "checked_in_by_user_id": "INTEGER",
            "rejection_reason": "TEXT",
            "cancellation_reason": "TEXT",
            "payment_mode": "VARCHAR(30) DEFAULT 'PAY_AT_HOSPITAL'",
            "payment_status": "VARCHAR(30) DEFAULT 'PENDING'",
        },
        "emergency_cases": {
            "vital_signs_json": "TEXT",
            "medical_history": "TEXT",
            "allergies": "TEXT",
            "triage_assessment": "TEXT",
            "specialist_coordination": "TEXT",
            "updated_at": "DATETIME",
            "emergency_category": "VARCHAR(100)",
            "relevant_departments_json": "TEXT",
            "uploaded_documents_json": "TEXT",
            "decline_reason": "TEXT",
            "transfer_notes": "TEXT",
            "reception_notes": "TEXT",
            "escalation_level": "INTEGER DEFAULT 0",
            "last_notified_at": "DATETIME",
        },
        "notifications": {
            "priority": "VARCHAR(20) DEFAULT 'NORMAL'",
            "related_entity_type": "VARCHAR(50)",
            "related_entity_id": "INTEGER",
        },
        "appointment_history": {
            "prescription": "TEXT",
            "diagnosis": "VARCHAR(255)",
            "priority_level": "VARCHAR(30) DEFAULT 'NORMAL'",
            "consultation_instructions": "TEXT",
            "follow_up_date": "VARCHAR(40)",
            "changed_by_user_id": "INTEGER",
            "changed_by_role": "VARCHAR(30)",
        },
    }
    with engine.begin() as connection:
        for table, columns in additions.items():
            if table not in inspector.get_table_names():
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for column, declaration in columns.items():
                if column not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}"))


def _ensure_slots_and_emergencies(db: Session, patient=None, hospitals=None, doctors=None):
    """
    Ensures active emergency cases and help requests exist for demo and evaluation.
    """
    # Check Emergency cases
    emg_count = db.query(EmergencyCase).count()
    if emg_count == 0:
        h1 = db.query(Hospital).first()
        doc1 = db.query(Doctor).first()
        pat = patient or db.query(Patient).first()

        case1 = EmergencyCase(
            case_id=f"EMG-{datetime.now(timezone.utc).strftime('%Y%m%d')}-0042",
            patient_id=pat.id if pat else None,
            hospital_id=h1.id if h1 else 1,
            patient_name=pat.full_name if pat else "Ramesh K.",
            patient_phone="9876543210",
            patient_symptoms="Severe acute retrosternal chest pain radiating to left shoulder, diaphoresis.",
            latitude=11.0350,
            longitude=77.0200,
            location_address="Avinashi Road near CIT, Coimbatore",
            arrival_status=EmergencyArrivalStatus.INCOMING.value,
            priority=EmergencyPriority.CRITICAL.value,
            assigned_doctor_id=doc1.id if doc1 else None,
            created_at=datetime.now(timezone.utc)
        )
        db.add(case1)

        case2 = EmergencyCase(
            case_id=f"EMG-{datetime.now(timezone.utc).strftime('%Y%m%d')}-0045",
            patient_id=None,
            hospital_id=h1.id if h1 else 1,
            patient_name="Praveen Kumar (Walk-in / 108 Dispatch)",
            patient_phone="9443210987",
            patient_symptoms="High speed two-wheeler collision; compound fracture of right tibia and contusion.",
            latitude=11.0250,
            longitude=77.0100,
            location_address="Peelamedu Junction",
            arrival_status=EmergencyArrivalStatus.ARRIVED.value,
            priority=EmergencyPriority.EMERGENCY.value,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=15),
            acknowledged_at=datetime.now(timezone.utc) - timedelta(minutes=10)
        )
        db.add(case2)

    # Check Help Requests (Human Handoff)
    hr_count = db.query(HelpRequest).count()
    if hr_count == 0:
        pat = patient or db.query(Patient).first()
        req1 = HelpRequest(
            patient_id=pat.id if pat else None,
            category="APPOINTMENT",
            topic="Cannot find my booked cardiology token",
            message="I booked a slot with Dr. Rajesh Sharma for 5:20 PM but cannot locate the digital QR pass.",
            priority="HIGH",
            status="OPEN",
            ai_summary="Patient booked Cardiology consultation (Dr. Rajesh Sharma, today 5:20 PM) and needs digital token reprint / verification.",
            created_at=datetime.now(timezone.utc) - timedelta(minutes=25)
        )
        db.add(req1)

    # Check and Seed Realistic Demo Appointments & Queues
    apt_count = db.query(Appointment).count()
    if apt_count == 0:
        pat = patient or db.query(Patient).first()
        doc_rajesh = db.query(Doctor).filter(Doctor.doctor_id == "DOC1001").first()
        doc_anita = db.query(Doctor).filter(Doctor.doctor_id == "DOC1002").first()
        doc_kumar = db.query(Doctor).filter(Doctor.doctor_id == "DOC1003").first()

        now = datetime.now(timezone.utc)
        today = now.date()

        # Seed additional test patients if needed
        p2_user = db.query(User).filter(User.username == "priya_raman").first()
        if not p2_user:
            p2_user = User(username="priya_raman", password_hash=hash_password("PatientPassword123!"), role=UserRole.PATIENT.value, mobile_number="9876543211", is_active=True)
            db.add(p2_user)
            db.flush()
            p2_profile = Patient(user_id=p2_user.id, full_name="Priya Raman", date_of_birth="1988-11-20", gender="Female", location="RS Puram, Coimbatore", latitude=11.0080, longitude=76.9500)
            db.add(p2_profile)
            db.flush()
        else:
            p2_profile = db.query(Patient).filter(Patient.user_id == p2_user.id).first()

        p3_user = db.query(User).filter(User.username == "anand_kumar").first()
        if not p3_user:
            p3_user = User(username="anand_kumar", password_hash=hash_password("PatientPassword123!"), role=UserRole.PATIENT.value, mobile_number="9876543212", is_active=True)
            db.add(p3_user)
            db.flush()
            p3_profile = Patient(user_id=p3_user.id, full_name="Anand Kumar", date_of_birth="1975-03-12", gender="Male", location="Gandhipuram, Coimbatore", latitude=11.0180, longitude=76.9650)
            db.add(p3_profile)
            db.flush()
        else:
            p3_profile = db.query(Patient).filter(Patient.user_id == p3_user.id).first()

        # Seed sample appointments for Dr. Rajesh (Cardiology)
        if doc_rajesh and pat:
            apt1 = Appointment(
                appointment_code="MED-CARD-20261007-001",
                patient_id=pat.id,
                hospital_id=doc_rajesh.hospital_id,
                doctor_id=doc_rajesh.id,
                department="Cardiology",
                appointment_type="Consultation",
                requirement="Chest tightness upon exertion, occasional shortness of breath",
                symptoms="Chest tightness and dyspnea on exertion",
                status=AppointmentStatus.WAITING.value,
                scheduled_at=datetime.combine(today, time(16, 30)),
            )
            db.add(apt1)
            db.flush()
            db.add(AppointmentQueue(
                appointment_id=apt1.id,
                token="T-101",
                queue_position=1,
                estimated_wait_minutes=15,
                queue_status="WAITING",
                checked_in_at=now - timedelta(minutes=20)
            ))

        if doc_rajesh and p2_profile:
            apt2 = Appointment(
                appointment_code="MED-CARD-20261007-002",
                patient_id=p2_profile.id,
                hospital_id=doc_rajesh.hospital_id,
                doctor_id=doc_rajesh.id,
                department="Cardiology",
                appointment_type="Follow-up",
                requirement="Post-stent routine follow up and ECG review",
                symptoms="Routine cardiac stent follow-up",
                status=AppointmentStatus.WAITING.value,
                scheduled_at=datetime.combine(today, time(17, 0)),
            )
            db.add(apt2)
            db.flush()
            db.add(AppointmentQueue(
                appointment_id=apt2.id,
                token="T-102",
                queue_position=2,
                estimated_wait_minutes=35,
                queue_status="WAITING",
                checked_in_at=now - timedelta(minutes=10)
            ))

        if doc_rajesh and p3_profile:
            apt3 = Appointment(
                appointment_code="MED-CARD-20261007-003",
                patient_id=p3_profile.id,
                hospital_id=doc_rajesh.hospital_id,
                doctor_id=doc_rajesh.id,
                department="Cardiology",
                appointment_type="Specialist Consultation",
                requirement="Palpitations and dizziness during physical workouts",
                symptoms="Arrhythmia evaluation and Holter report review",
                status=AppointmentStatus.CONFIRMED.value,
                scheduled_at=datetime.combine(today, time(17, 30)),
            )
            db.add(apt3)
            db.flush()
            db.add(AppointmentQueue(
                appointment_id=apt3.id,
                token="T-103",
                queue_position=3,
                estimated_wait_minutes=55,
                queue_status="CONFIRMED",
                checked_in_at=now - timedelta(minutes=5)
            ))

        # Seed Dermatology appointment for Dr. Anita
        if doc_anita and pat:
            apt4 = Appointment(
                appointment_code="MED-DERM-20261007-004",
                patient_id=pat.id,
                hospital_id=doc_anita.hospital_id,
                doctor_id=doc_anita.id,
                department="Dermatology",
                appointment_type="Consultation",
                requirement="Severe itching rash on forearm",
                symptoms="Allergic contact dermatitis",
                status=AppointmentStatus.WAITING.value,
                scheduled_at=datetime.combine(today, time(10, 30)),
            )
            db.add(apt4)
            db.flush()
            db.add(AppointmentQueue(
                appointment_id=apt4.id,
                token="T-201",
                queue_position=1,
                estimated_wait_minutes=15,
                queue_status="WAITING",
                checked_in_at=now - timedelta(minutes=15)
            ))

        # Seed Orthopedics appointment for Dr. Kumar
        if doc_kumar and p3_profile:
            apt5 = Appointment(
                appointment_code="MED-ORTH-20261007-005",
                patient_id=p3_profile.id,
                hospital_id=doc_kumar.hospital_id,
                doctor_id=doc_kumar.id,
                department="Orthopedics",
                appointment_type="Consultation",
                requirement="Right knee effusion and difficulty climbing stairs",
                symptoms="Osteoarthritis knee",
                status=AppointmentStatus.WAITING.value,
                scheduled_at=datetime.combine(today, time(11, 0)),
            )
            db.add(apt5)
            db.flush()
            db.add(AppointmentQueue(
                appointment_id=apt5.id,
                token="T-301",
                queue_position=1,
                estimated_wait_minutes=20,
                queue_status="WAITING",
                checked_in_at=now - timedelta(minutes=25)
            ))

    db.commit()


def _ensure_receptionists(db: Session) -> None:
    """Seed verified front-desk receptionist accounts across partner hospitals (idempotent)."""
    hospitals = db.query(Hospital).order_by(Hospital.id.asc()).all()
    if not hospitals:
        return

    kmch = next((h for h in hospitals if "KMCH" in (h.hospital_code or "") or "Kovai" in h.name), hospitals[0])
    psg = next((h for h in hospitals if "PSG" in (h.hospital_code or "") or "PSG" in h.name), hospitals[min(1, len(hospitals) - 1)])
    gknm = next((h for h in hospitals if "GKNM" in (h.hospital_code or "") or "Kuppuswamy" in h.name), hospitals[min(2, len(hospitals) - 1)])

    seed_recs = [
        {
            "username": "rec_kmch_1",
            "receptionist_id": "REC1001",
            "full_name": "Divya Nair (Front Desk Lead)",
            "hospital_id": kmch.id,
            "department": "Central Registration & OPD",
            "shift": "Morning Shift (08:00 - 16:00)",
            "counter_number": "Counter A1",
            "mobile": "9700001001",
            "email": "desk.a1@kmch.mednexora.in",
        },
        {
            "username": "rec_kmch_2",
            "receptionist_id": "REC1002",
            "full_name": "Karthik Subramanian (Walk-In Desk)",
            "hospital_id": kmch.id,
            "department": "Cardiology & Emergency Desk",
            "shift": "Evening Shift (14:00 - 22:00)",
            "counter_number": "Counter A2",
            "mobile": "9700001002",
            "email": "desk.a2@kmch.mednexora.in",
        },
        {
            "username": "rec_psg_1",
            "receptionist_id": "REC1003",
            "full_name": "Meenakshi Sundaram",
            "hospital_id": psg.id,
            "department": "Outpatient Front Desk",
            "shift": "Day Shift (08:30 - 16:30)",
            "counter_number": "Counter B1",
            "mobile": "9700001003",
            "email": "desk.b1@psg.mednexora.in",
        },
        {
            "username": "rec_gknm_1",
            "receptionist_id": "REC1004",
            "full_name": "Suresh Babu",
            "hospital_id": gknm.id,
            "department": "Admissions & OPD",
            "shift": "Day Shift (09:00 - 17:00)",
            "counter_number": "Counter C1",
            "mobile": "9700001004",
            "email": "desk.c1@gknm.mednexora.in",
        },
    ]

    default_perms = json.dumps([
        "manage_online_appointments",
        "book_offline_appointments",
        "book_walkin_appointments",
        "request_urgent_appointments",
        "manage_patient_queue",
        "register_patients",
        "coordinate_emergencies",
        "view_reports",
    ])

    for item in seed_recs:
        existing_rec = db.query(Receptionist).filter(Receptionist.receptionist_id == item["receptionist_id"]).first()
        if existing_rec:
            continue
        user = db.query(User).filter(User.username == item["username"]).first()
        if not user:
            user = User(
                username=item["username"],
                password_hash=hash_password("ReceptionPassword123!"),
                role=UserRole.RECEPTIONIST.value,
                mobile_number=item["mobile"],
                is_active=True,
            )
            db.add(user)
            db.flush()
        rec = Receptionist(
            user_id=user.id,
            receptionist_id=item["receptionist_id"],
            full_name=item["full_name"],
            hospital_id=item["hospital_id"],
            department=item["department"],
            shift=item["shift"],
            counter_number=item["counter_number"],
            permissions=default_perms,
            active=True,
            email=item["email"],
        )
        db.add(rec)
    db.commit()


if __name__ == "__main__":
    init_db()
