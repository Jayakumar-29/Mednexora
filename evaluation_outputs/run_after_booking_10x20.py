import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(EVAL_DIR, "..", "backend"))
os.chdir(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.database.session import Base
import app.models  # noqa: F401
from app.models.user import User, Patient, Doctor, UserRole
from app.models.hospital import Hospital, VerificationStatus
from app.models.appointment import (
    DoctorAvailability, DoctorStatus, AppointmentSlot, SlotStatus, Appointment, AppointmentType
)
from app.services.unified_appointment_engine import UnifiedAppointmentEngine
from app.ai.appointment_engine.scheduler import AppointmentScheduler


def run_10x20_suite():
    print("=" * 84)
    print("REQUIREMENT 1 AFTER-FIX: 10 x 20-THREAD SIMULTANEOUS BOOKING ON SHARED ATOMIC UPDATE")
    print("=" * 84)

    test_db_path = os.path.join(EVAL_DIR, "concurrency_after_test.db")
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    test_engine = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False, "timeout": 20},
    )
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    # Seed 1 Hospital, 1 Doctor, 20 single-capacity slots (10 for UnifiedEngine, 10 for Scheduler), 20 Patients
    db = TestSession()
    try:
        doc_user = User(
            username="doc_atomic_test",
            password_hash="x",
            role=UserRole.DOCTOR.value,
            mobile_number="+919000000101",
            is_active=True,
        )
        db.add(doc_user)
        db.flush()

        hosp = Hospital(
            hospital_code="ATOM-H1",
            name="Atomic Test Hospital",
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
            doctor_id="DOC-ATOM-1",
            full_name="Dr. Atomic Booking",
            specialization="Cardiology",
            hospital_id=hosp.id,
            active=True,
            approved_for_booking=True,
        )
        db.add(doc)
        db.flush()

        base_day = date.today() + timedelta(days=3)
        slots_unified = []
        slots_sched = []
        for idx in range(20):
            s_day = base_day + timedelta(days=idx)
            avail = DoctorAvailability(
                doctor_id=doc.id,
                available_date=s_day,
                day_of_week=s_day.strftime("%A"),
                start_time="09:00",
                end_time="17:00",
                status=DoctorStatus.AVAILABLE.value,
                consultation_minutes=20,
                max_patients=25,
                is_available=True,
            )
            db.add(avail)
            db.flush()
            st = datetime.combine(s_day, datetime.min.time()).replace(hour=10, minute=0)
            sl = AppointmentSlot(
                doctor_id=doc.id,
                hospital_id=hosp.id,
                availability_id=avail.id,
                slot_date=s_day,
                start_time="10:00",
                end_time="10:20",
                duration_minutes=20,
                starts_at=st,
                capacity=1,
                booked_count=0,
                status=SlotStatus.AVAILABLE.value,
            )
            db.add(sl)
            db.flush()
            if idx < 10:
                slots_unified.append(sl.id)
            else:
                slots_sched.append(sl.id)

        patient_ids = []
        for i in range(20):
            pu = User(
                username=f"pat_atom_{i}",
                password_hash="x",
                role=UserRole.PATIENT.value,
                mobile_number=f"+91920000{i:04d}",
                is_active=True,
            )
            db.add(pu)
            db.flush()
            p = Patient(user_id=pu.id, full_name=f"Atomic Patient {i}", age=25 + i)
            db.add(p)
            db.flush()
            patient_ids.append((p.id, pu.id))

        db.commit()
        doc_id = doc.id
        hosp_id = hosp.id
    finally:
        db.close()

    # Run 10 rounds x 20 threads on UnifiedAppointmentEngine.book_appointment
    print("\n--- Path A: UnifiedAppointmentEngine.book_appointment (10 runs x 20 simultaneous threads) ---")
    path_a_wins = []
    for run_idx, slot_id in enumerate(slots_unified, start=1):
        barrier = threading.Barrier(20)

        def w_unified(t_idx, _slot_id=slot_id, _barrier=barrier):
            p_id, u_id = patient_ids[t_idx]
            s = TestSession()
            _barrier.wait()
            try:
                apt = UnifiedAppointmentEngine.book_appointment(
                    db=s,
                    patient_id=p_id,
                    hospital_id=hosp_id,
                    doctor_id=doc_id,
                    slot_id=_slot_id,
                    booking_source="ONLINE",
                    appointment_type=AppointmentType.GENERAL.value,
                    symptoms=f"Concurrent unified run={run_idx} t={t_idx}",
                    created_by_user_id=u_id,
                    created_by_role="patient",
                )
                return {"ok": True, "apt_id": apt.id, "msg": "OK"}
            except Exception as exc:
                s.rollback()
                return {"ok": False, "apt_id": None, "msg": str(exc)}
            finally:
                s.close()

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=20) as ex:
            results = list(ex.map(w_unified, range(20)))
        ms = (time.perf_counter() - t0) * 1000

        chk = TestSession()
        sl_after = chk.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
        apt_cnt = chk.query(Appointment).filter(Appointment.slot_id == slot_id).count()
        chk.close()

        ok_cnt = sum(1 for r in results if r["ok"])
        rej_cnt = 20 - ok_cnt
        path_a_wins.append((ok_cnt, apt_cnt, sl_after.booked_count, sl_after.status))
        print(
            f"  Run {run_idx:02d}/10 (slot={slot_id:02d}): elapsed={ms:6.1f}ms | succeeded={ok_cnt}/20 "
            f"| rejected={rej_cnt}/20 | db_appointments={apt_cnt} | booked_count={sl_after.booked_count} | status={sl_after.status}"
        )

    # Run 10 rounds x 20 threads on AppointmentScheduler.confirm_booking
    print("\n--- Path B: AppointmentScheduler.confirm_booking (10 runs x 20 simultaneous threads) ---")
    path_b_wins = []
    for run_idx, slot_id in enumerate(slots_sched, start=1):
        barrier = threading.Barrier(20)

        def w_sched(t_idx, _slot_id=slot_id, _barrier=barrier):
            p_id, _ = patient_ids[t_idx]
            s = TestSession()
            _barrier.wait()
            try:
                ok, msg, apt = AppointmentScheduler.confirm_booking(
                    db=s,
                    slot_id=_slot_id,
                    patient_id=p_id,
                    appointment_type=AppointmentType.GENERAL.value,
                    symptoms=f"Concurrent scheduler run={run_idx} t={t_idx}",
                )
                return {"ok": ok, "apt_id": apt.id if apt else None, "msg": msg}
            except Exception as exc:
                s.rollback()
                return {"ok": False, "apt_id": None, "msg": str(exc)}
            finally:
                s.close()

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=20) as ex:
            results = list(ex.map(w_sched, range(20)))
        ms = (time.perf_counter() - t0) * 1000

        chk = TestSession()
        sl_after = chk.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
        apt_cnt = chk.query(Appointment).filter(Appointment.slot_id == slot_id).count()
        chk.close()

        ok_cnt = sum(1 for r in results if r["ok"])
        rej_cnt = 20 - ok_cnt
        path_b_wins.append((ok_cnt, apt_cnt, sl_after.booked_count, sl_after.status))
        print(
            f"  Run {run_idx:02d}/10 (slot={slot_id:02d}): elapsed={ms:6.1f}ms | succeeded={ok_cnt}/20 "
            f"| rejected={rej_cnt}/20 | db_appointments={apt_cnt} | booked_count={sl_after.booked_count} | status={sl_after.status}"
        )

    all_ok_a = all(x == (1, 1, 1, SlotStatus.BOOKED.value) for x in path_a_wins)
    all_ok_b = all(x == (1, 1, 1, SlotStatus.BOOKED.value) for x in path_b_wins)
    print("\nSummary:")
    print(f"  Path A (UnifiedAppointmentEngine): 10/10 strict single-booking invariant = {all_ok_a}")
    print(f"  Path B (AppointmentScheduler):     10/10 strict single-booking invariant = {all_ok_b}")
    test_engine.dispose()
    if os.path.exists(test_db_path):
        os.remove(test_db_path)


if __name__ == "__main__":
    run_10x20_suite()
