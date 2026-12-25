import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(EVAL_DIR, "..", "backend"))
os.chdir(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.core.config import settings
from app.database.session import Base
# Import all models so Base.metadata knows every table
import app.models  # noqa: F401
from app.models.user import User, Patient, Doctor, UserRole
from app.models.hospital import Hospital, VerificationStatus
from app.models.appointment import (
    DoctorAvailability, DoctorStatus, AppointmentSlot, SlotStatus, Appointment, AppointmentType
)
from app.services.unified_appointment_engine import UnifiedAppointmentEngine
from app.ai.appointment_engine.scheduler import AppointmentScheduler


def run_concurrency_stress():
    print("=" * 80)
    print("ITEM 4: 20-THREAD SIMULTANEOUS SINGLE-SLOT DOUBLE-BOOKING STRESS TEST")
    print("=" * 80)
    print(f"Configured active settings.DATABASE_URL: {settings.DATABASE_URL}")
    print(f"Configured settings.ALLOW_SQLITE_FALLBACK: {settings.ALLOW_SQLITE_FALLBACK}")
    print("NOTE: PostgreSQL connection test is executed separately; below runs identical ORM")
    print("code paths against an isolated SQLite DB clone because PostgreSQL is unavailable locally.\n")

    test_db_path = os.path.join(EVAL_DIR, "concurrency_test.db")
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    test_engine = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    # Seed 1 Hospital, 1 Doctor, 2 single-capacity slots (slot 1 for UnifiedEngine, slot 2 for Scheduler), 20 Patients
    db = TestSession()
    try:
        doc_user = User(
            username="doc_conc_test",
            password_hash="x",
            role=UserRole.DOCTOR.value,
            mobile_number="+919000000001",
            is_active=True,
        )
        db.add(doc_user)
        db.flush()

        hosp = Hospital(
            hospital_code="CONC-H1",
            name="Concurrency Test Hospital",
            address="Test Address",
            city="Coimbatore",
            state="Tamil Nadu",
            latitude=11.0168,
            longitude=76.9558,
            phone="0422-123456",
            verified_by_mednexora=True,
            verification_status=VerificationStatus.VERIFIED.value,
            approved_for_listing=True,
            active=True,
        )
        db.add(hosp)
        db.flush()

        doc = Doctor(
            user_id=doc_user.id,
            doctor_id="DOC-CONC-1",
            full_name="Dr. Concurrency Test",
            specialization="Cardiology",
            hospital_id=hosp.id,
            active=True,
            approved_for_booking=True,
        )
        db.add(doc)
        db.flush()

        target_day = date.today() + timedelta(days=2)
        avail = DoctorAvailability(
            doctor_id=doc.id,
            available_date=target_day,
            day_of_week=target_day.strftime("%A"),
            start_time="09:00",
            end_time="17:00",
            status=DoctorStatus.AVAILABLE.value,
            consultation_minutes=20,
            max_patients=25,
            is_available=True,
        )
        db.add(avail)
        db.flush()

        starts_at_1 = datetime.combine(target_day, datetime.min.time()).replace(hour=10, minute=0)
        slot_1 = AppointmentSlot(
            doctor_id=doc.id,
            hospital_id=hosp.id,
            availability_id=avail.id,
            slot_date=target_day,
            start_time="10:00",
            end_time="10:20",
            duration_minutes=20,
            starts_at=starts_at_1,
            capacity=1,
            booked_count=0,
            status=SlotStatus.AVAILABLE.value,
        )
        starts_at_2 = datetime.combine(target_day, datetime.min.time()).replace(hour=11, minute=0)
        slot_2 = AppointmentSlot(
            doctor_id=doc.id,
            hospital_id=hosp.id,
            availability_id=avail.id,
            slot_date=target_day,
            start_time="11:00",
            end_time="11:20",
            duration_minutes=20,
            starts_at=starts_at_2,
            capacity=1,
            booked_count=0,
            status=SlotStatus.AVAILABLE.value,
        )
        db.add_all([slot_1, slot_2])
        db.flush()

        patient_ids = []
        for i in range(20):
            pu = User(
                username=f"pat_conc_{i}",
                password_hash="x",
                role=UserRole.PATIENT.value,
                mobile_number=f"+91910000{i:04d}",
                is_active=True,
            )
            db.add(pu)
            db.flush()
            p = Patient(user_id=pu.id, full_name=f"Patient {i}", age=30 + i)
            db.add(p)
            db.flush()
            patient_ids.append((p.id, pu.id))
        db.commit()
        slot_1_id = slot_1.id
        slot_2_id = slot_2.id
        doc_id = doc.id
        hosp_id = hosp.id
    finally:
        db.close()

    # --- Test A: UnifiedAppointmentEngine.book_appointment (with_for_update) ---
    barrier_a = threading.Barrier(20)

    def worker_unified(idx):
        p_id, u_id = patient_ids[idx]
        s = TestSession()
        barrier_a.wait()
        try:
            apt = UnifiedAppointmentEngine.book_appointment(
                db=s,
                patient_id=p_id,
                hospital_id=hosp_id,
                doctor_id=doc_id,
                slot_id=slot_1_id,
                booking_source="ONLINE",
                appointment_type=AppointmentType.GENERAL.value,
                symptoms=f"Concurrent request {idx}",
                created_by_user_id=u_id,
                created_by_role="patient",
            )
            return {"thread": idx, "ok": True, "apt_id": apt.id if apt else None, "msg": "Confirmed", "err": None}
        except Exception as e:
            s.rollback()
            return {"thread": idx, "ok": False, "apt_id": None, "msg": None, "err": f"{type(e).__name__}: {e}"}
        finally:
            s.close()

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=20) as ex:
        res_a = list(ex.map(worker_unified, range(20)))
    elapsed_a = (time.perf_counter() - t0) * 1000

    db_chk = TestSession()
    s1_after = db_chk.query(AppointmentSlot).filter(AppointmentSlot.id == slot_1_id).first()
    apts_1 = db_chk.query(Appointment).filter(Appointment.slot_id == slot_1_id).all()
    print("--- Test A: UnifiedAppointmentEngine.book_appointment (20 threads, Slot #1, capacity=1) ---")
    succ_a = [r for r in res_a if r["ok"]]
    err_a = [r for r in res_a if r["err"]]
    rej_a = [r for r in res_a if not r["ok"] and not r["err"]]
    print(f"Elapsed: {elapsed_a:.1f} ms | Succeeded: {len(succ_a)} | Gracefully Rejected: {len(rej_a)} | Exceptions: {len(err_a)}")
    print(f"DB Slot #1 after race: status={s1_after.status}, booked_count={s1_after.booked_count}, capacity={s1_after.capacity}")
    print(f"DB Appointments rows created for Slot #1: {len(apts_1)} (ids={[a.id for a in apts_1]})")
    for r in res_a:
        print(f"  Thread {r['thread']:02d}: ok={r['ok']} apt_id={r['apt_id']} msg={r['msg']!r} err={r['err']}")

    # --- Test B: AppointmentScheduler.confirm_booking (used by /appointments/book) ---
    barrier_b = threading.Barrier(20)

    def worker_scheduler(idx):
        p_id, _ = patient_ids[idx]
        s = TestSession()
        barrier_b.wait()
        try:
            ok, msg, apt = AppointmentScheduler.confirm_booking(
                db=s,
                slot_id=slot_2_id,
                patient_id=p_id,
                appointment_type=AppointmentType.GENERAL.value,
                symptoms=f"Concurrent scheduler request {idx}",
            )
            return {"thread": idx, "ok": ok, "apt_id": apt.id if apt else None, "msg": msg, "err": None}
        except Exception as e:
            s.rollback()
            return {"thread": idx, "ok": False, "apt_id": None, "msg": None, "err": f"{type(e).__name__}: {e}"}
        finally:
            s.close()

    t1 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=20) as ex:
        res_b = list(ex.map(worker_scheduler, range(20)))
    elapsed_b = (time.perf_counter() - t1) * 1000

    s2_after = db_chk.query(AppointmentSlot).filter(AppointmentSlot.id == slot_2_id).first()
    apts_2 = db_chk.query(Appointment).filter(Appointment.slot_id == slot_2_id).all()
    print("\n--- Test B: AppointmentScheduler.confirm_booking (20 threads, Slot #2, capacity=1) ---")
    succ_b = [r for r in res_b if r["ok"]]
    err_b = [r for r in res_b if r["err"]]
    rej_b = [r for r in res_b if not r["ok"] and not r["err"]]
    print(f"Elapsed: {elapsed_b:.1f} ms | Succeeded: {len(succ_b)} | Gracefully Rejected: {len(rej_b)} | Exceptions: {len(err_b)}")
    print(f"DB Slot #2 after race: status={s2_after.status}, booked_count={s2_after.booked_count}, capacity={s2_after.capacity}")
    print(f"DB Appointments rows created for Slot #2: {len(apts_2)} (ids={[a.id for a in apts_2]})")
    for r in res_b:
        print(f"  Thread {r['thread']:02d}: ok={r['ok']} apt_id={r['apt_id']} msg={r['msg']!r} err={r['err']}")

    db_chk.close()


def run_feature_audit():
    print("\n" + "=" * 80)
    print("ITEM 5: ENVIRONMENT & CODE-GROUNDED FEATURE STATUS AUDIT")
    print("=" * 80)
    flags = {
        "DATABASE_URL_IS_SQLITE": settings.DATABASE_URL.startswith("sqlite"),
        "ALLOW_SQLITE_FALLBACK": settings.ALLOW_SQLITE_FALLBACK,
        "OPENAI_API_KEY_CONFIGURED": bool(settings.OPENAI_API_KEY),
        "OPENAI_MODEL": settings.OPENAI_MODEL,
        "GOOGLE_MAPS_API_KEY_CONFIGURED": bool(settings.GOOGLE_MAPS_API_KEY),
        "SMS_PROVIDER": settings.SMS_PROVIDER,
        "TWILIO_CREDENTIALS_CONFIGURED": bool(
            settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER
        ),
        "DEVELOPMENT_SHOW_OTP": settings.DEVELOPMENT_SHOW_OTP,
    }
    for k, v in flags.items():
        print(f"  {k}: {v}")

    # Check clinical engine cached model & prescription engine initialization
    from app.ai.clinical_engine import ClinicalIntelligenceEngine
    from app.ai.prescription_engine import DigitalPrescriptionEngine
    ClinicalIntelligenceEngine.initialize()
    DigitalPrescriptionEngine.initialize()
    print(f"  CLINICAL_ENGINE_RECORDS: {len(ClinicalIntelligenceEngine._records)}")
    print(f"  PRESCRIPTION_ENGINE_RECORDS: {len(DigitalPrescriptionEngine._records)}")
    print(f"  TRAINED_METRICS: {ClinicalIntelligenceEngine.get_metrics()}")


if __name__ == "__main__":
    run_concurrency_stress()
    run_feature_audit()
