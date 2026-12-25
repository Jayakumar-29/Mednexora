"""
Part A.7 Verification: 10 runs x 20 simultaneous threads each for
(1) Booking, (2) Cancelling, and (3) Rescheduling — all via shared atomic slot_allocator.
"""
import os
import sys
import threading
import time
import warnings
warnings.filterwarnings("ignore")
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

RAW_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(RAW_DIR, "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
os.chdir(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.database.session import Base
import app.models  # noqa: F401
from app.models.user import User, Patient, Doctor, UserRole
from app.models.hospital import Hospital, VerificationStatus
from app.models.appointment import (
    DoctorAvailability, DoctorStatus, AppointmentSlot, SlotStatus, Appointment, AppointmentStatus, AppointmentType
)
from app.services.unified_appointment_engine import UnifiedAppointmentEngine
from app.ai.appointment_engine.scheduler import AppointmentScheduler
from app.ai.appointment_engine.slot_allocator import (
    cancel_slot_and_appointment_atomically,
    reschedule_slot_and_appointment_atomically,
)


def main():
    print("=" * 84)
    print("PART A.7: 10 x 20-THREAD CONCURRENCY TESTS (BOOKING, CANCELLING, RESCHEDULING)")
    print("=" * 84)

    test_db_path = os.path.join(RAW_DIR, "_part_a7_concurrency.db")
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    test_engine = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False, "timeout": 20},
    )
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    # Seed hospital, doctor, 40 slots, 20 patients
    db = TestSession()
    try:
        doc_user = User(username="doc_a7", password_hash="x", role=UserRole.DOCTOR.value, mobile_number="+919000000777", is_active=True)
        db.add(doc_user)
        db.flush()

        hosp = Hospital(
            hospital_code="A7-H1", name="Atomic Part A7 Hospital", address="Test Addr", city="Coimbatore",
            state="Tamil Nadu", latitude=11.0168, longitude=76.9558, phone="0422-111111",
            verified_by_mednexora=True, verification_status=VerificationStatus.VERIFIED.value,
            approved_for_listing=True, active=True,
        )
        db.add(hosp)
        db.flush()

        doc = Doctor(user_id=doc_user.id, doctor_id="DOC-A7-1", full_name="Dr. Atomic All", specialization="Cardiology", hospital_id=hosp.id, active=True, approved_for_booking=True)
        db.add(doc)
        db.flush()

        base_day = date.today() + timedelta(days=5)
        slots = []
        for idx in range(50):
            s_day = base_day + timedelta(days=idx)
            avail = DoctorAvailability(doctor_id=doc.id, available_date=s_day, day_of_week=s_day.strftime("%A"), start_time="09:00", end_time="17:00", status=DoctorStatus.AVAILABLE.value, consultation_minutes=20, max_patients=25, is_available=True)
            db.add(avail)
            db.flush()
            st = datetime.combine(s_day, datetime.min.time()).replace(hour=10, minute=0)
            sl = AppointmentSlot(doctor_id=doc.id, hospital_id=hosp.id, availability_id=avail.id, slot_date=s_day, start_time="10:00", end_time="10:20", duration_minutes=20, starts_at=st, capacity=1, booked_count=0, status=SlotStatus.AVAILABLE.value)
            db.add(sl)
            db.flush()
            slots.append(sl.id)

        patient_ids = []
        for i in range(20):
            pu = User(username=f"pat_a7_{i}", password_hash="x", role=UserRole.PATIENT.value, mobile_number=f"+91930000{i:04d}", is_active=True)
            db.add(pu)
            db.flush()
            p = Patient(user_id=pu.id, full_name=f"Part A7 Patient {i}", age=25 + i)
            db.add(p)
            db.flush()
            patient_ids.append((p.id, pu.id))

        db.commit()
        doc_id, hosp_id = doc.id, hosp.id
    finally:
        db.close()

    # 1. BOOKING: 10 runs x 20 threads on UnifiedAppointmentEngine + 10 runs x 20 on Scheduler
    print("\n--- 1A. BOOKING (UnifiedAppointmentEngine.book_appointment, 10 runs x 20 threads) ---")
    book_a_ok = []
    for run_idx, slot_id in enumerate(slots[:10], 1):
        barrier = threading.Barrier(20)
        def wb_u(t_idx, _s=slot_id, _b=barrier):
            pid, uid = patient_ids[t_idx]
            s = TestSession(); _b.wait()
            try:
                apt = UnifiedAppointmentEngine.book_appointment(db=s, patient_id=pid, hospital_id=hosp_id, doctor_id=doc_id, slot_id=_s, booking_source="ONLINE", created_by_user_id=uid, created_by_role="patient")
                return apt.id
            except Exception:
                s.rollback(); return None
            finally:
                s.close()
        with ThreadPoolExecutor(max_workers=20) as ex:
            wins = [r for r in ex.map(wb_u, range(20)) if r is not None]
        chk = TestSession()
        sl = chk.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
        cnt = chk.query(Appointment).filter(Appointment.slot_id == slot_id).count()
        chk.close()
        book_a_ok.append((len(wins), cnt, sl.booked_count, sl.status))
        print(f"  Run {run_idx:02d}/10 (slot={slot_id:02d}): succeeded={len(wins)}/20 | db_apts={cnt} | booked_count={sl.booked_count} | status={sl.status}")

    print("\n--- 1B. BOOKING (AppointmentScheduler.confirm_booking, 10 runs x 20 threads) ---")
    book_b_ok = []
    for run_idx, slot_id in enumerate(slots[10:20], 1):
        barrier = threading.Barrier(20)
        def wb_s(t_idx, _s=slot_id, _b=barrier):
            pid, _ = patient_ids[t_idx]
            s = TestSession(); _b.wait()
            try:
                ok, _, apt = AppointmentScheduler.confirm_booking(db=s, slot_id=_s, patient_id=pid)
                return apt.id if ok else None
            except Exception:
                s.rollback(); return None
            finally:
                s.close()
        with ThreadPoolExecutor(max_workers=20) as ex:
            wins = [r for r in ex.map(wb_s, range(20)) if r is not None]
        chk = TestSession()
        sl = chk.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
        cnt = chk.query(Appointment).filter(Appointment.slot_id == slot_id).count()
        chk.close()
        book_b_ok.append((len(wins), cnt, sl.booked_count, sl.status))
        print(f"  Run {run_idx:02d}/10 (slot={slot_id:02d}): succeeded={len(wins)}/20 | db_apts={cnt} | booked_count={sl.booked_count} | status={sl.status}")

    # 2. CANCELLING: Seed 10 booked appointments on slots[20:30]; fire 20 concurrent cancel threads per appointment
    print("\n--- 2. CANCELLING (cancel_slot_and_appointment_atomically, 10 runs x 20 threads) ---")
    cancel_ok = []
    for run_idx, slot_id in enumerate(slots[20:30], 1):
        s0 = TestSession()
        pid, uid = patient_ids[0]
        apt = UnifiedAppointmentEngine.book_appointment(db=s0, patient_id=pid, hospital_id=hosp_id, doctor_id=doc_id, slot_id=slot_id, booking_source="ONLINE", created_by_user_id=uid, created_by_role="patient")
        apt_id = apt.id
        s0.close()

        barrier = threading.Barrier(20)
        def wc(t_idx, _aid=apt_id, _b=barrier):
            s = TestSession(); _b.wait()
            try:
                ok, _, _, _ = cancel_slot_and_appointment_atomically(db=s, appointment_id=_aid, next_status="CANCELLED", reason=f"Race cancel {t_idx}", actor_role="patient")
                return ok
            except Exception:
                s.rollback(); return False
            finally:
                s.close()
        with ThreadPoolExecutor(max_workers=20) as ex:
            wins = [r for r in ex.map(wc, range(20)) if r]
        chk = TestSession()
        sl = chk.query(AppointmentSlot).filter(AppointmentSlot.id == slot_id).first()
        apt_chk = chk.query(Appointment).filter(Appointment.id == apt_id).first()
        chk.close()
        cancel_ok.append((len(wins), apt_chk.status, sl.booked_count, sl.status))
        print(f"  Run {run_idx:02d}/10 (apt={apt_id:02d}, slot={slot_id:02d}): succeeded={len(wins)}/20 | apt_status={apt_chk.status} | booked_count={sl.booked_count} | slot_status={sl.status}")

    # 3. RESCHEDULING: Seed 10 groups of 20 confirmed appointments trying to reschedule simultaneously onto 1 target slot (slots[30:40])
    # Wait: or for each run, 20 existing appointments contend simultaneously for ONE replacement target slot (capacity=1)!
    print("\n--- 3. RESCHEDULING (reschedule_slot_and_appointment_atomically onto 1 target slot, 10 runs x 20 threads) ---")
    resched_ok = []
    # Pre-create 20 appointments on extra slots for run 1..10 cleanly using 20 separate reusable origin slots or new slots each run
    db_extra = TestSession()
    origin_slot_batches = []
    for run_idx in range(10):
        batch = []
        s_day = base_day + timedelta(days=60 + run_idx)
        av = DoctorAvailability(doctor_id=doc_id, available_date=s_day, day_of_week=s_day.strftime("%A"), start_time="08:00", end_time="20:00", status=DoctorStatus.AVAILABLE.value, consultation_minutes=15, max_patients=50, is_available=True)
        db_extra.add(av); db_extra.flush()
        for t in range(20):
            hh = 8 + (t * 20) // 60
            mm = (t * 20) % 60
            st = datetime.combine(s_day, datetime.min.time()).replace(hour=hh, minute=mm)
            osl = AppointmentSlot(doctor_id=doc_id, hospital_id=hosp_id, availability_id=av.id, slot_date=s_day, start_time=f"{hh:02d}:{mm:02d}", end_time=f"{hh:02d}:{mm+15:02d}", duration_minutes=15, starts_at=st, capacity=1, booked_count=0, status=SlotStatus.AVAILABLE.value)
            db_extra.add(osl); db_extra.flush()
            batch.append(osl.id)
        db_extra.commit()
        apts_for_run = []
        for t in range(20):
            pid, _ = patient_ids[t]
            osl_obj = db_extra.query(AppointmentSlot).filter(AppointmentSlot.id == batch[t]).first()
            osl_obj.booked_count = 1
            osl_obj.status = SlotStatus.BOOKED.value
            ap = Appointment(
                appointment_code=f"APT-A7R-{run_idx}-{t}",
                patient_id=pid,
                hospital_id=hosp_id,
                doctor_id=doc_id,
                slot_id=batch[t],
                department="Cardiology",
                appointment_type=AppointmentType.GENERAL.value,
                status=AppointmentStatus.CONFIRMED.value,
                scheduled_at=osl_obj.starts_at,
                scheduled_end=osl_obj.starts_at + timedelta(minutes=15),
                booking_source="ONLINE",
            )
            db_extra.add(ap)
            db_extra.flush()
            apts_for_run.append((ap.id, batch[t]))
        db_extra.commit()
        origin_slot_batches.append(apts_for_run)
    db_extra.close()

    for run_idx, target_slot_id in enumerate(slots[30:40], 1):
        contenders = origin_slot_batches[run_idx - 1]
        barrier = threading.Barrier(20)
        def wr(t_idx, _cont=contenders, _ts=target_slot_id, _b=barrier):
            aid, _ = _cont[t_idx]
            s = TestSession(); _b.wait()
            try:
                ok, _, _, _ = reschedule_slot_and_appointment_atomically(db=s, appointment_id=aid, new_slot_id=_ts, reason=f"Race resched {t_idx}", actor_role="receptionist")
                return ok
            except Exception:
                s.rollback(); return False
            finally:
                s.close()
        with ThreadPoolExecutor(max_workers=20) as ex:
            wins = [r for r in ex.map(wr, range(20)) if r]
        chk = TestSession()
        tsl = chk.query(AppointmentSlot).filter(AppointmentSlot.id == target_slot_id).first()
        cnt = chk.query(Appointment).filter(Appointment.slot_id == target_slot_id).count()
        chk.close()
        resched_ok.append((len(wins), cnt, tsl.booked_count, tsl.status))
        print(f"  Run {run_idx:02d}/10 (target_slot={target_slot_id:02d}): succeeded={len(wins)}/20 | db_apts_on_target={cnt} | target_booked_count={tsl.booked_count} | target_status={tsl.status}")

    print("\nFINAL INVARIANT CHECK:")
    print(f"  Booking Path A (10/10 = 1/20):  {all(x == (1, 1, 1, SlotStatus.BOOKED.value) for x in book_a_ok)}")
    print(f"  Booking Path B (10/10 = 1/20):  {all(x == (1, 1, 1, SlotStatus.BOOKED.value) for x in book_b_ok)}")
    print(f"  Cancelling     (10/10 = 1/20):  {all(x == (1, AppointmentStatus.CANCELLED.value, 0, SlotStatus.AVAILABLE.value) for x in cancel_ok)}")
    print(f"  Rescheduling   (10/10 = 1/20):  {all(x == (1, 1, 1, SlotStatus.BOOKED.value) for x in resched_ok)}")

    test_engine.dispose()
    if os.path.exists(test_db_path):
        os.remove(test_db_path)


if __name__ == "__main__":
    main()
