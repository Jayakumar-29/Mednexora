"""
Medical Report Analyzer REST API (`/api/reports`).
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_doctor, get_current_patient
from app.database.session import get_db
from app.models.patient_portal import MedicalReport, ReportAnalysis
from app.models.user import Doctor, Patient
from app.services.medical_report_service import MedicalReportService

router = APIRouter(prefix="/reports", tags=["Medical Report Analyzer"])


class ReportUploadPayload(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="Blood Test", max_length=80)
    report_date: Optional[str] = None
    file_name: str = Field(..., min_length=3, max_length=255)
    file_mime: Optional[str] = None
    file_data_b64: str = Field(..., min_length=4)
    pasted_text: Optional[str] = None
    attached_appointment_id: Optional[int] = None


class ReportComparePayload(BaseModel):
    report_ids: List[int] = Field(..., min_length=2, max_length=6)


class ShareReportPayload(BaseModel):
    doctor_id: int
    appointment_id: Optional[int] = None


class DoctorVerifyReportPayload(BaseModel):
    verified_note: Optional[str] = None


@router.get("")
def list_my_medical_reports(
    category: Optional[str] = None,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    q = db.query(MedicalReport).filter(
        MedicalReport.patient_id == current_patient.id,
        MedicalReport.is_deleted.is_(False),
    )
    if category and category.upper() != "ALL":
        q = q.filter(MedicalReport.category == category)
    reports = q.order_by(MedicalReport.id.desc()).all()
    analyses = {
        a.report_id: a
        for a in db.query(ReportAnalysis).filter(ReportAnalysis.patient_id == current_patient.id).all()
    }
    serialized = [MedicalReportService.serialize_report(r, analyses.get(r.id)) for r in reports]
    total_abnormal = sum((s["analysis"]["abnormal_count"] if s["analysis"] else 0) for s in serialized)
    categories: dict[str, int] = {}
    for s in serialized:
        categories[s["category"]] = categories.get(s["category"], 0) + 1
    return {
        "total_reports": len(serialized),
        "total_abnormal_values": total_abnormal,
        "categories": categories,
        "reports": serialized,
    }


@router.post("/upload")
def upload_and_analyze_medical_report(
    payload: ReportUploadPayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    try:
        return MedicalReportService.upload_and_analyze(
            db,
            patient=current_patient,
            title=payload.title,
            category=payload.category,
            report_date=payload.report_date,
            file_name=payload.file_name,
            file_mime=payload.file_mime,
            file_b64=payload.file_data_b64,
            pasted_text=payload.pasted_text,
            attached_appointment_id=payload.attached_appointment_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{report_id}")
def get_medical_report_detail(
    report_id: int,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    rep = db.query(MedicalReport).filter(
        MedicalReport.id == report_id,
        MedicalReport.patient_id == current_patient.id,
        MedicalReport.is_deleted.is_(False),
    ).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Medical report not found.")
    an = db.query(ReportAnalysis).filter(ReportAnalysis.report_id == rep.id).order_by(ReportAnalysis.id.desc()).first()
    return MedicalReportService.serialize_report(rep, an, include_file_data=True)


@router.post("/compare")
def compare_historical_reports(
    payload: ReportComparePayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    try:
        return MedicalReportService.compare_reports(db, patient_id=current_patient.id, report_ids=payload.report_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{report_id}/share")
def share_report_with_doctor(
    report_id: int,
    payload: ShareReportPayload,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    try:
        return MedicalReportService.share_with_doctor(
            db,
            patient=current_patient,
            report_id=report_id,
            doctor_id=payload.doctor_id,
            appointment_id=payload.appointment_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{report_id}")
def soft_delete_medical_report(
    report_id: int,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    rep = db.query(MedicalReport).filter(
        MedicalReport.id == report_id,
        MedicalReport.patient_id == current_patient.id,
        MedicalReport.is_deleted.is_(False),
    ).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Medical report not found.")
    rep.is_deleted = True
    rep.status = "DELETED"
    db.commit()
    return {"success": True}


@router.post("/{report_id}/doctor-verify")
def doctor_verify_shared_report(
    report_id: int,
    payload: DoctorVerifyReportPayload,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    """Allows authorized doctor to mark AI extraction verified after reviewing original report."""
    rep = db.query(MedicalReport).filter(MedicalReport.id == report_id, MedicalReport.is_deleted.is_(False)).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    an = db.query(ReportAnalysis).filter(ReportAnalysis.report_id == rep.id).order_by(ReportAnalysis.id.desc()).first()
    if not an:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    an.doctor_verified = True
    an.verified_by_doctor_id = current_doctor.id
    an.verified_note = payload.verified_note or f"Reviewed & verified by Dr. {current_doctor.full_name}"
    db.commit()
    return {"success": True, "doctor_verified": True}
