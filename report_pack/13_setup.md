# 13 – Setup & Execution Guide (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

## 1. Prerequisites
- Python `3.13` (virtual environment inside `backend/.venv`)
- Node.js `v22.x` & `npm`
- Windows 10/11 (needed if exercising local NexoraLens WinRT OCR fallback)

## 2. Backend Setup (Port `8000`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install scikit-learn torch transformers sentence-transformers numpy pandas joblib openpyxl
Copy-Item .env.example .env
# Optional: set OPENAI_API_KEY, GOOGLE_MAPS_API_KEY, or DATABASE_URL in .env
```

Start the FastAPI backend (initializes all 42 SQLite tables in `mednexora_dev.db`, seeds 143 hospitals, doctors, receptionists, demo accounts, and loads ML models on first boot):
```powershell
.\.venv\Scripts\python.exe run_server.py
```
- API root / health: `http://127.0.0.1:8000/api/health`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`

## 3. Frontend & Multi-Portal Proxy Setup (Ports `3000–3003`)
```powershell
cd frontend
npm install
# Create .env.local with NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api if custom backend port needed
npx tsc --noEmit
npm run dev
```
In a third terminal at the repository root, start the multi-portal reverse proxy (`multi-portal-server.mjs`):
```powershell
node multi-portal-server.mjs
```

### Portal URLs
- **Patient Portal**: `http://localhost:3000` (`/patient`, `/emergency`)
- **Doctor Portal**: `http://localhost:3001` (routes `/` -> `/doctor/login` -> `/doctor/dashboard`)
- **Admin Portal**: `http://localhost:3002` (routes `/` -> `/admin/login` -> `/admin/dashboard`)
- **Receptionist Portal**: `http://localhost:3003` (routes `/` -> `/receptionist/login` -> `/receptionist/dashboard`)

## 4. Seeded Demo Accounts (`backend/app/database/init_db.py`)
*(Strictly demo development credentials seeded by `init_db.py`; never reuse in production)*

| Role | Username | Password | Scope / Notes |
|---|---|---|---|
| **Patient** | `patient_demo` *(also `priya_raman`, `anand_kumar`)* | `PatientPassword123!` | Coimbatore Patient Portal demo |
| **Doctor** | `dr.rajesh` *(Cardiology)*, `dr.anita` *(Dermatology)*, `dr.kumar`, `dr.priya`, `dr.siddharth`, `dr.lakshmi` | `DoctorPassword123!` | KMCH / PSG / Ganga / Royal Care / GKNM / SRK |
| **Receptionist** | `rec_kmch_1`, `rec_kmch_2`, `rec_psg_1`, `rec_gknm_1` | `ReceptionPassword123!` | Counter front-desk per assigned hospital |
| **Super Admin** | `admin` | `AdminPassword123!` | Platform-wide `SUPER_ADMIN` governance |

## 5. Verification Commands
```powershell
# Backend tests (34 unittest tests)
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Frontend type check
cd ..\frontend
npx tsc --noEmit
```
