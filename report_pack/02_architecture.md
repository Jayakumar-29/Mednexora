# 02 – Architecture & Tech Stack (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

## 1. Verified Technology Stack (With Installed Versions)

### Frontend (`frontend/package.json`)
- **Runtime / Framework**: Next.js `16.3.8` (App Router, `frontend/app/`)
- **Language / Compiler**: TypeScript `^5` (`npx tsc --noEmit` exits `0`)
- **UI Library**: React `19.2.8`, `react-dom` `19.2.8`
- **Styling & Icons**: Tailwind CSS `^4` (`@tailwindcss/postcss`), `lucide-react` `^1.52.0`
- **Multi-Portal Gateway**: Node.js `v22.14.0` HTTP reverse proxy (`multi-portal-server.mjs`) exposing:
  - Port `3000`: Patient Portal (`/`, `/patient`)
  - Port `3001`: Doctor Portal (`/doctor/login` -> `/doctor`)
  - Port `3002`: Admin Portal (`/admin/login` -> `/admin`)
  - Port `3003`: Receptionist Portal (`/receptionist/login` -> `/receptionist`)

### Backend & Database (`backend/.venv` pip inspection)
- **Web Framework**: FastAPI `0.142.2`, Uvicorn `0.54.0`
- **Validation & Config**: Pydantic `2.13.5`, `pydantic-settings` `2.15.0`
- **ORM & Database Drivers**: SQLAlchemy `2.1.3`, `psycopg2-binary` `2.9.13`
- **Active Local Database**: SQLite (`backend/mednexora_dev.db`, `42` tables) via `ALLOW_SQLITE_FALLBACK=True` (`PostgreSQL` driver configured in `config.py`, fallback engaged because no local PostgreSQL service runs on `localhost:5432`)
- **Security**: `bcrypt` `5.0.0`, `PyJWT` `2.15.1` (`HS256`, 24-hour token lifetime)

### AI / ML / OCR Libraries (`backend/.venv` pip inspection)
- **ML & Numerics**: `scikit-learn` `1.9.1`, `numpy` `2.5.4`, `pandas` `3.0.6`, `joblib`
- **NLP / Embeddings**: `sentence-transformers` `6.3.0` (`paraphrase-multilingual-MiniLM-L12-v2`, 384-d), `transformers` `5.27.1`
- **Deep Learning**: PyTorch `torch` `2.14.1+cpu` (used for offline LSTM/GRU benchmarks in `dl_models.py`; live wait inference uses Gradient Boosting)
- **OCR / Vision / LLM**: OpenAI API (`gpt-4o-mini` via `httpx`), Windows WinRT OCR (`Windows.Media.Ocr.OcrEngine` invoked via PowerShell for NexoraLens fallback)

---

## 2. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Browser Client Layer"]
        P["Patient Portal (localhost:3000)"]
        D["Doctor Portal (localhost:3001 -> :3000/doctor)"]
        A["Admin Portal (localhost:3002 -> :3000/admin)"]
        R["Receptionist Portal (localhost:3003 -> :3000/receptionist)"]
    end

    Proxy["Node Multi-Portal Proxy (multi-portal-server.mjs)"]

    subgraph API["FastAPI Backend (localhost:8000, 179 Paths)"]
        Auth["Auth & RBAC (/api/auth, deps.py)"]
        CoreAPI["Portal & Domain Routers (patient, doctor_portal, admin_portal, receptionist_portal, hospitals, appointments, emergency)"]
        AIAPI["AI Router (/api/ai, /api/help)"]
        SSE["SSE Queue Event Bus (event_processor.py)"]
    end

    subgraph AI["AI & Scheduling Engine Layer"]
        Triage["ClinicalIntelligenceEngine (Red-Flag + MiniLM + LogReg)"]
        WaitML["HybridWaitingTimeEngine (GBR Live + Schedule Baseline Fallback)"]
        SlotAlloc["Shared Atomic Slot Allocator (slot_allocator.py)"]
        RxML["DigitalPrescriptionEngine + NexoraLens WinRT/Vision"]
    end

    subgraph Data["Persistence & External Services"]
        DB[("SQLite DB mednexora_dev.db (42 Tables)")]
        OSM["OpenStreetMap Nominatim / Overpass"]
        OAI["OpenAI API (gpt-4o-mini) & GTranslate Endpoint"]
        Twilio["Twilio SMS (Optional, mock by default)"]
    end

    P --> CoreAPI
    D --> Proxy --> CoreAPI
    A --> Proxy --> CoreAPI
    R --> Proxy --> CoreAPI
    CoreAPI --> Auth
    CoreAPI --> SlotAlloc --> DB
    CoreAPI --> SSE --> P
    AIAPI --> Triage
    AIAPI --> WaitML --> DB
    AIAPI --> RxML
    CoreAPI --> OSM
    AIAPI --> OAI
    Auth --> Twilio
    CoreAPI --> DB
```

---

## 3. Use Case Diagram

```mermaid
flowchart LR
    Patient(["Patient"])
    Doctor(["Doctor"])
    Receptionist(["Receptionist"])
    Admin(["Administrator"])

    Patient --> UC1["Describe Symptoms & View Specialty / Red-Flag Alert"]
    Patient --> UC2["Discover Hospitals via GPS or Manual City"]
    Patient --> UC3["Book / Cancel / Reschedule Slot & Track Live Queue"]
    Patient --> UC4["Trigger SOS Emergency Request (112 Notice)"]
    Patient --> UC5["Scan Paper Rx (NexoraLens) & Submit Post-Visit Feedback"]

    Doctor --> UC6["Review Queue, Accept/Reject & Run Consultation"]
    Doctor --> UC7["Author Digital e-Rx & Query Clinical AI Assistant"]
    Doctor --> UC8["Manage Schedule, Breaks, Holidays & Emergency Triage"]

    Receptionist --> UC9["Register Walk-In / Offline Patient & Issue Token"]
    Receptionist --> UC10["Submit Urgent Approval Request & Coordinate Emergency Arrival"]

    Admin --> UC11["Verify Hospitals / Doctors & Manage Directory"]
    Admin --> UC12["Monitor GBR Wait Metrics, Complaints & Audit Logs"]
```

---

## 4. End-to-End Data Flow Diagram

```mermaid
flowchart LR
    Input["User Action / Query / Image / GPS"] --> AuthCheck["JWT & Role Guard (deps.py)"]
    AuthCheck --> TriageFlow["Pre-Classifier Red-Flag + Crisis Screen -> MiniLM Embedding -> LogReg"]
    TriageFlow --> HospitalMatch["Haversine Distance + Clinical Match Score -> Ranked Hospitals"]
    HospitalMatch --> AtomicSlot["Atomic SQL UPDATE booked_count < capacity"]
    AtomicSlot --> WaitForecast["FeatureEngineeringService (17 operational features) -> GBR Predictor"]
    WaitForecast --> QueueBus["QueueEventBus + Notification Table"]
    QueueBus --> Portals["Patient TimeTrix UI / Doctor Dashboard / Receptionist Queue"]
```

---

## 5. Atomic Booking / Cancel / Reschedule Sequence Diagram

```mermaid
sequenceDiagram
    participant U as Client (Patient / Receptionist / Doctor)
    participant API as FastAPI Route (appointments / receptionist / doctor_portal)
    participant Alloc as slot_allocator.py
    participant DB as SQLite / PostgreSQL (appointment_slots, appointments)
    participant ML as HybridWaitingTimeEngine (GBR)
    participant Bus as QueueEventBus & Notifications

    U->>API: POST /book (or PUT /cancel, /reschedule)
    API->>Alloc: reserve_slot_and_book_atomically (or cancel/reschedule)
    Alloc->>DB: BEGIN TRANSACTION
    Alloc->>DB: UPDATE appointment_slots SET booked_count = booked_count + 1 WHERE id=:id AND booked_count < capacity AND status='AVAILABLE'
    alt rowcount == 0
        Alloc-->>API: Reject ("Slot just filled / unavailable")
        API-->>U: 409 Conflict / ValueError
    else rowcount == 1
        Alloc->>DB: INSERT/UPDATE appointments + appointment_queue + appointment_history
        Alloc->>ML: Predict wait_minutes & avg_time using 17 queue features
        ML-->>Alloc: GBR wait estimate (fallback: baseline_estimator)
        Alloc->>DB: Persist waiting_time_predictions & notifications
        Alloc->>DB: COMMIT
        Alloc->>Bus: Emit SSE event to subscribed portals
        API-->>U: 200 OK (Appointment + Token + Wait Estimate)
    end
```

---

## 6. Emergency SOS Workflow Diagram

```mermaid
sequenceDiagram
    participant P as Patient Portal (/emergency)
    participant API as Emergency API (/api/emergency)
    participant DB as emergency_cases & history
    participant D as Doctor Portal (Emergency Desk)
    participant R as Receptionist Portal (Coordination)
    participant ML as WaitingTimeEngine (GBR)

    P->>API: POST /api/emergency/requests (category, GPS, hospital_id, symptoms)
    Note over P,API: Shows prominent India 112 & no-ambulance disclaimer; NEVER auto-accepts
    API->>DB: Save EmergencyCase (REQUESTED) + Notification(s) to hospital doctors & receptionists
    API-->>P: Emergency ID + Status = REQUESTED
    R->>API: Coordinate arrival (non-clinical reception note; cannot accept/triage)
    D->>API: POST /api/doctors/portal/emergencies/{id}/action (ACKNOWLEDGE / ACCEPT / ASSESSMENT)
    API->>DB: Update status history (ACKNOWLEDGED -> UNDER_ASSESSMENT -> ACCEPTED -> IN_TREATMENT)
    API->>ML: Recalculate affected doctor queue waiting times (emergency_cases_ahead incremented)
    ML-->>DB: Save updated waiting_time_predictions & notify delayed routine patients
    D->>API: Update status (STABILIZED / TRANSFERRED / COMPLETED)
```
