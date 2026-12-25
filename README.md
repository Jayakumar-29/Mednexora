# MedNexora – An AI-Driven Multi-Hospital Patient Assistance System

**MedNexora** is a patient-centered hospital assistance platform. The final system is architected to include hospital discovery, appointment queues, waiting-time prediction, digital prescriptions, medical records, clinical feedback, AI assistance, and 24/7 emergency support.

This repository contains the **Initial Foundation Phase**, establishing a clean, modular, and scalable full-stack architecture with role-based access control, location resolution, clinical symptom triage, emergency routing, and multi-hospital exploration.

---

## 1. Technology Stack

### Frontend
* **Framework**: Next.js 16 (App Router)
* **Language**: TypeScript
* **UI & Styling**: React 19, Tailwind CSS v4, Lucide React Icons
* **Design System**: Modern, accessible clinical aesthetic with medical teals, blues, glassmorphism, responsive cards, and emergency indicators

### Backend
* **Framework**: Python 3.13, FastAPI
* **Architecture**: Clean, modular REST APIs with dependency injection
* **ORM & Database**: SQLAlchemy 2.0 with PostgreSQL driver (`psycopg2-binary`) & automatic SQLite fallback for zero-setup local development
* **Validation**: Pydantic v2 & Pydantic-Settings
* **Authentication**: JWT tokens (HMAC-SHA256) & bcrypt password hashing
* **Intelligence Layer**: Modular `ProblemAnalyzer` symptom-to-specialty classification engine

---

## 2. Project Directory Structure

```text
Mednexora/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI application entry & CORS
│   │   ├── api/                     # REST API Routers
│   │   │   ├── auth.py              # Patient registration, login & JWT sessions
│   │   │   ├── patients.py          # Patient profile management
│   │   │   ├── doctors.py           # Doctor credentials & dashboard metrics
│   │   │   ├── admins.py            # Admin console & platform stats
│   │   │   ├── hospitals.py         # Hospital directory, nearby query, AI search
│   │   │   ├── location.py          # Patient coordinates & manual location sync
│   │   │   └── deps.py              # JWT authentication & role-based guards
│   │   │
│   │   ├── models/                  # SQLAlchemy Relational Models
│   │   │   ├── user.py              # User, Patient, Doctor, Admin models
│   │   │   ├── hospital.py          # Hospital & Department models
│   │   │   └── otp.py               # OtpVerification model
│   │   │
│   │   ├── schemas/                 # Pydantic Request/Response contracts
│   │   │   ├── auth.py              # Auth & OTP schemas
│   │   │   ├── user.py              # Profiles schemas
│   │   │   ├── hospital.py          # Hospital & search response schemas
│   │   │   └── location.py          # Location update schemas
│   │   │
│   │   ├── services/                # Business logic layer
│   │   │   ├── auth_service.py      # Registration & authentication
│   │   │   ├── otp_service.py       # Pluggable OTP engine (Dev/Twilio/AWS SNS)
│   │   │   └── hospital_service.py  # Haversine distance & specialty filtering
│   │   │
│   │   ├── database/                # Database engine & migrations
│   │   │   ├── session.py           # Postgres / SQLite fallback engine
│   │   │   └── init_db.py           # Schema initialization & seed data
│   │   │
│   │   ├── core/                    # Core configuration & security
│   │   │   ├── config.py            # Environment configuration
│   │   │   └── security.py          # Bcrypt hashing & PyJWT tokens
│   │   │
│   │   └── ai/                      # Clinical NLP & intelligence
│   │       └── problem_analyzer.py  # Symptom triage & category classification
│   │
│   ├── requirements.txt             # Python dependencies
│   ├── .env.example                 # Backend environment template
│   └── .env                         # Active backend environment
│
├── frontend/
│   ├── app/
│   │   ├── page.tsx                 # Landing page & unified login gateway
│   │   ├── login/page.tsx           # Dedicated login page with emergency section
│   │   ├── register/page.tsx        # Patient registration page
│   │   ├── emergency/page.tsx       # 24/7 emergency response & hospital routing
│   │   ├── patient/page.tsx         # Patient dashboard & AI symptom search
│   │   ├── doctor/page.tsx          # Doctor portal placeholder
│   │   └── admin/page.tsx           # Admin dashboard placeholder
│   │
│   ├── components/                  # Reusable UI components
│   │   ├── Navbar.tsx               # Header with logo, role badge & location
│   │   ├── HospitalCard.tsx         # Hospital card with details modal
│   │   ├── LocationPermission.tsx   # Geolocation & manual fallback dialog
│   │   ├── LoginForm.tsx            # Multi-role login with quick test autofill
│   │   ├── RegisterForm.tsx         # Direct patient registration form
│   │   └── EmergencyButton.tsx      # Emergency CTA banner & button
│   │
│   ├── services/
│   │   └── api.ts                   # Strongly typed fetch client
│   ├── types/
│   │   └── index.ts                 # TypeScript interfaces
│   ├── lib/
│   │   └── auth.ts                  # Client-side session & token manager
│   ├── .env.example                 # Frontend environment template
│   └── .env.local                   # Active frontend environment
│
└── README.md
```

---

## 3. Database Schema

The database schema is strictly normalized and supports future modules (appointments, digital prescriptions, medical records, waiting times) without altering the core authentication layer:

* **`users`**: `id`, `username`, `password_hash`, `role` (`patient` | `doctor` | `admin`), `mobile_number`, `is_active`, `created_at`, `updated_at`
* **`patients`**: `id`, `user_id` (FK: `users.id`), `full_name`, `date_of_birth`, `gender`, `location`, `latitude`, `longitude`, `created_at`
* **`doctors`**: `id`, `user_id` (FK: `users.id`), `doctor_id` (e.g. `DOC1001`), `full_name`, `specialization`, `hospital_id` (FK: `hospitals.id`), `created_at`
* **`admins`**: `id`, `user_id` (FK: `users.id`), `created_at`
* **`hospitals`**: `id`, `name`, `address`, `city`, `latitude`, `longitude`, `phone`, `emergency_phone`, `emergency_available`, `rating`, `image_url`, `total_beds`, `created_at`
* **`departments`**: `id`, `hospital_id` (FK: `hospitals.id`), `name`, `description`
* **`otp_verifications`**: `id`, `mobile_number`, `otp_hash`, `expires_at`, `verified`, `created_at`

---

## 4. Key Workflows Implemented

### A. Patient Registration
1. User enters **Username**, **Full Name**, **Mobile Number**, **Password**, and **Confirm Password**.
2. User clicks **Complete Registration**. The backend validates unique credentials, encrypts the password with salted bcrypt, and provisions the user record.
3. The user is immediately issued a JWT session token and routed to patient onboarding/location setup.

### B. Role-Based Login
* Unified login page supporting **Patient**, **Doctor**, and **Administrator** logins.
* Role-specific credentials validation:
  * Patients use username or mobile number.
  * Doctors use their assigned **Doctor ID** (e.g. `DOC1001`) or username.
  * Administrators use administrator credentials.
* Includes 1-click test credential fill buttons for fast testing.

### C. 24/7 Emergency Assistance (No Login Required)
* A dedicated Emergency banner on the login page routes directly to `/emergency`.
* Automatically attempts browser GPS detection or provides manual region selection.
* Displays national emergency dialers (**108 Ambulance**, **112 National Helpline**).
* Lists verified 24/7 trauma hospitals sorted by proximity, with direct phone dial buttons and GPS navigation links.

### D. Location Permission & Setup Flow
* Following patient sign-in, if location is unset, the user enters the Location Setup screen.
* Supports **Allow Location** (Browser Geolocation API) with graceful fallback to **Enter Location Manually** with preset metro hubs (Coimbatore, Chennai, Bengaluru, Kochi, Madurai) or custom address entry.
* Coordinates are saved to the patient profile and used for Haversine distance calculations.

### E. AI-Driven Symptom & Hospital Search
* Patient enters natural language symptoms (e.g., *"severe chest pain and palpitations"*, *"fever and stomach pain"*, *"skin rash"*).
* The backend `ProblemAnalyzer` classifies the query into a clinical domain (Cardiology, Gastroenterology, Dermatology, Orthopedics, Pediatrics, etc.) and provides a confidence score and explanation.
* Hospitals with matching specialized departments are ranked by relevance and proximity.
* Interactive **HospitalCard** allows users to click **VIEW DETAILS** to inspect facilities, bed capacity, rating, and department rosters.

### F. Appointment Management
* Hospital detail pages at `/patient/hospitals/[hospitalId]` list only database-backed doctors relevant to the selected department.
* Doctor availability and slot capacity are stored in the database. Booking validates the slot server-side before an appointment is created.
* Confirmed appointments receive a unique `MED-...` ID and a digital queue token. Cancellation retains history and releases the slot.
* The appointment recommendation service is a deterministic development fallback (earliest available slot with the shortest projected queue), intentionally designed to be replaced by a trained model later.
* Patient dashboard now includes appointment history filters and structured customer-care/help requests.

### Appointment API Additions
* `GET /api/hospitals/{hospital_id}/doctors?department=`
* `GET /api/doctors/{doctor_id}/availability`
* `GET /api/doctors/{doctor_id}/slots/{date}`
* `POST /api/ai/appointment/recommend`
* `POST /api/appointments`
* `GET /api/appointments/my`
* `PUT /api/appointments/{appointment_id}/reschedule`
* `PUT /api/appointments/{appointment_id}/cancel`
* `GET /api/help/topics`, `POST /api/help/request`

---

## 5. Test Accounts (Seed Data)

The system automatically initializes and seeds the database on first run:

| Role | Username / ID | Password | Notes |
|---|---|---|---|
| **Patient** | `patient_demo` | `PatientPassword123!` | Test patient with preset location in Coimbatore |
| **Doctor** | `DOC1001` or `dr.sharma` | `DoctorPassword123!` | Dr. Rajesh Sharma (Cardiology, KMCH) |
| **Doctor** | `DOC1002` or `dr.anita` | `DoctorPassword123!` | Dr. Anita Menon (General Medicine, PSG) |
| **Doctor** | `DOC1003` or `dr.kumar` | `DoctorPassword123!` | Dr. Suresh Kumar (Orthopedics, GKNM) |
| **Admin** | `admin` | `AdminPassword123!` | Administrator with system statistics access |

---

## 6. How to Run Locally

### Prerequisites
* **Python**: 3.10+ (tested on Python 3.13)
* **Node.js**: 18+ (tested on Node.js v24)
* **PostgreSQL**: (Optional for local testing; application automatically uses SQLite fallback if PostgreSQL is not running)

### Backend Setup
1. Open a terminal in the `backend/` directory:
   ```bash
   cd backend
   ```

2. Create and activate a virtual environment, then install dependencies:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Start the API (SQLite is used automatically when PostgreSQL is unavailable):
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```

### Frontend Setup

From `frontend/`, install packages and run the Next.js app:

```powershell
npm install
npm run dev
```

If Node.js is not installed system-wide, this workspace includes a portable runtime at `.node-runtime/node-v22.14.0-win-x64`. From `frontend/`, use:

```powershell
$env:PATH = "$PWD\..\.node-runtime\node-v22.14.0-win-x64;$env:PATH"
& ..\.node-runtime\node-v22.14.0-win-x64\npm.cmd run dev
```

Set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api` in `frontend/.env.local` when running locally.
2. Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Configure `.env` (a ready-to-run `.env` is created automatically):
   ```env
   PROJECT_NAME="MedNexora"
   SECRET_KEY="mednexora_super_secret_jwt_key_development_change_in_production_2025"
   DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/mednexora_db"
   ALLOW_SQLITE_FALLBACK=True
   FALLBACK_SQLITE_URL="sqlite:///./mednexora_dev.db"
   ```
5. Initialize the database and seed records:
   ```bash
   python -m app.database.init_db
   ```
6. Start the FastAPI development server:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   * Swagger Interactive API Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
   * Health Check: [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)

### Frontend Setup
1. Open a separate terminal in the `frontend/` directory:
   ```bash
   cd frontend
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Ensure `.env.local` is present:
   ```env
   NEXT_PUBLIC_API_URL="http://127.0.0.1:8000/api"
   ```
4. Start the Next.js development server:
   ```bash
   npm run dev
   ```
5. Open your browser and navigate to:
   **[http://localhost:3000](http://localhost:3000)**

---

## 7. REST API Endpoints Overview

| Method | Endpoint | Description | Role / Access |
|---|---|---|---|
| `POST` | `/api/auth/register` | Register new patient account | Public |
| `POST` | `/api/auth/login` | Unified authentication for all roles | Public |
| `POST` | `/api/auth/logout` | Session invalidation confirmation | Public |
| `GET` | `/api/auth/me` | Fetch active user credentials | Authenticated |
| `GET` | `/api/patients/me` | Fetch patient profile & location | Patient |
| `PUT` | `/api/patients/me` | Update patient profile details | Patient |
| `POST` | `/api/location` | Update patient coordinates & city | Patient |
| `GET` | `/api/location/nearby-hospitals` | Discover hospitals by distance | Authenticated |
| `GET` | `/api/hospitals` | Retrieve registered hospital directory | Public |
| `GET` | `/api/hospitals/{id}` | Detailed hospital view & departments | Public |
| `GET` | `/api/hospitals/nearby` | Filter emergency hospitals by radius | Public |
| `POST` | `/api/hospitals/search` | AI-driven symptom analysis & search | Public |
| `GET` | `/api/doctors/me` | Retrieve doctor profile & affiliation | Doctor |
| `GET` | `/api/doctors/dashboard` | Doctor queue & clinical duty status | Doctor |
| `GET` | `/api/admin/dashboard` | System health & registered entity stats | Admin |

---

## 8. Next Phase Roadmap (Phase 2+)

* [ ] **Doctor Appointment Booking**: Slot selection, confirmation, and reminder triggers.
* [ ] **Waiting-Time Prediction**: ML regression models based on real-time department check-ins.
* [ ] **Digital Prescriptions & OCR**: Upload prescriptions for medicine extraction and inventory matching.
* [ ] **Live Telemetry & Ambulances**: Real-time hospital bed status and transit tracking.
* [ ] **Advanced Transformer Clinical Classifier**: Plug HuggingFace / MedLM models directly into the `ProblemAnalyzer` interface.
