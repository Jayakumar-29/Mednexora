"""
AI Medical Report Analyzer & OCR Service (`MedNexora`).

Features:
- Accepts PDF, JPG, JPEG, PNG uploads with magic-byte & size validation, preserving
  the original file bytes untouched.
- OCR Extraction:
  1. Direct text-stream decompression & WinRT PDF page rasterization + OCR for PDFs.
  2. OpenAI GPT-4o-mini Vision (when OPENAI_API_KEY configured) or Windows WinRT OCR
     (`Windows.Media.Ocr.OcrEngine`) for JPG/PNG images.
- Reference-Range Analysis:
  Classifies ONLY against supplied reference ranges ("Within...", "Below...", "Above...").
  When a reference range is missing or non-numeric, marks "Unable to determine" without
  ever inventing reference ranges or diagnosing disease.
- Multi-Report Historical Comparison:
  Matches parameters by canonical name across selected reports while rejecting/flagging
  unit mismatches.
- Doctor Portal Sharing & Verification Sync (`PatientClinicalRecord` + Notification).
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import subprocess
import tempfile
import uuid
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.appointment import Appointment, Notification
from app.models.doctor_portal import PatientClinicalRecord
from app.models.patient_portal import MedicalReport, ReportAnalysis
from app.models.user import Doctor, Patient
from app.services.prescription_converter_service import PrescriptionConverterService

logger = logging.getLogger(__name__)

MAX_REPORT_BYTES = 10 * 1024 * 1024  # 10 MB

_ALLOWED_MIME = {
    "application/pdf": "PDF",
    "image/jpeg": "JPG",
    "image/jpg": "JPG",
    "image/png": "PNG",
}

_WINRT_PDF_OCR_SCRIPT = r"""
param([string]$PdfPath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRt($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null

$file = Await-WinRt ([Windows.Storage.StorageFile]::GetFileFromPathAsync($PdfPath)) ([Windows.Storage.StorageFile])
$pdfDoc = Await-WinRt ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) {
    $lang = New-Object Windows.Globalization.Language("en-US")
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}

$tmpDir = [System.IO.Path]::GetDirectoryName($PdfPath)
$outLines = New-Object System.Collections.Generic.List[string]
$maxPages = [Math]::Min(5, $pdfDoc.PageCount)
for ($i = 0; $i -lt $maxPages; $i++) {
    $page = $pdfDoc.GetPage([uint32]$i)
    $pngPath = Join-Path $tmpDir ("pdf_page_" + $i + ".png")
    $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $opts = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $opts.DestinationWidth = [uint32]1600
    $renderAction = $page.RenderToStreamAsync($stream, $opts)
    $renderTask = [System.WindowsRuntimeSystemExtensions]::AsTask($renderAction)
    $renderTask.Wait(-1) | Out-Null
    $stream.Seek(0)
    $decoder = Await-WinRt ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await-WinRt ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $ocrRes = Await-WinRt ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    foreach ($ln in $ocrRes.Lines) {
        $outLines.Add($ln.Text)
    }
    $stream.Dispose()
    $page.Dispose()
}
Write-Output ($outLines -join "`n")
"""

_PLAIN_EXPLANATIONS: Dict[str, Tuple[str, str]] = {
    "hemoglobin": ("Measures oxygen-carrying protein in red blood cells.", "Hydration status, altitude, and lab method can affect results."),
    "haemoglobin": ("Measures oxygen-carrying protein in red blood cells.", "Hydration status, altitude, and lab method can affect results."),
    "hb": ("Measures oxygen-carrying protein in red blood cells.", "Hydration status, altitude, and lab method can affect results."),
    "rbc": ("Red blood cell count responsible for carrying oxygen from lungs to tissues.", "Dehydration or bone marrow turnover affects RBC levels."),
    "hematocrit": ("Percentage of blood volume composed of red blood cells (PCV).", "Tracks closely with hydration and hemoglobin concentration."),
    "pcv": ("Packed Cell Volume / Hematocrit showing red cell blood percentage.", "Elevated with dehydration or low in anemia."),
    "mcv": ("Average volume/size of a single red blood cell.", "Helps classify microcytic vs macrocytic red cell patterns."),
    "mch": ("Average hemoglobin weight per red blood cell.", "Interpreted alongside MCV and ferritin/iron studies."),
    "mchc": ("Average concentration of hemoglobin inside red blood cells.", "Assesses red cell hemoglobin saturation."),
    "rdw": ("Red Cell Distribution Width measuring variation in red cell sizes.", "Early marker in mixed nutritional deficiencies."),
    "wbc": ("White blood cell count involved in immune response.", "Infection, stress, or medications can temporarily shift counts."),
    "tlc": ("Total Leukocyte (White Blood Cell) Count tracking immune activity.", "Bacterial/viral illness or steroids can alter TLC."),
    "neutrophil": ("White blood cell subtype primarily active against bacterial inflammation.", "Transiently elevated in acute infection or stress."),
    "lymphocyte": ("White blood cell subtype active in viral & adaptive immunity.", "Interpreted via absolute count alongside percentage."),
    "eosinophil": ("White blood cell subtype linked with allergies or parasitic responses.", "Mild elevations often correlate with allergic rhinitis/skin flares."),
    "monocyte": ("Immune cell clearing debris and supporting chronic inflammation recovery.", "Assessed alongside total leukocyte count."),
    "platelet": ("Cells that help blood clot properly.", "Clumping in EDTA sample tubes can occasionally lower automated counts."),
    "esr": ("Erythrocyte Sedimentation Rate, a non-specific inflammation marker.", "Rises with age, infection, inflammation, or pregnancy."),
    "crp": ("C-Reactive Protein, a sensitive acute inflammation marker.", "Elevated in infection, trauma, or active inflammatory conditions."),
    "glucose": ("Blood sugar concentration at the time of sampling.", "Fasting vs post-meal state strongly changes reference interpretation."),
    "fasting blood glucose": ("Blood sugar measured after fasting.", "Requires an 8–12 hour fast for accurate comparison."),
    "fbs": ("Fasting Blood Sugar measured after 8–12 hours without calories.", "Requires true overnight fasting state."),
    "ppbs": ("Post-Prandial Blood Sugar measured 2 hours after starting a meal.", "Depends strictly on the 2-hour post-meal timing."),
    "rbs": ("Random Blood Sugar taken at any time of day regardless of meals.", "Must be interpreted relative to timing of last intake."),
    "hba1c": ("Average blood sugar estimate over roughly 2–3 months.", "Conditions altering red cell turnover can affect accuracy."),
    "creatinine": ("Waste marker filtered by the kidneys.", "Muscle mass, hydration, and diet can influence baseline values."),
    "urea": ("Blood Urea Nitrogen / Urea cleared by kidneys and affected by protein intake.", "Hydration, high-protein diet, or GI state can shift urea."),
    "bun": ("Blood Urea Nitrogen reflecting nitrogen waste filtration.", "Evaluated together with serum creatinine & eGFR."),
    "uric acid": ("Purine breakdown product excreted through kidneys.", "Diet, dehydration, and joint gout tendencies influence levels."),
    "egfr": ("Estimated Glomerular Filtration Rate indicating kidney filtration capacity.", "Calculated using creatinine, age, and sex."),
    "sodium": ("Primary extracellular electrolyte controlling fluid balance and nerve signaling.", "Vomiting, diarrhea, or diuretics can alter sodium."),
    "potassium": ("Vital electrolyte for heart rhythm and muscle function.", "Sample hemolysis during blood draw can falsely elevate potassium."),
    "chloride": ("Electrolyte balancing body pH and fluid volume alongside sodium.", "Assessed with full renal electrolyte panel."),
    "calcium": ("Essential mineral for bone strength, nerve conduction, and muscle contraction.", "Total calcium depends on blood albumin levels."),
    "bilirubin": ("Yellow pigment processed by the liver from red cell breakdown.", "Total vs direct bilirubin distinguishes liver vs biliary causes."),
    "sgot": ("Liver & muscle enzyme (AST) evaluated in hepatic or muscle strain.", "Strenuous exercise can raise SGOT/AST transiently."),
    "sgpt": ("Liver-specific enzyme (ALT / SGPT) reflecting hepatocellular stress.", "Medications, fatty liver, or viral hepatitis can elevate SGPT."),
    "alt": ("Liver enzyme (alanine aminotransferase).", "Exercise, medications, or transient viral illness can elevate ALT."),
    "ast": ("Enzyme present in liver, heart, and muscle tissue.", "Strenuous muscle activity can also elevate AST alongside liver causes."),
    "alkaline phosphatase": ("Enzyme derived mainly from liver bile ducts and bone.", "Normal physiological growth raises ALP in children/adolescents."),
    "alp": ("Alkaline Phosphatase linked with hepatobiliary and bone activity.", "Interpreted with bilirubin and GGT."),
    "albumin": ("Major liver-synthesized protein maintaining fluid balance and drug transport.", "Inflammation, nutrition, or liver/kidney function alter albumin."),
    "total protein": ("Combined circulating albumin and globulin protein concentration.", "Hydration status mildly affects serum protein."),
    "cholesterol": ("Total cholesterol lipid level in blood.", "Fasting lipid status and recent diet can shift triglycerides/totals."),
    "triglyceride": ("Circulating blood fats strongly influenced by recent meals & sugars.", "Requires a 9–12 hour fast for valid lipid comparison."),
    "ldl": ("Low-density lipoprotein cholesterol fraction.", "Calculated LDL depends on triglyceride assumptions if not directly measured."),
    "hdl": ("High-density lipoprotein protective cholesterol fraction.", "Interpreted alongside full lipid panel and cardiovascular risk."),
    "tsh": ("Thyroid-stimulating hormone regulating thyroid activity.", "Time of day and illness can cause temporary TSH fluctuations."),
    "t3": ("Triiodothyronine thyroid hormone regulating cellular metabolism.", "Evaluated alongside TSH and Free T4."),
    "t4": ("Thyroxine hormone produced by the thyroid gland.", "Binding proteins and pregnancy can alter total T4 vs Free T4."),
    "ferritin": ("Body's main iron storage protein.", "Rises during inflammation even when true iron stores are low."),
    "iron": ("Circulating serum iron available for red blood cell production.", "Shows diurnal variation; morning fasting testing is standard."),
    "vitamin d": ("25-hydroxy vitamin D level reflecting vitamin D stores.", "Sun exposure season and assay type cause variation."),
    "vitamin b12": ("Serum vitamin B12 needed for nerves and red cell synthesis.", "Total serum B12 may not reflect intracellular tissue stores cleanly."),
    "troponin": ("Cardiac-specific muscle protein released during myocardial injury.", "Must be interpreted immediately alongside clinical symptoms & ECG."),
    "d-dimer": ("Fibrin degradation marker elevated in clot breakdown or inflammation.", "Non-specific; rises in infection, trauma, or pregnancy."),
    "spo2": ("Blood oxygen saturation percentage.", "Cold fingers or nail polish can interfere with sensor readings."),
}


class MedicalReportService:
    """Validates, OCR-extracts, analyzes, compares, and shares patient medical reports."""

    @staticmethod
    def validate_and_decode_file(file_name: str, file_mime: Optional[str], file_b64: str) -> Tuple[str, str, bytes]:
        clean_b64 = (file_b64 or "").strip()
        if clean_b64.startswith("data:") and "," in clean_b64:
            header, clean_b64 = clean_b64.split(",", 1)
            if not file_mime and ";" in header:
                file_mime = header[5:].split(";")[0]

        try:
            raw = base64.b64decode(clean_b64, validate=True)
        except Exception:
            raise ValueError("Invalid base64 report file content.")

        if len(raw) == 0:
            raise ValueError("Uploaded report file is empty.")
        if len(raw) > MAX_REPORT_BYTES:
            raise ValueError("File exceeds 10 MB upload size limit.")

        ext = Path(file_name or "").suffix.lower()
        mime_norm = (file_mime or "").lower().strip()
        if raw.startswith(b"%PDF") or ext == ".pdf" or mime_norm == "application/pdf":
            if not raw.startswith(b"%PDF"):
                raise ValueError("PDF file header verification failed.")
            return "application/pdf", clean_b64, raw
        if raw.startswith(b"\x89PNG\r\n\x1a\n") or ext == ".png" or mime_norm == "image/png":
            if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("PNG image signature verification failed.")
            return "image/png", clean_b64, raw
        if raw.startswith(b"\xff\xd8\xff") or ext in (".jpg", ".jpeg") or mime_norm in ("image/jpeg", "image/jpg"):
            if not raw.startswith(b"\xff\xd8\xff"):
                raise ValueError("JPEG image signature verification failed.")
            return "image/jpeg", clean_b64, raw

        raise ValueError("Unsupported file type. Only PDF, JPG, JPEG, and PNG medical reports are allowed.")

    @staticmethod
    def _extract_pdf_embedded_text(pdf_bytes: bytes) -> str:
        """Best-effort pure Python extraction of uncompressed or FlateDecode PDF text streams."""
        chunks: List[str] = []
        for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", pdf_bytes, flags=re.DOTALL):
            raw_stream = match.group(1)
            text_candidate = raw_stream
            try:
                text_candidate = zlib.decompress(raw_stream)
            except Exception:
                pass
            for lit in re.findall(rb"\(([^()]{1,300})\)\s*(?:Tj|TJ|\')", text_candidate):
                decoded = lit.decode("latin-1", errors="ignore").replace("\\(", "(").replace("\\)", ")").strip()
                if decoded and any(c.isalnum() for c in decoded):
                    chunks.append(decoded)
        return "\n".join(chunks).strip()

    @staticmethod
    def _extract_pdf_winrt_ocr(pdf_bytes: bytes) -> str:
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = os.path.join(tmpdir, "report.pdf")
            script_path = os.path.join(tmpdir, "pdf_ocr.ps1")
            with open(pdf_path, "wb") as f:
                f.write(pdf_bytes)
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(_WINRT_PDF_OCR_SCRIPT)
            try:
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script_path, "-PdfPath", pdf_path],
                    capture_output=True,
                    text=True,
                    timeout=35,
                )
                return (proc.stdout or "").strip() if proc.returncode == 0 else ""
            except Exception as exc:
                logger.warning("WinRT PDF OCR fallback failed: %s", exc)
                return ""

    @staticmethod
    def _call_openai_report_vision(file_mime: str, clean_b64: str) -> Optional[Dict[str, Any]]:
        api_key = (settings.OPENAI_API_KEY or "").strip()
        if not api_key or not file_mime.startswith("image/"):
            return None
        prompt = (
            "Extract laboratory report values accurately as JSON ONLY without inventing any missing reference ranges. "
            "Schema: {\"patient_name\": string|null, \"report_date\": string|null, \"lab_name\": string|null, "
            "\"raw_text\": string, \"parameters\": [{\"test_name\": string, \"measured_value\": number|string, "
            "\"unit\": string, \"reference_low\": number|null, \"reference_high\": number|null, \"reference_text\": string|null}]}. "
            "Leave reference_low/reference_high null if not explicitly printed on the report."
        )
        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": settings.OPENAI_MODEL,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {"type": "image_url", "image_url": {"url": f"data:{file_mime};base64,{clean_b64}"}},
                                ],
                            }
                        ],
                        "temperature": 0.1,
                    },
                )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                return json.loads(content)
        except Exception as exc:
            logger.info("OpenAI report vision unavailable, using OCR parser: %s", exc)
        return None

    @staticmethod
    def _parse_text_parameters(raw_text: str) -> Tuple[Optional[str], Optional[str], Optional[str], List[Dict[str, Any]]]:
        patient_name = None
        report_date = None
        lab_name = None
        lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]

        for ln in lines[:12]:
            if not lab_name and any(w in ln.lower() for w in ("lab", "diagnostic", "pathology", "hospital", "medical centre", "clinic")):
                lab_name = ln[:160]
            m_pat = re.search(r"(?:Patient\s*Name|Name)\s*[:\-]\s*([A-Za-z .]{2,60})", ln, flags=re.IGNORECASE)
            if m_pat and not patient_name:
                patient_name = m_pat.group(1).strip()
            m_dt = re.search(r"(?:Date|Reported\s*On|Sample\s*Date)\s*[:\-]\s*([0-9]{1,4}[/-][A-Za-z0-9]{1,4}[/-][0-9]{2,4})", ln, flags=re.IGNORECASE)
            if m_dt and not report_date:
                report_date = m_dt.group(1).strip()

        if not report_date:
            m_any_dt = re.search(r"\b([0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4}|[0-9]{4}-[0-9]{2}-[0-9]{2})\b", raw_text or "")
            if m_any_dt:
                report_date = m_any_dt.group(1)

        params: List[Dict[str, Any]] = []
        seen_names = set()
        # Normalize comma-grouped integers/decimals like "2,45,000" or "12,500.5" -> "245000" / "12500.5"
        # and support optional inline H/L flags, multi-column spaces/tabs, and Ref:/Normal: labels.
        line_re = re.compile(
            r"^([A-Za-z][A-Za-z0-9 ()/%+\-\.,']{1,52}?)\s*[:\-]?\s+"
            r"(?:(?:H|L|HIGH|LOW|\*)\s+)?"
            r"(-?\d+(?:\.\d+)?)\s*"
            r"(?:(?:H|L|HIGH|LOW|\*|\(H\)|\(L\))\s+)?"
            r"([A-Za-z%/µμ\^\d\.\*]{1,20})?"
            r"(?:\s*(?:\(|\[|(?:Biological\s+)?Ref(?:erence)?(?:\s*Interval|\s*Range)?[: ]*|Normal[: ]*)?\s*"
            r"(?:(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)|([<>]=?)\s*(\d+(?:\.\d+)?))"
            r"[^\)]*\)?)?",
            flags=re.IGNORECASE,
        )
        ignore_prefixes = (
            "patient", "age", "sex", "gender", "date", "phone", "id", "reg",
            "page", "sample", "dr.", "ref by", "referred by", "lab no", "uhid",
        )
        for raw_ln in lines:
            low = raw_ln.lower()
            if any(low.startswith(p) for p in ignore_prefixes):
                continue
            # Strip thousands separators in numbers (e.g. "2,45,000" -> "245000")
            ln = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", raw_ln)
            m = line_re.match(ln)
            if not m:
                continue
            t_name = re.sub(r"\s+", " ", m.group(1)).strip(" :-\t")
            if len(t_name) < 2 or t_name.lower() in seen_names:
                continue
            try:
                val = float(m.group(2))
            except ValueError:
                continue
            unit = (m.group(3) or "").strip()
            if unit.upper() in ("H", "L", "HIGH", "LOW"):
                unit = ""
            ref_low: Optional[float] = None
            ref_high: Optional[float] = None
            ref_text: Optional[str] = None
            if m.group(4) and m.group(5):
                ref_low = float(m.group(4))
                ref_high = float(m.group(5))
                if ref_low > ref_high:
                    ref_low, ref_high = ref_high, ref_low
                ref_text = f"{ref_low:g} - {ref_high:g}"
            elif m.group(6) and m.group(7):
                op = m.group(6)
                bound = float(m.group(7))
                if "<" in op:
                    ref_high = bound
                    ref_text = f"{op} {bound:g}"
                else:
                    ref_low = bound
                    ref_text = f"{op} {bound:g}"

            seen_names.add(t_name.lower())
            params.append({
                "test_name": t_name,
                "measured_value": val,
                "unit": unit,
                "reference_low": ref_low,
                "reference_high": ref_high,
                "reference_text": ref_text,
            })

        return patient_name, report_date, lab_name, params

    @staticmethod
    def _classify_parameter(item: Dict[str, Any]) -> Dict[str, Any]:
        t_name = str(item.get("test_name") or "Parameter").strip()
        val_raw = item.get("measured_value")
        unit = str(item.get("unit") or "").strip()
        ref_low = item.get("reference_low")
        ref_high = item.get("reference_high")
        ref_text = item.get("reference_text")

        try:
            num_val: Optional[float] = float(val_raw)
        except Exception:
            num_val = None

        classification = "Unable to determine"
        deviation_pct: Optional[float] = None
        if num_val is not None and (ref_low is not None or ref_high is not None):
            if ref_low is not None and num_val < float(ref_low):
                classification = "Below the supplied reference range"
                if float(ref_low) > 0:
                    deviation_pct = round(((float(ref_low) - num_val) / float(ref_low)) * 100, 1)
            elif ref_high is not None and num_val > float(ref_high):
                classification = "Above the supplied reference range"
                if float(ref_high) > 0:
                    deviation_pct = round(((num_val - float(ref_high)) / float(ref_high)) * 100, 1)
            else:
                classification = "Within the supplied reference range"
        else:
            ref_text = ref_text or "Not supplied in report"

        low_key = t_name.lower()
        exp, lim = (
            "Measured clinical laboratory parameter extracted from your report.",
            "Laboratory reference intervals vary by equipment, age, sex, and fasting status. Discuss with your physician.",
        )
        for k, (k_exp, k_lim) in _PLAIN_EXPLANATIONS.items():
            if k in low_key:
                exp, lim = k_exp, k_lim
                break

        return {
            "test_name": t_name,
            "measured_value": num_val if num_val is not None else val_raw,
            "unit": unit,
            "reference_low": ref_low,
            "reference_high": ref_high,
            "reference_text": ref_text,
            "classification": classification,
            "deviation_percent": deviation_pct,
            "is_highlighted": classification in ("Below the supplied reference range", "Above the supplied reference range"),
            "explanation": exp,
            "limitation": lim,
        }

    @staticmethod
    def upload_and_analyze(
        db: Session,
        *,
        patient: Patient,
        title: str,
        category: str,
        report_date: Optional[str],
        file_name: str,
        file_mime: Optional[str],
        file_b64: str,
        pasted_text: Optional[str] = None,
        attached_appointment_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        mime, clean_b64, raw_bytes = MedicalReportService.validate_and_decode_file(file_name, file_mime, file_b64)
        now = datetime.now(timezone.utc)
        report_code = f"RPT-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

        # OCR / extraction stage
        vision_data = MedicalReportService._call_openai_report_vision(mime, clean_b64)
        raw_text = (pasted_text or "").strip()
        provider = "mednexora_report_parser"

        if vision_data and vision_data.get("parameters"):
            raw_text = raw_text or (vision_data.get("raw_text") or "")
            p_name = vision_data.get("patient_name")
            r_date = vision_data.get("report_date") or report_date
            l_name = vision_data.get("lab_name")
            raw_params = vision_data.get("parameters") or []
            provider = f"openai_{settings.OPENAI_MODEL}_vision"
        else:
            if not raw_text:
                if mime == "application/pdf":
                    raw_text = MedicalReportService._extract_pdf_embedded_text(raw_bytes)
                    if len(raw_text) < 40:
                        raw_text = MedicalReportService._extract_pdf_winrt_ocr(raw_bytes)
                        if raw_text:
                            provider = "windows_winrt_pdf_ocr"
                    else:
                        provider = "pdf_text_stream_parser"
                else:
                    raw_text = PrescriptionConverterService._extract_text_via_winrt_ocr(f"data:{mime};base64,{clean_b64}")
                    if raw_text:
                        provider = "windows_winrt_image_ocr"
            p_name, r_date, l_name, raw_params = MedicalReportService._parse_text_parameters(raw_text)
            r_date = r_date or report_date

        classified = [MedicalReportService._classify_parameter(p) for p in raw_params]
        abnormal = [
            c for c in classified
            if c["classification"] in ("Below the supplied reference range", "Above the supplied reference range")
        ]

        if not classified:
            status_val = "EXTRACTION_LIMITED"
            summary_text = (
                "Original report stored safely. Automated OCR could not extract structured numeric test rows "
                "from this scan; please share the original file directly with your doctor or verify scan clarity."
            )
            observations = ["No structured numeric parameters could be reliably extracted without guessing."]
            questions = [
                "Could you review the attached original report directly?",
                "Are any additional confirmatory tests needed?",
            ]
        else:
            status_val = "ANALYZED"
            summary_text = (
                f"Informational Summary (Not a Medical Diagnosis): Extracted {len(classified)} parameter(s) "
                f"from {title}. {len(abnormal)} value(s) fell outside the reference range supplied on the report."
            )
            observations = [
                f"{a['test_name']}: {a['measured_value']} {a['unit']} — {a['classification']} (Supplied Ref: {a['reference_text']})"
                for a in abnormal
            ] or ["All extracted values with supplied reference intervals fell within their printed range."]
            questions = [
                f"My {a['test_name']} was {a['measured_value']} {a['unit']} ({a['classification']}); how should we interpret this in light of my symptoms?"
                for a in abnormal[:4]
            ] or ["Do these laboratory results require any lifestyle adjustment or repeat monitoring?"]

        report = MedicalReport(
            report_code=report_code,
            patient_id=patient.id,
            title=title.strip() or file_name,
            category=category.strip() or "Blood Test",
            report_date=r_date,
            file_name=file_name,
            file_mime=mime,
            file_size=len(raw_bytes),
            file_data_b64=clean_b64,
            raw_ocr_text=raw_text,
            status=status_val,
            attached_appointment_id=attached_appointment_id,
        )
        db.add(report)
        db.flush()

        analysis = ReportAnalysis(
            report_id=report.id,
            patient_id=patient.id,
            extracted_patient_name=p_name or patient.full_name,
            extracted_report_date=r_date,
            lab_name=l_name,
            parameters_json=json.dumps(classified),
            abnormal_count=len(abnormal),
            summary_text=summary_text,
            observations_json=json.dumps(observations),
            questions_for_doctor_json=json.dumps(questions),
            follow_up_recommendation=(
                "Informational AI analysis only — never replaces clinician diagnosis. Please review abnormal or uncertain findings with a licensed doctor."
            ),
            ai_provider=provider,
        )
        db.add(analysis)
        # Automatically persist report record details into PatientClinicalRecord
        clinical_saved = PatientClinicalRecord(
            patient_id=patient.id,
            doctor_id=None,
            appointment_id=attached_appointment_id,
            record_type="LAB_REPORT",
            title=f"{report.title} ({report.report_code})",
            summary=summary_text,
            data_json=json.dumps({
                "report_id": report.id,
                "report_code": report.report_code,
                "category": report.category,
                "report_date": r_date,
                "lab_name": l_name,
                "total_parameters": len(classified),
                "abnormal_count": len(abnormal),
                "highlighted_points": observations[:6],
            }),
            is_critical=bool(abnormal),
        )
        db.add(clinical_saved)
        db.add(Notification(
            user_id=patient.user_id,
            title=f"Medical Report Analysis Ready ({report.report_code})",
            message=f"{report.title}: {len(classified)} parameters analyzed, {len(abnormal)} flagged vs supplied reference range.",
            category="REPORT",
            priority="HIGH" if abnormal else "NORMAL",
            related_entity_type="MedicalReport",
            related_entity_id=report.id,
        ))
        db.commit()
        db.refresh(report)
        db.refresh(analysis)
        return MedicalReportService.serialize_report(report, analysis)

    @staticmethod
    def compare_reports(db: Session, *, patient_id: int, report_ids: List[int]) -> Dict[str, Any]:
        if len(report_ids) < 2:
            raise ValueError("Select at least 2 reports to compare historical trends.")
        reports = (
            db.query(MedicalReport)
            .filter(MedicalReport.id.in_(report_ids), MedicalReport.patient_id == patient_id, MedicalReport.is_deleted.is_(False))
            .order_by(MedicalReport.created_at.asc())
            .all()
        )
        if len(reports) < 2:
            raise ValueError("Fewer than 2 matching reports found for comparison.")

        analyses = {
            a.report_id: a
            for a in db.query(ReportAnalysis).filter(ReportAnalysis.report_id.in_([r.id for r in reports])).all()
        }

        series_by_test: Dict[str, Dict[str, Any]] = {}
        for r in reports:
            an = analyses.get(r.id)
            if not an:
                continue
            params = json.loads(an.parameters_json or "[]")
            date_label = r.report_date or an.extracted_report_date or r.created_at.strftime("%Y-%m-%d")
            for p in params:
                val = p.get("measured_value")
                if not isinstance(val, (int, float)):
                    continue
                canon = re.sub(r"[^a-z0-9]", "", str(p.get("test_name") or "").lower())
                if not canon:
                    continue
                entry = series_by_test.setdefault(canon, {
                    "test_name": p.get("test_name"),
                    "units": set(),
                    "points": [],
                })
                unit_norm = (p.get("unit") or "").strip().lower()
                if unit_norm:
                    entry["units"].add(unit_norm)
                entry["points"].append({
                    "report_id": r.id,
                    "report_code": r.report_code,
                    "date": date_label,
                    "value": float(val),
                    "unit": p.get("unit") or "",
                    "classification": p.get("classification"),
                })

        comparable = []
        unit_conflicts = []
        for entry in series_by_test.values():
            if len(entry["points"]) < 2:
                continue
            units = sorted(entry["units"])
            if len(units) > 1:
                unit_conflicts.append({
                    "test_name": entry["test_name"],
                    "units_found": units,
                    "reason": "Incompatible units across selected reports — numeric comparison blocked to prevent misinterpretation.",
                })
                continue
            pts = entry["points"]
            first_v, last_v = pts[0]["value"], pts[-1]["value"]
            delta = round(last_v - first_v, 3)
            trend = "INCREASED" if delta > 0 else ("DECREASED" if delta < 0 else "UNCHANGED")
            comparable.append({
                "test_name": entry["test_name"],
                "unit": pts[-1]["unit"],
                "trend": trend,
                "delta": delta,
                "points": pts,
            })

        return {
            "compared_reports": [{"id": r.id, "title": r.title, "report_date": r.report_date or r.created_at.strftime("%Y-%m-%d")} for r in reports],
            "comparable_parameters": comparable,
            "unit_conflicts": unit_conflicts,
            "disclaimer": "Historical comparisons reflect numeric laboratory trends only; clinical interpretation requires a physician.",
        }

    @staticmethod
    def share_with_doctor(
        db: Session,
        *,
        patient: Patient,
        report_id: int,
        doctor_id: int,
        appointment_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not getattr(patient, "consent_share_reports", True):
            raise ValueError("Medical report sharing is disabled in your privacy consent settings.")
        rep = db.query(MedicalReport).filter(
            MedicalReport.id == report_id, MedicalReport.patient_id == patient.id, MedicalReport.is_deleted.is_(False)
        ).first()
        if not rep:
            raise ValueError("Report not found.")
        doc = db.query(Doctor).filter(Doctor.id == doctor_id, Doctor.active.is_(True)).first()
        if not doc:
            raise ValueError("Doctor not found.")

        shared_ids = set(json.loads(rep.shared_with_doctor_ids_json or "[]"))
        shared_ids.add(doc.id)
        rep.shared_with_doctor_ids_json = json.dumps(sorted(shared_ids))
        if appointment_id:
            rep.attached_appointment_id = appointment_id

        an = db.query(ReportAnalysis).filter(ReportAnalysis.report_id == rep.id).order_by(ReportAnalysis.id.desc()).first()
        # Sync into PatientClinicalRecord so Doctor Portal EHR immediately exposes it
        clinical_rec = PatientClinicalRecord(
            patient_id=patient.id,
            doctor_id=doc.id,
            appointment_id=appointment_id,
            record_type="LAB_REPORT",
            title=f"Shared Report: {rep.title} ({rep.report_code})",
            summary=(an.summary_text if an else f"Uploaded {rep.category} ({rep.file_name})"),
            data_json=json.dumps({
                "report_id": rep.id,
                "report_code": rep.report_code,
                "parameters": json.loads(an.parameters_json) if an else [],
                "ai_disclaimer": "AI-extracted & informational only; verify against original uploaded report.",
            }),
            is_critical=bool(an and an.abnormal_count > 0),
        )
        db.add(clinical_rec)
        db.add(Notification(
            user_id=doc.user_id,
            title=f"Patient Shared Lab Report ({patient.full_name or 'Patient'})",
            message=f"{rep.title} ({rep.category}) attached for clinical verification.",
            category="REPORT",
            priority="HIGH" if (an and an.abnormal_count > 0) else "NORMAL",
            related_entity_type="MedicalReport",
            related_entity_id=rep.id,
        ))
        db.commit()
        return {"success": True, "shared_with_doctor": doc.full_name, "report_id": rep.id}

    @staticmethod
    def _build_report_highlights(
        rep: MedicalReport,
        an: ReportAnalysis,
        params: List[Dict[str, Any]],
        observations: List[str],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        within = [p for p in params if p.get("classification") == "Within the supplied reference range"]
        abnormal = [
            p for p in params
            if p.get("classification") in ("Below the supplied reference range", "Above the supplied reference range")
        ]
        undetermined = [p for p in params if p.get("classification") == "Unable to determine"]

        important_details = {
            "report_code": rep.report_code,
            "saved_to_records": True,
            "patient_name": an.extracted_patient_name or "Patient",
            "report_date": an.extracted_report_date or rep.report_date or (rep.created_at.strftime("%Y-%m-%d") if rep.created_at else "Recorded"),
            "lab_name": an.lab_name or "Uploaded Diagnostic Report",
            "category": rep.category,
            "total_parameters": len(params),
            "within_range_count": len(within),
            "abnormal_count": len(abnormal),
            "undetermined_count": len(undetermined),
            "attention_level": "ATTENTION_REQUIRED" if abnormal else ("NORMAL_WITHIN_SUPPLIED_RANGES" if params else "REVIEW_ORIGINAL_SCAN"),
        }

        highlighted_points: List[Dict[str, Any]] = []
        sorted_abnormal = sorted(
            abnormal,
            key=lambda x: float(x.get("deviation_percent") or 0.0),
            reverse=True,
        )
        for item in sorted_abnormal:
            dev = item.get("deviation_percent")
            direction = "ABOVE" if "Above" in str(item.get("classification")) else "BELOW"
            severity = "HIGH_PRIORITY" if (dev is not None and dev >= 20.0) else "ATTENTION"
            highlighted_points.append({
                "test_name": item.get("test_name"),
                "measured_value": f"{item.get('measured_value')} {item.get('unit') or ''}".strip(),
                "reference_text": item.get("reference_text") or "Supplied range",
                "direction": direction,
                "deviation_percent": dev,
                "severity": severity,
                "summary": f"{item.get('test_name')} is {direction.lower()} the supplied interval ({item.get('measured_value')} {item.get('unit') or ''} vs {item.get('reference_text')}).",
                "clinical_meaning": item.get("explanation"),
            })

        if not highlighted_points and within:
            highlighted_points.append({
                "test_name": "Overall Reference Check",
                "measured_value": f"{len(within)} of {len(params)} normal",
                "reference_text": "Supplied lab intervals",
                "direction": "NORMAL",
                "deviation_percent": 0.0,
                "severity": "REASSURING",
                "summary": f"All {len(within)} extracted parameter(s) with printed reference intervals fall within normal supplied limits.",
                "clinical_meaning": "Share with your doctor during follow-up if symptoms persist.",
            })
        elif not highlighted_points and observations:
            highlighted_points.append({
                "test_name": "Scan Extraction Note",
                "measured_value": "Original Stored",
                "reference_text": "N/A",
                "direction": "INFO",
                "deviation_percent": None,
                "severity": "INFO",
                "summary": observations[0],
                "clinical_meaning": "Original uploaded file is preserved intact for direct clinician inspection.",
            })

        return important_details, highlighted_points

    @staticmethod
    def serialize_report(rep: MedicalReport, an: Optional[ReportAnalysis], include_file_data: bool = False) -> Dict[str, Any]:
        params = json.loads(an.parameters_json) if an and an.parameters_json else []
        obs = json.loads(an.observations_json) if an and an.observations_json else []
        qs = json.loads(an.questions_for_doctor_json) if an and an.questions_for_doctor_json else []
        shared_ids = json.loads(rep.shared_with_doctor_ids_json or "[]")
        important_details, highlighted_points = (
            MedicalReportService._build_report_highlights(rep, an, params, obs)
            if an
            else ({}, [])
        )
        out = {
            "id": rep.id,
            "report_code": rep.report_code,
            "title": rep.title,
            "category": rep.category,
            "report_date": rep.report_date,
            "file_name": rep.file_name,
            "file_mime": rep.file_mime,
            "file_size": rep.file_size,
            "status": rep.status,
            "raw_ocr_text": rep.raw_ocr_text,
            "shared_doctor_ids": shared_ids,
            "attached_appointment_id": rep.attached_appointment_id,
            "created_at": rep.created_at.isoformat() if rep.created_at else None,
            "analysis": {
                "id": an.id,
                "extracted_patient_name": an.extracted_patient_name,
                "extracted_report_date": an.extracted_report_date,
                "lab_name": an.lab_name,
                "parameters": params,
                "abnormal_count": an.abnormal_count,
                "summary_text": an.summary_text,
                "observations": obs,
                "questions_for_doctor": qs,
                "important_details": important_details,
                "highlighted_points": highlighted_points,
                "follow_up_recommendation": an.follow_up_recommendation,
                "ai_provider": an.ai_provider,
                "doctor_verified": an.doctor_verified,
                "verified_note": an.verified_note,
                "informational_disclaimer": "AI-generated report summary is informational only and not a verified medical diagnosis.",
            } if an else None,
        }
        if include_file_data:
            out["file_data_b64"] = rep.file_data_b64
        return out
