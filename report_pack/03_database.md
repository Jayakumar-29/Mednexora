# 03 – Database Schema (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

Inspecting the live SQLAlchemy metadata (`backend/app/database/session.py`, `report_pack/raw_logs/db_schema_tables.txt`) shows **42 physical tables** in `backend/mednexora_dev.db`. Note that `config.py` specifies PostgreSQL (`psycopg2`) with `ALLOW_SQLITE_FALLBACK=True`, so local runs fall back automatically to SQLite when port `5432` is unreachable.

## 1. Entity Relationship Diagram (Top 12 Core Tables)

```mermaid
erDiagram
    users ||--o| patients : "1:1 role profile"
    users ||--o| doctors : "1:1 role profile"
    users ||--o| admins : "1:1 role profile"
    users ||--o| receptionists : "1:1 role profile"
    users ||--o{ notifications : receives

    hospitals ||--o{ departments : offers
    hospitals ||--o{ doctors : employs
    hospitals ||--o{ appointment_slots : hosts
    hospitals ||--o{ appointments : schedules
    hospitals ||--o{ emergency_cases : receives

    doctors ||--o{ doctor_availability : configures
    doctor_availability ||--o{ appointment_slots : generates
    doctors ||--o{ appointments : attends

    patients ||--o{ appointments : books
    patients ||--o{ emergency_cases : submits
    patients ||--o{ hospital_feedback : writes

    appointment_slots ||--o{ appointments : reserves
    appointments ||--o| appointment_queue : tracks
    appointments ||--o{ waiting_time_predictions : predicts

    users {
        INTEGER id PK
        VARCHAR username
        VARCHAR password_hash
        VARCHAR role
        VARCHAR mobile_number
        BOOLEAN is_active
    }
    patients {
        INTEGER id PK
        INTEGER user_id FK
        VARCHAR full_name
        INTEGER age
        FLOAT latitude
        FLOAT longitude
    }
    doctors {
        INTEGER id PK
        INTEGER user_id FK
        VARCHAR doctor_id
        VARCHAR full_name
        VARCHAR specialization
        INTEGER hospital_id FK
        FLOAT consultation_fee
    }
    admins {
        INTEGER id PK
        INTEGER user_id FK
        VARCHAR access_level
        TEXT permissions
    }
    receptionists {
        INTEGER id PK
        INTEGER user_id FK
        VARCHAR receptionist_id
        INTEGER hospital_id FK
        VARCHAR counter_number
    }
    hospitals {
        INTEGER id PK
        VARCHAR hospital_code
        VARCHAR name
        VARCHAR city
        FLOAT latitude
        FLOAT longitude
        INTEGER total_beds
        BOOLEAN approved_for_listing
    }
    departments {
        INTEGER id PK
        INTEGER hospital_id FK
        VARCHAR name
        BOOLEAN available
    }
    doctor_availability {
        INTEGER id PK
        INTEGER doctor_id FK
        DATE available_date
        VARCHAR start_time
        VARCHAR end_time
        INTEGER consultation_minutes
        INTEGER max_patients
    }
    appointment_slots {
        INTEGER id PK
        INTEGER doctor_id FK
        INTEGER hospital_id FK
        INTEGER availability_id FK
        INTEGER capacity
        INTEGER booked_count
        VARCHAR status
    }
    appointments {
        INTEGER id PK
        VARCHAR appointment_code
        INTEGER patient_id FK
        INTEGER hospital_id FK
        INTEGER doctor_id FK
        INTEGER slot_id FK
        VARCHAR status
        VARCHAR booking_source
        DATETIME scheduled_at
    }
    appointment_queue {
        INTEGER id PK
        INTEGER appointment_id FK
        VARCHAR token
        INTEGER queue_position
        INTEGER estimated_wait_minutes
        VARCHAR queue_status
    }
    emergency_cases {
        INTEGER id PK
        VARCHAR case_id
        INTEGER patient_id FK
        INTEGER hospital_id FK
        INTEGER assigned_doctor_id FK
        VARCHAR arrival_status
        VARCHAR priority
    }
    waiting_time_predictions {
        INTEGER id PK
        INTEGER appointment_id FK
        INTEGER doctor_id FK
        FLOAT predicted_wait_minutes
        VARCHAR model_type
    }
```

---

## 2. Complete Inventory of All 42 Tables (`db_schema_tables.txt`)

| # | Table Name | Purpose | Primary Key | Key Columns & Foreign Keys |
|---|---|---|---|---|
| 1 | `users` | Unified login identity across 4 roles | `id` | `username`, `password_hash`, `role`, `mobile_number`, `is_active` |
| 2 | `patients` | Patient demographics & saved home coordinates | `id` | `user_id -> users.id`, `full_name`, `date_of_birth`, `age`, `gender`, `blood_group`, `latitude`, `longitude` |
| 3 | `doctors` | Doctor profile, specialty, fee, verification & prefs | `id` | `user_id -> users.id`, `hospital_id -> hospitals.id`, `doctor_id`, `specialization`, `registration_number`, `approved_for_booking` |
| 4 | `admins` | Platform/hospital administrator role scopes | `id` | `user_id -> users.id`, `access_level`, `permissions`, `allowed_cities` |
| 5 | `receptionists` | Front-desk staff assignment & counter settings | `id` | `user_id -> users.id`, `hospital_id -> hospitals.id`, `receptionist_id`, `shift`, `counter_number` |
| 6 | `otp_verifications` | Hashed 6-digit SMS OTP challenge records | `id` | `mobile_number`, `otp_hash`, `expires_at`, `verified` |
| 7 | `hospitals` | 143 seeded hospitals + Geo coordinates + flags | `id` | `hospital_code`, `name`, `city`, `state`, `latitude`, `longitude`, `total_beds`, `rating`, `verification_status` |
| 8 | `departments` | Clinical departments offered per hospital | `id` | `hospital_id -> hospitals.id`, `name`, `available`, `emergency_available`, `verified_by_admin` |
| 9 | `treatments` | Treatments/diagnostics & estimated fees per dept | `id` | `department_id -> departments.id`, `hospital_id -> hospitals.id`, `treatment_name`, `estimated_cost` |
| 10 | `hospital_facilities` | Facility badges/capabilities per hospital | `id` | `hospital_id -> hospitals.id`, `name`, `description` |
| 11 | `hospital_images` | Hospital gallery images mapped from dataset | `id` | `hospital_id -> hospitals.id`, `image_url`, `image_type`, `source` |
| 12 | `hospital_health_issues` | Mapping of 433 clinical issues to hospitals (`38,539` rows) | `id` | `hospital_id -> hospitals.id`, `issue_no`, `category`, `health_issue`, `department_name`, `urgency` |
| 13 | `hospital_verification_documents` | Licenses, issuers & expiry tracking for admin QA | `id` | `hospital_id -> hospitals.id`, `reviewed_by_admin_id -> admins.id`, `license_number`, `expiry_date`, `status` |
| 14 | `patient_locations` | GPS fix history & reverse-geocoded addresses | `id` | `patient_id -> patients.id`, `latitude`, `longitude`, `accuracy`, `address` |
| 15 | `doctor_availability` | Daily schedule hours, slot duration & max workload | `id` | `doctor_id -> doctors.id`, `available_date`, `start_time`, `end_time`, `status`, `consultation_minutes`, `max_patients` |
| 16 | `doctor_breaks` | Break/lunch windows linked to daily availability | `id` | `doctor_id -> doctors.id`, `availability_id -> doctor_availability.id`, `start_time`, `end_time`, `label` |
| 17 | `doctor_holidays` | Specific closed holiday dates per doctor/hospital | `id` | `doctor_id -> doctors.id`, `hospital_id -> hospitals.id`, `holiday_date`, `title` |
| 18 | `doctor_leaves` | Multi-day leave ranges per doctor | `id` | `doctor_id -> doctors.id`, `start_date`, `end_date`, `reason`, `status` |
| 19 | `doctor_status_history` | Audit log of live doctor availability transitions | `id` | `doctor_id -> doctors.id`, `status`, `reason`, `recorded_at` |
| 20 | `doctor_session_logs` | Doctor login & security activity trail | `id` | `doctor_id -> doctors.id`, `user_id -> users.id`, `event`, `client_info` |
| 21 | `appointment_slots` | Atomic bookable time slots (`booked_count < capacity`) | `id` | `doctor_id -> doctors.id`, `hospital_id -> hospitals.id`, `availability_id -> doctor_availability.id`, `held_by_patient_id -> patients.id` |
| 22 | `appointments` | Master appointment record across all 4 portals | `id` | `appointment_code`, `patient_id -> patients.id`, `hospital_id -> hospitals.id`, `doctor_id -> doctors.id`, `slot_id -> appointment_slots.id`, `department_id -> departments.id`, `status`, `booking_source`, `prescription`, `diagnosis` |
| 23 | `appointment_history` | Immutable status, clinical note & Rx change log | `id` | `appointment_id -> appointments.id`, `status`, `prescription`, `diagnosis`, `changed_by_user_id` |
| 24 | `appointment_queue` | Live queue token (`T-101`), position & wait cache | `id` | `appointment_id -> appointments.id`, `token`, `queue_position`, `estimated_wait_minutes`, `queue_status` |
| 25 | `urgent_appointment_requests` | Receptionist-submitted urgent requests awaiting doctor review | `id` | `patient_id -> patients.id`, `hospital_id -> hospitals.id`, `doctor_id -> doctors.id`, `requested_slot_id -> appointment_slots.id`, `assigned_appointment_id -> appointments.id`, `requested_by_receptionist_id -> receptionists.id`, `reviewed_by_doctor_id -> doctors.id` |
| 26 | `queue_events` | Persisted event stream entries backing SSE updates | `id` | `doctor_id -> doctors.id`, `hospital_id -> hospitals.id`, `appointment_id -> appointments.id`, `event_type` |
| 27 | `waiting_time_predictions` | Per-appointment predicted wait, CI bounds & model type | `id` | `appointment_id -> appointments.id`, `doctor_id -> doctors.id`, `hospital_id -> hospitals.id`, `predicted_wait_minutes`, `model_type` |
| 28 | `waiting_time_actuals` | Observed wait/duration paired against predictions | `id` | `appointment_id -> appointments.id`, `doctor_id -> doctors.id`, `prediction_id -> waiting_time_predictions.id`, `actual_wait_minutes`, `prediction_error` |
| 29 | `ml_model_registry` | Saved waiting-time model benchmarks (LR, RF, GBR, LSTM, GRU) | `id` | `model_name`, `model_type`, `version`, `mae`, `rmse`, `r2`, `artifact_path`, `is_active` |
| 30 | `patient_clinical_records` | Vitals, lab reports, allergies, imaging & converted Rx | `id` | `patient_id -> patients.id`, `doctor_id -> doctors.id`, `appointment_id -> appointments.id`, `record_type`, `data_json` |
| 31 | `emergency_cases` | Patient SOS emergency cases, triage & GPS location | `id` | `patient_id -> patients.id`, `hospital_id -> hospitals.id`, `department_id -> departments.id`, `assigned_doctor_id -> doctors.id`, `case_id`, `arrival_status`, `priority` |
| 32 | `emergency_status_history` | Timestamped audit trail of emergency state changes | `id` | `emergency_case_id -> emergency_cases.id`, `changed_by_user_id -> users.id`, `status`, `previous_status` |
| 33 | `emergency_notification_logs` | Dispatch & escalation log per role for SOS alerts | `id` | `emergency_case_id -> emergency_cases.id`, `recipient_user_id -> users.id`, `channel`, `escalated` |
| 34 | `hospital_feedback` | Post-consultation doctor & hospital ratings + lexicon polarity | `id` | `hospital_id -> hospitals.id`, `rating`, `doctor_id`, `appointment_id`, `sentiment`, `sentiment_score` |
| 35 | `help_requests` | Patient assistance desk queries & AI/staff replies | `id` | `patient_id -> patients.id`, `category`, `topic`, `status`, `ai_summary`, `staff_response` |
| 36 | `complaint_records` | Platform support tickets across patients/doctors/hospitals | `id` | `user_id -> users.id`, `hospital_id -> hospitals.id`, `appointment_id -> appointments.id`, `status`, `priority` |
| 37 | `notifications` | Cross-portal in-app user notification inbox | `id` | `user_id -> users.id`, `title`, `category`, `priority`, `is_read` |
| 38 | `notification_announcements` | Admin broadcast campaigns & delivery counters | `id` | `target_hospital_id -> hospitals.id`, `created_by_admin_id -> admins.id`, `target_scope`, `delivered_count` |
| 39 | `llm_interactions` | Audit log of LLM prompts, grounded facts & token usage | `id` | `user_id -> users.id`, `appointment_id -> appointments.id`, `request_type`, `latency_ms` |
| 40 | `admin_audit_logs` | Administrative governance & sensitive-access log | `id` | `admin_id -> admins.id`, `action`, `entity_type`, `module`, `action_status` |
| 41 | `receptionist_session_logs` | Front-desk check-in & booking action history | `id` | `receptionist_id -> receptionists.id`, `user_id -> users.id`, `hospital_id -> hospitals.id`, `action` |
| 42 | `system_settings` | Key/JSON platform configuration store | `id` | `updated_by_admin_id -> admins.id`, `key`, `category`, `value_json` |
