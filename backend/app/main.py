import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.admins import router as admin_router
from app.api.admin_portal import router as admin_portal_router
from app.api.auth import router as auth_router
from app.api.doctors import router as doctor_router
from app.api.doctor_portal import router as doctor_portal_router
from app.api.hospitals import router as hospital_router
from app.api.location import router as location_router
from app.api.patients import router as patient_router
from app.api.appointments import router as appointment_router
from app.api.emergency import router as emergency_router
from app.api.help import router as help_router
from app.api.ai import router as ai_router
from app.api.receptionist_portal import router as receptionist_portal_router
from app.api.payments import router as payments_router
from app.api.reports import router as reports_router
from app.api.patient_assistant import router as patient_assistant_router
from app.core.config import settings
from app.database.init_db import init_db

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("mednexora")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize DB tables and seed data
    logger.info("Initializing MedNexora Database and seed data...")
    init_db()
    try:
        from app.ai.clinical_engine import ClinicalIntelligenceEngine
        from app.ai.nexoralens_trocr import NexoraLensTrOCREngine
        from app.ai.prescription_engine import DigitalPrescriptionEngine

        ClinicalIntelligenceEngine.initialize()
        DigitalPrescriptionEngine.initialize()
        NexoraLensTrOCREngine.initialize()
        logger.info("Clinical, Prescription & NexoraLens TrOCR Engines pre-warmed for fast inference.")
    except Exception as exc:
        logger.warning("AI engine pre-warm skipped: %s", exc)
    if settings.GOOGLE_MAPS_API_KEY:
        logger.info("Google Places live hospital discovery is configured.")
    else:
        logger.warning("GOOGLE_MAPS_API_KEY is not configured. Google live hospital discovery is disabled; the labelled public-directory fallback may be used.")
    logger.info("MedNexora Core Engine started successfully.")
    yield
    # Shutdown
    logger.info("MedNexora Core Engine shutting down.")


app = FastAPI(
    title="MedNexora API – AI-Driven Multi-Hospital Patient Assistance System",
    description="Backend REST API providing authentication, role management, hospital directory, location resolution, and clinical symptom intelligence.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS configuration
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
    "http://localhost:3002",
    "http://127.0.0.1:3002",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]
for o in settings.BACKEND_CORS_ORIGINS:
    if o not in origins:
        origins.append(o)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^https://[a-zA-Z0-9-]+\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

# Register API Routers
app.include_router(auth_router, prefix="/api")
app.include_router(patient_router, prefix="/api")
app.include_router(doctor_router, prefix="/api")
app.include_router(doctor_portal_router, prefix="/api")
app.include_router(receptionist_portal_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(admin_portal_router, prefix="/api")
app.include_router(hospital_router, prefix="/api")
app.include_router(location_router, prefix="/api")
app.include_router(appointment_router, prefix="/api")
app.include_router(emergency_router, prefix="/api")
app.include_router(help_router, prefix="/api")
app.include_router(ai_router, prefix="/api")
app.include_router(payments_router, prefix="/api")
app.include_router(reports_router, prefix="/api")
app.include_router(patient_assistant_router, prefix="/api")


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "message": str(exc.detail)},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors(), "message": "Request validation error."},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.exception(f"Unhandled server error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred.", "message": str(exc)},
    )


@app.get("/")
def root():
    return {
        "system": "MedNexora – AI-Driven Multi-Hospital Patient Assistance System",
        "status": "operational",
        "version": "1.0.0",
        "documentation": "/docs"
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "MedNexora Core Backend",
        "environment": "development"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
