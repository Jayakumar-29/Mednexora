"""
MedNexora Patient Queue & Consultation Dataset Generator.
Synthesizes realistic hospital consultation logs incorporating multi-attribute patient details:
- Patient Demographics: Age, Age Group, Gender, Blood Group, Area
- Clinical Triage: Department, Priority Tier (Routine/Priority/Emergency), Symptoms
- Targets: Waiting Time, Average Consultation Time, and Total Visit Time
"""
from datetime import datetime, date, time, timedelta
import random
from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd

from app.ai.waiting_time.features import FeatureEngineeringService, APPOINTMENT_TYPE_DEFAULT_MINUTES


COIMBATORE_AREAS = [
    "Peelamedu", "Ramanathapuram", "Saibaba Colony", "RS Puram",
    "Gandhipuram", "Neelambur", "Saravanampatti", "Singanallur"
]

BLOOD_GROUPS = ["A+", "B+", "O+", "AB+", "A-", "B-", "O-", "AB-"]

PATIENT_FIRST_NAMES = [
    "Rahul", "Priya", "Anand", "Divya", "Karthik", "Sneha", "Vignesh", "Meera",
    "Arun", "Deepa", "Suresh", "Lakshmi", "Rajesh", "Kavita", "Manoj", "Pooja",
    "Sanjay", "Ananya", "Gautham", "Swathi", "Rohan", "Nisha", "Aditya", "Bhavana"
]

PATIENT_LAST_NAMES = [
    "Sharma", "Kumar", "Verma", "Patel", "Iyer", "Nair", "Rao", "Reddy",
    "Sundaram", "Menon", "Joshi", "Das", "Kulkarni", "Singh", "Krishnan"
]

SYMPTOM_SAMPLES = {
    "Cardiology": ["Chest pain on exertion", "Palpitations and shortness of breath", "High BP follow-up"],
    "Orthopedics": ["Severe knee osteoarthritis", "Acute lumbar back pain", "Post-trauma ankle sprain"],
    "Pediatrics": ["High fever with chills", "Persistent nocturnal cough", "Developmental assessment"],
    "Neurology": ["Throbbing unilateral migraine", "Persistent numbness in fingers", "Dizziness & vertigo"],
    "Dermatology": ["Eczematous skin flare-up", "Pruritic rash and erythema", "Chronic psoriasis review"],
    "General Medicine": ["Low grade fever & malaise", "Acute gastric pain and acidity", "Seasonal viral flu"],
    "Gastroenterology": ["Upper abdominal discomfort", "Chronic acid reflux", "Bloating after meals"],
    "Pulmonology": ["Wheezing and chest tightness", "Chronic dry cough", "Asthma review"]
}


class SyntheticQueueDataGenerator:
    """
    Generates realistic, chronologically ordered hospital consultation logs
    incorporating varying consultation times, late arrivals, no-shows,
    emergency interruptions, and detailed patient demographics.
    """

    @classmethod
    def generate_chronological_dataset(
        cls,
        num_doctors: int = 12,
        days: int = 21,
        appointments_per_day_per_doc: int = 16,
        random_seed: int = 42
    ) -> pd.DataFrame:
        """
        Builds a chronological DataFrame of historical appointment queues
        with patient details and the 3 core targets:
        1. waiting_time (actual wait in minutes)
        2. avg_time (actual doctor consultation duration in minutes)
        3. total_time (overall hospital stay turnaround: wait + consult + triage buffer)
        """
        random.seed(random_seed)
        np.random.seed(random_seed)

        rows = []
        base_date = date(2026, 9, 1)

        doctor_profiles = [
            {"id": 1, "name": "Dr. Aarav Sharma", "dept": "Cardiology", "base_dur": 22, "variance": 5.0, "lateness_prob": 0.12},
            {"id": 2, "name": "Dr. Kavya Rao", "dept": "Dermatology", "base_dur": 15, "variance": 3.0, "lateness_prob": 0.08},
            {"id": 3, "name": "Dr. Arjun Patel", "dept": "Orthopedics", "base_dur": 25, "variance": 6.0, "lateness_prob": 0.18},
            {"id": 4, "name": "Dr. Meera Nair", "dept": "Pediatrics", "base_dur": 18, "variance": 4.0, "lateness_prob": 0.10},
            {"id": 5, "name": "Dr. Rahul Verma", "dept": "Neurology", "base_dur": 28, "variance": 6.5, "lateness_prob": 0.15},
            {"id": 6, "name": "Dr. Vikram Iyer", "dept": "General Medicine", "base_dur": 16, "variance": 3.5, "lateness_prob": 0.10},
            {"id": 7, "name": "Dr. Aditya Joshi", "dept": "Gastroenterology", "base_dur": 20, "variance": 4.5, "lateness_prob": 0.12},
            {"id": 8, "name": "Dr. Ishita Das", "dept": "Pulmonology", "base_dur": 22, "variance": 4.8, "lateness_prob": 0.14},
            {"id": 9, "name": "Dr. Naveen Rao", "dept": "Nephrology", "base_dur": 24, "variance": 5.2, "lateness_prob": 0.15},
            {"id": 10, "name": "Dr. Pooja Kulkarni", "dept": "Urology", "base_dur": 20, "variance": 4.0, "lateness_prob": 0.11},
            {"id": 11, "name": "Dr. Rohan Singh", "dept": "Oncology", "base_dur": 26, "variance": 6.0, "lateness_prob": 0.16},
            {"id": 12, "name": "Dr. Diya Krishnan", "dept": "Endocrinology", "base_dur": 18, "variance": 4.0, "lateness_prob": 0.09},
        ]

        app_types = ["General Consultation", "Follow-up", "Specialist Consultation", "Detailed Consultation"]
        app_type_weights = [0.45, 0.30, 0.15, 0.10]

        patient_seq_id = 1000

        for day_offset in range(days):
            current_date = base_date + timedelta(days=day_offset)
            dow = current_date.weekday()
            # Skip Sundays
            if dow == 6:
                continue

            for doc in doctor_profiles[:num_doctors]:
                doc_start = datetime.combine(current_date, time(9, 0))
                # Doctor actual start (with possible lateness)
                is_late = random.random() < doc["lateness_prob"]
                doc_delay = random.uniform(5.0, 30.0) if is_late else 0.0
                actual_shift_start = doc_start + timedelta(minutes=doc_delay)

                # Emergency simulation on this day
                has_emergency = random.random() < 0.22
                emergency_slot_index = random.randint(3, 8) if has_emergency else -1
                emergency_dur = random.uniform(20.0, 45.0) if has_emergency else 0.0

                current_clock = actual_shift_start
                completed_count = 0
                cancelled_count = 0
                recent_durations = []

                for slot_idx in range(appointments_per_day_per_doc):
                    patient_seq_id += 1
                    app_type = random.choices(app_types, weights=app_type_weights)[0]
                    base_dur = doc["base_dur"]
                    type_dur = APPOINTMENT_TYPE_DEFAULT_MINUTES.get(app_type, base_dur)

                    # Scheduled appointment time (every 20 min from 9:00 AM)
                    sched_time = doc_start + timedelta(minutes=slot_idx * 20)

                    # Patient Demographics Generation
                    if doc["dept"] == "Pediatrics":
                        p_age = random.randint(1, 16)
                    else:
                        # Mix of young adults, middle-aged, seniors
                        p_age = int(np.clip(random.gauss(46, 18), 18, 88))

                    # Age Category Division
                    if p_age < 18:
                        age_group = "Pediatric"
                        age_group_code = 0
                        age_factor = 1.15  # Pediatric exams take slightly longer
                    elif p_age <= 35:
                        age_group = "Young Adult"
                        age_group_code = 1
                        age_factor = 0.95
                    elif p_age <= 59:
                        age_group = "Adult"
                        age_group_code = 2
                        age_factor = 1.00
                    else:
                        age_group = "Senior"
                        age_group_code = 3
                        age_factor = 1.20  # Seniors often have multiple comorbidities

                    p_gender = random.choice(["Male", "Female"])
                    p_blood = random.choice(BLOOD_GROUPS)
                    p_area = random.choice(COIMBATORE_AREAS)
                    p_name = f"{random.choice(PATIENT_FIRST_NAMES)} {random.choice(PATIENT_LAST_NAMES)}"

                    # Priority Tier Division
                    priority_rand = random.random()
                    if has_emergency and slot_idx == emergency_slot_index:
                        priority_tier = "Emergency"
                        priority_code = 2
                    elif priority_rand < 0.15:
                        priority_tier = "Priority"
                        priority_code = 1
                    else:
                        priority_tier = "Routine"
                        priority_code = 0

                    dept_symptoms = SYMPTOM_SAMPLES.get(doc["dept"], ["General clinical consultation"])
                    p_symptom = random.choice(dept_symptoms)

                    # Patient behavior: no-show / cancellation
                    is_no_show = random.random() < 0.06
                    is_cancelled = random.random() < 0.04

                    if is_no_show or is_cancelled:
                        cancelled_count += 1
                        continue

                    # If emergency arrives before this patient
                    if has_emergency and slot_idx == emergency_slot_index:
                        current_clock += timedelta(minutes=emergency_dur)

                    # 1. TARGET 1: WAITING TIME
                    actual_consult_start = max(current_clock, sched_time)
                    actual_wait_minutes = max(0.0, (actual_consult_start - sched_time).total_seconds() / 60.0)

                    # 2. TARGET 2: AVERAGE CONSULTATION TIME (per patient)
                    effective_mean_dur = type_dur * age_factor
                    actual_consult_dur = max(6.0, random.gauss(effective_mean_dur, doc["variance"]))
                    current_clock = actual_consult_start + timedelta(minutes=actual_consult_dur)
                    completed_count += 1
                    recent_durations.append(actual_consult_dur)

                    # 3. TARGET 3: TOTAL TIME (Waiting + Consultation + 5-10 min check-in / pharmacy transit)
                    triage_and_pharmacy_buffer = random.uniform(5.0, 10.0)
                    total_visit_time = actual_wait_minutes + actual_consult_dur + triage_and_pharmacy_buffer

                    # Queue telemetry features
                    patients_ahead = max(0, slot_idx - completed_count - cancelled_count + 1)
                    recent_3_avg = float(np.mean(recent_durations[-3:])) if recent_durations else float(doc["base_dur"])
                    hist_avg = float(np.mean(recent_durations)) if recent_durations else float(doc["base_dur"])

                    row = {
                        "timestamp": sched_time.isoformat(),
                        "patient_id": patient_seq_id,
                        "patient_name": p_name,
                        "patient_age": p_age,
                        "age_group": age_group,
                        "age_group_code": age_group_code,
                        "patient_gender": p_gender,
                        "gender_code": 1.0 if p_gender == "Male" else 0.0,
                        "blood_group": p_blood,
                        "patient_area": p_area,
                        "priority_tier": priority_tier,
                        "priority_code": float(priority_code),
                        "symptoms": p_symptom,
                        "doctor_id": doc["id"],
                        "doctor_name": doc["name"],
                        "department": doc["dept"],
                        "appointment_type": app_type,
                        "patients_ahead": float(patients_ahead),
                        "queue_position": float(slot_idx + 1),
                        "doctor_scheduled_minutes_remaining": max(0.0, (17 * 60) - (sched_time.hour * 60 + sched_time.minute)),
                        "doctor_delay_minutes": float(doc_delay),
                        "is_doctor_emergency_duty": 1.0 if (has_emergency and slot_idx >= emergency_slot_index) else 0.0,
                        "is_consultation_in_progress": 1.0 if slot_idx > 0 else 0.0,
                        "current_consultation_elapsed_minutes": float(random.uniform(2.0, 15.0) if slot_idx > 0 else 0.0),
                        "hist_avg_consultation_duration": hist_avg,
                        "recent_3_avg_duration": recent_3_avg,
                        "emergency_cases_ahead": 1.0 if (has_emergency and slot_idx >= emergency_slot_index) else 0.0,
                        "completed_today_count": float(completed_count),
                        "cancelled_or_noshow_today_count": float(cancelled_count),
                        "scheduled_appointment_duration": float(type_dur),
                        "day_of_week": float(dow),
                        "hour_of_day": float(sched_time.hour),
                        "minute_of_day": float(sched_time.hour * 60 + sched_time.minute),
                        "doctor_workload_ratio": float(min(1.5, (slot_idx + 1) / 25.0)),
                        # Three Core Targets:
                        "waiting_time": float(round(actual_wait_minutes, 2)),
                        "actual_wait_minutes": float(round(actual_wait_minutes, 2)),
                        "avg_time": float(round(actual_consult_dur, 2)),
                        "total_time": float(round(total_visit_time, 2)),
                        "is_synthetic": True,
                    }
                    rows.append(row)

        df = pd.DataFrame(rows)
        # Sort strictly chronologically
        df["dt"] = pd.to_datetime(df["timestamp"])
        df = df.sort_values(by=["dt"]).reset_index(drop=True)
        df = df.drop(columns=["dt"])
        return df

    @classmethod
    def divide_patient_dataset(
        cls,
        df: pd.DataFrame,
        train_ratio: float = 0.70,
        val_ratio: float = 0.15,
        test_ratio: float = 0.15
    ) -> Dict[str, Any]:
        """
        Divides the patient details dataset:
        1. Chronological Holdout Partitioning: 70% Train, 15% Validation, 15% Test
        2. Demographic Sub-divisions: By Age Group, Priority Level, and Department
        """
        n = len(df)
        train_end = int(n * train_ratio)
        val_end = int(n * (train_ratio + val_ratio))

        train_df = df.iloc[:train_end].copy()
        val_df = df.iloc[train_end:val_end].copy()
        test_df = df.iloc[val_end:].copy()

        # Age group summary
        age_group_counts = df["age_group"].value_counts().to_dict()
        priority_counts = df["priority_tier"].value_counts().to_dict()
        dept_counts = df["department"].value_counts().to_dict()

        return {
            "total_records": n,
            "train_records": len(train_df),
            "val_records": len(val_df),
            "test_records": len(test_df),
            "divisions": {
                "age_groups": age_group_counts,
                "priority_tiers": priority_counts,
                "departments": dept_counts,
            },
            "train_df": train_df,
            "val_df": val_df,
            "test_df": test_df,
        }
