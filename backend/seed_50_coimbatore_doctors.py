"""
Seed 50 Doctors to Coimbatore Hospitals with Accounts, Availability and Slots.
"""
import sys
import os
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(__file__))

from app.database.session import SessionLocal
from app.models.user import User, Doctor, UserRole
from app.models.hospital import Hospital, Department, Treatment
from app.models.appointment import DoctorAvailability, DoctorBreak, DoctorStatus
from app.core.security import hash_password
from app.ai.appointment_engine.slot_optimizer import SlotOptimizer

RAW_DOCTORS = [
    (1, "Dr. Aarav Sharma", "Cardiology", "MBBS, MD, DM Cardiology", 12, "09:00-13:00", 1),
    (2, "Dr. Ananya Reddy", "Gynecology & Obstetrics", "MBBS, MS Obstetrics & Gynecology", 9, "10:00-14:00", 4),
    (3, "Dr. Vikram Iyer", "General Medicine", "MBBS, MD General Medicine", 15, "09:00-12:00", 2),
    (4, "Dr. Meera Nair", "Pediatrics", "MBBS, MD Pediatrics", 8, "14:00-18:00", 2),
    (5, "Dr. Arjun Patel", "Orthopedics", "MBBS, MS Orthopedics", 11, "09:00-13:00", 3),
    (6, "Dr. Kavya Rao", "Dermatology", "MBBS, MD Dermatology", 7, "10:00-13:00", 2),
    (7, "Dr. Rahul Verma", "Neurology", "MBBS, MD, DM Neurology", 14, "11:00-15:00", 5),
    (8, "Dr. Priya Menon", "Ophthalmology", "MBBS, MS Ophthalmology", 10, "09:00-12:00", 6),
    (9, "Dr. Karthik Kumar", "ENT (Otolaryngology)", "MBBS, MS ENT", 8, "15:00-18:00", 6),
    (10, "Dr. Saanvi Gupta", "Psychiatry", "MBBS, MD Psychiatry", 6, "10:00-14:00", 6),
    (11, "Dr. Aditya Joshi", "Gastroenterology", "MBBS, MD, DM Gastroenterology", 13, "09:00-12:00", 1),
    (12, "Dr. Ishita Das", "Pulmonology", "MBBS, MD Pulmonary Medicine", 9, "14:00-17:00", 5),
    (13, "Dr. Naveen Rao", "Nephrology", "MBBS, MD, DM Nephrology", 12, "09:00-13:00", 5),
    (14, "Dr. Pooja Kulkarni", "Urology", "MBBS, MS, MCh Urology", 10, "13:00-16:00", 1),
    (15, "Dr. Rohan Singh", "Oncology", "MBBS, MD Medical Oncology", 16, "10:00-14:00", 4),
    (16, "Dr. Diya Krishnan", "Endocrinology", "MBBS, MD, DM Endocrinology", 8, "09:00-12:00", 5),
    (17, "Dr. Sanjay Bhat", "Rheumatology", "MBBS, MD Internal Medicine, DM Rheumatology", 11, "14:00-17:00", 5),
    (18, "Dr. Nisha Thomas", "Hematology", "MBBS, MD, DM Hematology", 7, "10:00-13:00", 5),
    (19, "Dr. Harish Reddy", "Anesthesiology", "MBBS, MD Anesthesiology", 14, "08:00-12:00", 1),
    (20, "Dr. Sneha Pillai", "Radiology", "MBBS, MD Radiodiagnosis", 9, "09:00-13:00", 6),
    (21, "Dr. Varun Malhotra", "Emergency Medicine", "MBBS, MD Emergency Medicine", 10, "12:00-16:00", 3),
    (22, "Dr. Aditi Shah", "Family Medicine", "MBBS, MD Family Medicine", 6, "09:00-13:00", 2),
    (23, "Dr. Pranav Shetty", "General Surgery", "MBBS, MS General Surgery", 13, "10:00-14:00", 1),
    (24, "Dr. Lakshmi Devi", "Neurosurgery", "MBBS, MS, MCh Neurosurgery", 17, "09:00-12:00", 5),
    (25, "Dr. Manish Chawla", "Cardiothoracic Surgery", "MBBS, MS, MCh Cardiothoracic Surgery", 15, "13:00-16:00", 1),
    (26, "Dr. Tara Srinivasan", "Plastic Surgery", "MBBS, MS, MCh Plastic Surgery", 9, "14:00-17:00", 3),
    (27, "Dr. Deepak Yadav", "Vascular Surgery", "MBBS, MS Vascular Surgery", 12, "09:00-12:00", 1),
    (28, "Dr. Ritu Kapoor", "Dental Surgery", "BDS, MDS", 8, "10:00-14:00", 4),
    (29, "Dr. Akash Jain", "Oral & Maxillofacial Surgery", "BDS, MDS Oral Surgery", 7, "14:00-17:00", 4),
    (30, "Dr. Neha Bose", "Physiotherapy", "BPT, MPT", 6, "09:00-13:00", 3),
    (31, "Dr. Suresh Naidu", "Diagnostic Medicine", "MBBS, MD Pathology", 16, "08:00-12:00", 6),
    (32, "Dr. Farah Khan", "Clinical Pathology", "MBBS, MD Pathology", 10, "09:00-13:00", 6),
    (33, "Dr. Mohan Lal", "Microbiology", "MBBS, MD Microbiology", 11, "10:00-14:00", 6),
    (34, "Dr. Esther Paul", "Nuclear Medicine", "MBBS, MD Nuclear Medicine", 8, "11:00-15:00", 1),
    (35, "Dr. Gautham Bose", "Infectious Diseases", "MBBS, MD Internal Medicine, DM Infectious Diseases", 9, "13:00-16:00", 2),
    (36, "Dr. Shreya Mukherjee", "Geriatrics", "MBBS, MD Geriatric Medicine", 7, "09:00-12:00", 4),
    (37, "Dr. Nitin Agarwal", "Sports Medicine", "MBBS, MD Sports Medicine", 8, "15:00-18:00", 3),
    (38, "Dr. Bhavana Ramesh", "Reproductive Medicine", "MBBS, MS, Fellowship in Reproductive Medicine", 10, "10:00-13:00", 4),
    (39, "Dr. Imran Ali", "Andrology", "MBBS, MS Urology, Fellowship in Andrology", 9, "14:00-17:00", 3),
    (40, "Dr. Swathi Prasad", "Maternal-Fetal Medicine", "MBBS, MS Obstetrics & Gynecology, Fellowship", 8, "09:00-12:00", 4),
    (41, "Dr. Yash Mehta", "Allergy & Immunology", "MBBS, MD Internal Medicine, Fellowship", 6, "11:00-14:00", 6),
    (42, "Dr. Monica Fernandes", "Clinical Genetics", "MBBS, MD, Fellowship in Clinical Genetics", 7, "10:00-13:00", 6),
    (43, "Dr. Abhishek Roy", "Pain Medicine", "MBBS, MD Anesthesiology, Fellowship in Pain Medicine", 12, "13:00-16:00", 1),
    (44, "Dr. Pavan Kumar", "Critical Care Medicine", "MBBS, MD, Fellowship in Critical Care", 11, "08:00-12:00", 5),
    (45, "Dr. Radhika Sethi", "Nutrition & Dietetics", "MBBS, MD Clinical Nutrition", 5, "10:00-14:00", 2),
    (46, "Dr. Joseph Mathew", "Sleep Medicine", "MBBS, MD Pulmonary Medicine, Fellowship", 8, "14:00-17:00", 5),
    (47, "Dr. Keerthi Varma", "Physical Medicine & Rehabilitation", "MBBS, MD PM&R", 9, "09:00-12:00", 3),
    (48, "Dr. Siddharth Sen", "Medical Genetics", "MBBS, MD Medical Genetics", 6, "12:00-15:00", 6),
    (49, "Dr. Amrita Choudhary", "Palliative Medicine", "MBBS, MD Palliative Medicine", 10, "15:00-18:00", 4),
    (50, "Dr. Tejaswini Rao", "Clinical Pharmacology", "MBBS, MD Pharmacology", 7, "10:00-13:00", 2),
]


def seed_doctors():
    db = SessionLocal()
    try:
        # Check Coimbatore hospitals
        cbe_hospitals = {
            h.id: h for h in db.query(Hospital).filter(Hospital.city.ilike("%Coimbatore%")).all()
        }
        print(f"Found {len(cbe_hospitals)} Coimbatore hospitals: {[h.name for h in cbe_hospitals.values()]}")

        seeded_count = 0
        for doc_id, doc_name, spec, qual, exp, timings, hosp_id in RAW_DOCTORS:
            if hosp_id not in cbe_hospitals:
                # Fallback to hospital 1
                target_hosp = list(cbe_hospitals.values())[doc_id % len(cbe_hospitals)]
                hosp_id = target_hosp.id

            clean_username = (
                doc_name.lower()
                .replace("dr.", "")
                .strip()
                .replace(" ", ".")
                .replace("&", "")
                .replace("-", "")
            )
            # Create or update user
            user = db.query(User).filter(User.username == clean_username).first()
            if not user:
                user = User(
                    username=clean_username,
                    password_hash=hash_password("DoctorPassword123!"),
                    role=UserRole.DOCTOR.value,
                    mobile_number=f"98765{doc_id:05d}",
                    is_active=True,
                )
                db.add(user)
                db.flush()

            # Ensure hospital has this department
            dept = db.query(Department).filter(
                Department.hospital_id == hosp_id,
                Department.name.ilike(f"%{spec}%")
            ).first()
            if not dept:
                dept = Department(
                    hospital_id=hosp_id,
                    name=spec,
                    description=f"{spec} Clinical Department offering specialized consultations and diagnostics.",
                    available=True,
                    emergency_available=spec in ["Cardiology", "Neurology", "Emergency Medicine", "Trauma"]
                )
                db.add(dept)
                db.flush()

            # Create or update doctor profile
            doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
            if not doctor:
                doctor = Doctor(
                    user_id=user.id,
                    doctor_id=f"DOC{doc_id:04d}",
                    full_name=doc_name,
                    specialization=spec,
                    hospital_id=hosp_id,
                    active=True,
                    approved_for_booking=True,
                )
                db.add(doctor)
                db.flush()
            else:
                doctor.full_name = doc_name
                doctor.specialization = spec
                doctor.hospital_id = hosp_id
                doctor.active = True
                doctor.approved_for_booking = True
                db.flush()

            # Parse timings
            parts = timings.split("-")
            start_t = parts[0].strip() if len(parts) > 0 else "09:00"
            end_t = parts[1].strip() if len(parts) > 1 else "14:00"

            # Create 14 days of availability and slots
            today = date.today()
            for offset in range(0, 14):
                slot_d = today + timedelta(days=offset)
                if slot_d.strftime("%A") == "Sunday":
                    continue

                avail = db.query(DoctorAvailability).filter(
                    DoctorAvailability.doctor_id == doctor.id,
                    DoctorAvailability.available_date == slot_d
                ).first()

                if not avail:
                    avail = DoctorAvailability(
                        doctor_id=doctor.id,
                        available_date=slot_d,
                        day_of_week=slot_d.strftime("%A"),
                        start_time=start_t,
                        end_time=end_t,
                        status=DoctorStatus.AVAILABLE.value,
                        consultation_minutes=20,
                        max_workload=25,
                        is_available=True,
                        special_notes=f"{qual} ({exp} yrs exp)",
                    )
                    db.add(avail)
                    db.flush()

                # Generate slots for this doctor day
                SlotOptimizer.generate_slots_for_doctor_day(db, doctor.id, hosp_id, slot_d)

            seeded_count += 1
            print(f"[{seeded_count}/50] Seeded: {doc_name} -> {cbe_hospitals[hosp_id].name} ({spec})")

        db.commit()
        print(f"\nSUCCESS: Successfully configured all {seeded_count} doctors across Coimbatore hospitals!")
    except Exception as e:
        db.rollback()
        print(f"ERROR: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_doctors()
