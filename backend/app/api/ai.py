"""
MedNexora AI Services API Router.
Exposes LLM patient assistance, dynamic waiting time explainers,
and ML/DL model training, evaluation, and monitoring telemetry.
"""
from typing import Dict, Any, Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database.session import get_db
from app.api.deps import get_current_user, get_optional_patient
from app.models.user import Patient, User, UserRole
from app.models.appointment import MLModelRegistry, WaitingTimeActual, LLMInteraction
from app.llm.service import LLMPatientService
from app.llm.schemas import (
    PatientIntentResponse, WaitingTimeExplanationRequest, WaitingTimeExplanationResponse
)
from app.ai.clinical_engine import ClinicalIntelligenceEngine
from app.ai.prescription_engine import DigitalPrescriptionEngine
from app.ai.waiting_time.ml_models import MLModelManager
from app.ai.waiting_time.dl_models import DLModelManager
from app.database.hospital_clinical_assignment import assign_health_issues_to_all_hospitals
from app.core.config import settings
from app.services.ai_search_service import AISearchService
from app.services.hospital_ai_assistant import HospitalAIAssistant
from app.services.indian_languages import (
    INDIAN_LANGUAGES,
    batch_translate_ui_texts,
    resolve_language,
)
from app.services.prescription_converter_service import PrescriptionConverterService

router = APIRouter(prefix="/ai", tags=["AI Services"])


class AIChatRequest(BaseModel):
    message: str
    history: Optional[List[Dict[str, str]]] = None
    context: Optional[Dict[str, Any]] = None
    language: Optional[str] = None


class AIChatResponse(BaseModel):
    reply: str
    is_emergency: bool = False
    suggested_actions: List[str] = []
    detected_intent: str = "GENERAL_HELP"
    language: str = "en"
    language_name: str = "English"
    language_native: str = "English"
    provider: str = "mednexora_grounded_engine"
    openai_status: Optional[str] = None


class UITranslateRequest(BaseModel):
    target_language: str
    texts: List[str]


@router.get("/languages")
def list_supported_indian_languages():
    """Return all 29 supported Indian languages for patient guidance."""
    return {
        "total": len(INDIAN_LANGUAGES),
        "languages": INDIAN_LANGUAGES,
    }


@router.post("/translate-ui")
def translate_ui_strings(payload: UITranslateRequest):
    """Translate application UI strings accurately into any of the 29 Indian languages."""
    lang_meta = resolve_language(payload.target_language)
    translations, live_ok = batch_translate_ui_texts(
        texts=payload.texts[:250],
        lang_meta=lang_meta,
        api_key=settings.OPENAI_API_KEY or "",
        model=settings.OPENAI_MODEL,
    )
    return {
        "confirmed": True,
        "language": lang_meta["code"],
        "language_name": lang_meta["name"],
        "language_native": lang_meta["native_name"],
        "live_translated": live_ok,
        "translations": translations,
    }


@router.post("/chat", response_model=AIChatResponse)
def chat_with_ai_care_assistant(
    payload: AIChatRequest,
    patient: Optional[Patient] = Depends(get_optional_patient),
    db: Session = Depends(get_db)
):
    """
    Conversational ChatGPT + DB-Grounded Patient Care & Hospital Guidance Assistant.
    Answers every hospital, tablet, slot, queue wait-time, and medical symptom inquiry
    concisely across 29 languages of India with Key Points.
    """
    merged_context = dict(payload.context or {})
    if payload.language and not merged_context.get("language"):
        merged_context["language"] = payload.language
    return HospitalAIAssistant.chat(
        message=payload.message,
        db=db,
        patient=patient,
        history=payload.history,
        context=merged_context,
    )


class UnderstandRequest(BaseModel):
    message: str
    appointment_id: Optional[int] = None


class TrainModelsRequest(BaseModel):
    use_synthetic_data: bool = True
    epochs_dl: int = 25


@router.post("/understand-patient-request", response_model=PatientIntentResponse)
def understand_patient_request(
    payload: UnderstandRequest,
    db: Session = Depends(get_db)
):
    """
    Parses intent, urgency, and recommended actions from natural language messages.
    Includes clinical safety emergency interception and operational context grounding.
    """
    try:
        return LLMPatientService.understand_patient_request(
            db=db,
            message=payload.message,
            appointment_id=payload.appointment_id
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error understanding patient request: {str(e)}"
        )


@router.post("/explain-waiting-time", response_model=WaitingTimeExplanationResponse)
def explain_waiting_time(
    payload: WaitingTimeExplanationRequest,
    db: Session = Depends(get_db)
):
    """
    Grounded waiting-time explainer:
    Explains the waiting-time estimate using actual scheduling data without fabricating facts.
    """
    try:
        return LLMPatientService.explain_waiting_time(
            db=db,
            appointment_id=payload.appointment_id,
            user_question=payload.user_question
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error explaining waiting time: {str(e)}"
        )


@router.get("/prescription-ocr/metrics")
def get_prescription_ocr_metrics():
    """Returns real model architecture, 10-dataset inventory, and held-out CER/WER metrics for NexoraLens TrOCR."""
    from app.ai.nexoralens_trocr import NexoraLensTrOCREngine

    return NexoraLensTrOCREngine.get_model_info()


@router.get("/models/comparison")
def get_model_comparison(
    db: Session = Depends(get_db)
):
    """
    Retrieves comparative metrics (MAE, RMSE, R²) for all implemented models:
    Linear Regression (Baseline), Random Forest, Gradient Boosting, LSTM, and GRU.
    """
    # 1. Check ML Model Registry
    registry_records = db.query(MLModelRegistry).all()
    models_list = []

    if registry_records:
        for r in registry_records:
            models_list.append({
                "model_name": r.model_name,
                "model_type": r.model_type,
                "version": r.version,
                "mae": r.mae,
                "rmse": r.rmse,
                "r2": r.r2,
                "training_samples": r.training_samples,
                "is_active": r.is_active,
                "trained_at": r.trained_at.isoformat() if r.trained_at else None,
                "is_synthetic": True
            })
    else:
        # Run one-time training & benchmark to populate registry
        train_res = train_models(TrainModelsRequest(use_synthetic_data=True), db=db)
        return train_res

    # Real actuals evaluation stats
    actuals = db.query(WaitingTimeActual).all()
    actual_mae = None
    if actuals:
        valid_errors = [abs(a.prediction_error) for a in actuals if a.prediction_error is not None]
        if valid_errors:
            actual_mae = round(sum(valid_errors) / len(valid_errors), 2)

    return {
        "status": "success",
        "models": models_list,
        "live_actuals_evaluated": len(actuals),
        "live_actuals_mae": actual_mae,
        "disclaimer": "Metrics represent rigorous chronological holdout validation tests."
    }


@router.post("/models/train")
def train_models(
    payload: TrainModelsRequest,
    db: Session = Depends(get_db)
):
    """
    Trains and compares Linear Regression, Random Forest, Gradient Boosting,
    LSTM, and GRU sequence models on chronological holdout data.
    Persists evaluation metrics and model versions in the registry.
    """
    try:
        # 1. Train Tabular ML Models
        ml_eval = MLModelManager.train_and_evaluate_all(save_artifacts=True)

        # 2. Train DL Sequential Models
        dl_eval = DLModelManager.train_and_evaluate_dl(epochs=payload.epochs_dl, save_artifacts=True)

        # 3. Update DB MLModelRegistry
        all_results = {}
        all_results.update(ml_eval["results"])
        all_results.update(dl_eval["results"])

        db.query(MLModelRegistry).delete()
        for name, meta in all_results.items():
            record = MLModelRegistry(
                model_name=name,
                model_type=name,
                version=meta.get("version", "v1.0"),
                mae=meta["mae"],
                rmse=meta["rmse"],
                r2=meta["r2"],
                training_samples=meta["training_samples"],
                is_active=(name == ml_eval.get("best_model", "GRADIENT_BOOSTING")),
                artifact_path=meta.get("artifact_path"),
            )
            db.add(record)
        db.commit()

        return {
            "status": "success",
            "message": "All ML and DL models successfully trained on waiting_time, avg_time, and total_time with patient detail division.",
            "patient_division": ml_eval.get("patient_division"),
            "target_evaluations": ml_eval.get("target_evaluations"),
            "tabular_models": ml_eval["results"],
            "sequential_dl_models": dl_eval["results"],
            "best_tabular_model": ml_eval.get("best_model"),
            "best_mae": ml_eval.get("best_mae"),
            "is_synthetic_dataset": True,
            "evaluation_protocol": "Chronological holdout split (70% train / 15% validation / 15% test)"
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Model training pipeline error: {str(e)}"
        )


@router.get("/monitoring")
def get_ai_monitoring_telemetry(
    db: Session = Depends(get_db)
):
    """
    Provides real-time admin monitoring of AI predictions, error distributions,
    and LLM interactions.
    """
    models = db.query(MLModelRegistry).all()
    llm_count = db.query(LLMInteraction).count()
    actuals = db.query(WaitingTimeActual).order_by(WaitingTimeActual.created_at.desc()).limit(20).all()

    actuals_data = []
    for a in actuals:
        actuals_data.append({
            "appointment_id": a.appointment_id,
            "doctor_id": a.doctor_id,
            "scheduled_time": a.scheduled_time.isoformat() if a.scheduled_time else None,
            "actual_consultation_start": a.actual_consultation_start.isoformat() if a.actual_consultation_start else None,
            "actual_wait_minutes": a.actual_wait_minutes,
            "actual_consultation_duration": a.actual_consultation_duration,
            "prediction_error": a.prediction_error
        })

    return {
        "models_registered": len(models),
        "models": [{
            "model_name": m.model_name,
            "mae": m.mae,
            "rmse": m.rmse,
            "r2": m.r2,
            "samples": m.training_samples,
            "is_active": m.is_active
        } for m in models],
        "total_llm_queries": llm_count,
        "recent_actuals": actuals_data,
    }


class PrescriptionConvertRequest(BaseModel):
    image_data: Optional[str] = None
    file_name: Optional[str] = None
    text_content: Optional[str] = None
    patient_name: Optional[str] = None


@router.post("/convert-prescription")
def convert_prescription_paper_to_digital(
    payload: PrescriptionConvertRequest,
    db: Session = Depends(get_db)
):
    """
    AI-driven Paper-to-Digital Prescription Converter.
    Analyzes camera capture or uploaded prescription files to extract:
    - Attending physician, clinic, date, and diagnosis
    - Detailed medications list (dosage, frequency, duration)
    - Chronological 24-Hour Medication Schedule (in which time medicines has to be taken)
    - Audio voice guidance script
    """
    try:
        converted = PrescriptionConverterService.convert_prescription(
            image_data=payload.image_data,
            file_name=payload.file_name,
            text_content=payload.text_content,
            patient_name=payload.patient_name
        )
        return converted
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Prescription conversion error: {str(e)}"
        )


@router.get("/clinical/metrics")
def get_clinical_engine_metrics():
    """Returns trained 433-Health-Issue Clinical Engine metrics and architecture summary."""
    return {
        "status": "ready",
        "metrics": ClinicalIntelligenceEngine.get_metrics(),
    }


@router.post("/clinical/train")
def train_clinical_engine_and_assign_hospitals(
    rebuild_assignments: bool = True,
    db: Session = Depends(get_db),
):
    """
    Retrains the 433-Health-Issue ML Clinical Engine and assigns every health issue
    and treatment across every hospital in the database.
    """
    metrics = ClinicalIntelligenceEngine.train_and_save(force_retrain=True)
    assignment_summary = assign_health_issues_to_all_hospitals(db, force_rebuild=rebuild_assignments)
    return {
        "status": "success",
        "message": "Clinical Intelligence Engine trained on all 433 Health Issues and assigned across all hospitals.",
        "clinical_metrics": metrics,
        "hospital_assignment_summary": assignment_summary,
    }


@router.get("/clinical/issues")
def list_clinical_health_issues(
    q: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
):
    """Search or browse the 433 Excel Health Issues catalog."""
    issues = ClinicalIntelligenceEngine.get_all_health_issues()
    if category and category.upper() != "ALL":
        issues = [i for i in issues if i["category"].lower() == category.lower() or i["department_name"].lower() == category.lower()]
    if q and q.strip():
        ql = q.strip().lower()
        issues = [i for i in issues if ql in i["health_issue_lower"] or ql in i["common_symptoms"].lower() or ql in i["category"].lower()]
    return {
        "total": len(issues),
        "issues": issues[:limit],
    }


@router.get("/prescription/metrics")
def get_prescription_engine_metrics():
    """Returns trained 433-Issue Medicine Info & Safety Guide model metrics."""
    return {
        "status": "ready",
        "metrics": DigitalPrescriptionEngine.get_metrics(),
    }


@router.post("/prescription/train")
def train_prescription_engine():
    """Retrains the Digital Prescription ML model on all 433 Issues + Medicine Info records."""
    metrics = DigitalPrescriptionEngine.train_and_save(force_retrain=True)
    return {
        "status": "success",
        "message": "Trained Digital Prescription ML engine on all 433 Health Issues + Medicine Info records.",
        "metrics": metrics,
    }


@router.get("/prescription/assist")
def get_prescription_assistance(
    query: str = Query(..., min_length=1),
    symptoms: Optional[str] = Query(None),
):
    """Returns condition-specific medicine category, cautions, status, and patient explanations."""
    return DigitalPrescriptionEngine.suggest_for_issue(query=query, extra_context=symptoms or "")
