"""
MedNexora Digital Prescription Knowledge & ML Intelligence Engine (433 Issues + Medicine Info).

Trains a scikit-learn TF-IDF (word + char_wb) + LinearSVC and cosine-similarity
clinical-prescription model over the full 433-issue Medicine Info dataset and Medicine
Safety Guide workbook, providing:
1. Trained condition-to-medicine-category & caution prediction for the Doctor Portal.
2. Patient-understandable plain-language medicine explanations, timing translations,
   cautions, and warning signs for Digital Prescriptions & printable e-Rx sheets.
3. Medication parsing and matching catalog for NexoraLens optical digitization.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import pickle
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

logger = logging.getLogger(__name__)

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR = os.path.join(os.path.dirname(_CURRENT_DIR), "data")
PRESCRIPTION_CSV_PATH = os.path.join(_DATA_DIR, "prescription_medicine_433.csv")
SAFETY_GUIDE_JSON_PATH = os.path.join(_DATA_DIR, "medicine_safety_guide.json")
MODEL_DIR = os.path.join(_CURRENT_DIR, "models")
PRESCRIPTION_MODEL_PATH = os.path.join(MODEL_DIR, "prescription_engine_433.pkl")


# Authoritative common medicine dictionary combining Indian clinical brand & generic names
# with plain-language patient explanations ("Why you take it") and safe dosing defaults
# strictly as clinician authoring starters / OCR normalization references.
MEDICINE_KNOWLEDGE_CATALOG: List[Dict[str, Any]] = [
    {
        "keywords": ["paracetamol", "acetaminophen", "dolo", "crocin", "calpol", "pacimol", "febrinil"],
        "canonical_name": "Paracetamol 650mg",
        "generic_name": "Paracetamol (Acetaminophen)",
        "category": "Pain & Fever Relief",
        "type": "Tablet",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Tablet (650mg)",
        "default_frequency": "Twice or thrice daily (1-0-1 / SOS)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": True},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "3 Days",
        "purpose": "Reduces fever, headache, and general body pain",
        "caution": "Do not combine with other cold/pain medicines that also contain paracetamol.",
        "instructions": "Swallow with water after food; maintain at least 6 hours between doses.",
    },
    {
        "keywords": ["ibuprofen", "brufen", "combiflam", "aceclofenac", "hifenac", "zerodol", "diclofenac", "voveran", "naproxen"],
        "canonical_name": "Aceclofenac / NSAID Relief",
        "generic_name": "Anti-inflammatory Pain Relief (NSAID)",
        "category": "Pain & Inflammation Relief",
        "type": "Tablet",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Tablet",
        "default_frequency": "Twice daily (1-0-1)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": True},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "5 Days",
        "purpose": "Relieves joint, muscle, or tooth swelling and inflammation",
        "caution": "Avoid on an empty stomach; avoid if you have stomach ulcers, kidney disease, dengue, or pregnancy unless specifically advised.",
        "instructions": "Take strictly after a meal with a full glass of water.",
    },
    {
        "keywords": ["pantoprazole", "pan 40", "pan40", "pantocid", "rabeprazole", "razo", "omeprazole", "omez", "esomeprazole"],
        "canonical_name": "Pantoprazole 40mg",
        "generic_name": "Proton-Pump Inhibitor (Acid Reducer)",
        "category": "Acid-Reducing / Stomach Protection",
        "type": "Tablet",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Tablet (40mg)",
        "default_frequency": "Once daily (1-0-0)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": False},
        "default_meal_relation": "BEFORE_FOOD",
        "default_duration": "5 Days",
        "purpose": "Protects stomach lining and lowers excess acid / heartburn",
        "caution": "Do not crush delayed-release tablets; swallow whole 30 minutes before breakfast.",
        "instructions": "Take on an empty stomach 30 minutes before morning breakfast.",
    },
    {
        "keywords": ["antacid", "gelusil", "digene", "mucaine", "sucralfate", "famotidine", "ranitidine"],
        "canonical_name": "Antacid / Acid Neutralizer",
        "generic_name": "Alginate / Antacid Suspension",
        "category": "Digestive & Acidity Care",
        "type": "Syrup",
        "route": "Oral (By Mouth)",
        "default_dosage": "10 ml (2 tsp)",
        "default_frequency": "Twice daily (1-0-1)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": True},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "5 Days",
        "purpose": "Quickly soothes heartburn, indigestion, and stomach irritation",
        "caution": "Shake bottle well; keep a 2-hour gap from other oral antibiotics or iron tablets.",
        "instructions": "Take 30 minutes after meals or at bedtime for acid reflux relief.",
    },
    {
        "keywords": ["amoxicillin", "augmentin", "mox", "clav", "azithromycin", "azithral", "azee", "cefixime", "taxim", "ciprofloxacin", "ciplox", "doxycycline", "nitrofurantoin", "metronidazole", "flagyl"],
        "canonical_name": "Amoxicillin-Clavulanate 625mg",
        "generic_name": "Clinician-Prescribed Antibiotic",
        "category": "Cause-Specific Antimicrobial",
        "type": "Tablet",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Tablet",
        "default_frequency": "Twice daily (1-0-1)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": True},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "5 Days",
        "purpose": "Treats bacterial infection — prescribed specifically for this illness",
        "caution": "Complete the full prescribed duration even if symptoms improve early. Never use leftover antibiotics or share with others.",
        "instructions": "Take evenly spaced after meals; drink plenty of fluids.",
    },
    {
        "keywords": ["cetirizine", "okacet", "levocetirizine", "montair", "montelukast", "allegra", "fexofenadine", "atarax", "avil"],
        "canonical_name": "Levocetirizine / Montelukast",
        "generic_name": "Antihistamine / Allergy Control",
        "category": "Allergy & Airway Symptom Relief",
        "type": "Tablet",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Tablet",
        "default_frequency": "Once daily at Night (0-0-1)",
        "default_timing": {"morning": False, "afternoon": False, "evening": False, "night": True},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "5 Days",
        "purpose": "Calms sneezing, runny nose, hives, itching, and airway allergies",
        "caution": "May cause mild drowsiness; avoid driving or operating heavy machinery after taking.",
        "instructions": "Take at night after dinner with water.",
    },
    {
        "keywords": ["budecort", "budesonide", "salbutamol", "asthalin", "foracort", "seroflo", "duolin", "inhaler", "levosalbutamol", "acebrophylline", "phylline"],
        "canonical_name": "Inhaled Bronchodilator / Steroid Inhaler",
        "generic_name": "Airway Reliever / Controller Inhaler",
        "category": "Respiratory Airway Therapy",
        "type": "Inhaler",
        "route": "Inhalation",
        "default_dosage": "2 Puffs",
        "default_frequency": "Twice daily (Morning & Night)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": True},
        "default_meal_relation": "BEFORE_FOOD",
        "default_duration": "14 Days",
        "purpose": "Opens narrowed breathing airways and calms chest tightness or wheezing",
        "caution": "Always rinse your mouth and spit out water after steroid inhalers to prevent oral thrush; follow proper spacer technique.",
        "instructions": "Inhale slowly and hold breath for 10 seconds, then rinse mouth with plain water.",
    },
    {
        "keywords": ["telmisartan", "telma", "amlodipine", "amlong", "losartan", "enalapril", "metoprolol", "atenolol", "clopidogrel", "ecosprin", "aspirin", "atorvastatin", "atorva", "rosuvastatin"],
        "canonical_name": "Telmisartan / Cardiovascular Therapy",
        "generic_name": "Cardiovascular / BP / Lipid Regimen",
        "category": "Heart & Blood Pressure Control",
        "type": "Tablet",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Tablet",
        "default_frequency": "Once daily (1-0-0)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": False},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "30 Days",
        "purpose": "Controls blood pressure, protects heart vessels, and stabilizes cholesterol",
        "caution": "Never start or stop blood thinners or blood-pressure medicines abruptly without consulting your doctor.",
        "instructions": "Take at the same time daily and monitor blood pressure periodically.",
    },
    {
        "keywords": ["metformin", "glycomet", "glimepiride", "amaryl", "sitagliptin", "januvia", "insulin", "vildagliptin", "dapagliflozin"],
        "canonical_name": "Metformin ER 500mg",
        "generic_name": "Blood Glucose Management",
        "category": "Endocrine / Diabetes Control",
        "type": "Tablet",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Tablet (500mg)",
        "default_frequency": "Twice daily (1-0-1)",
        "default_timing": {"morning": True, "afternoon": False, "evening": False, "night": True},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "30 Days",
        "purpose": "Helps keep fasting and after-meal blood sugar within target range",
        "caution": "Do not skip meals after taking glucose-lowering tablets or insulin; watch for shakiness/sweating (low sugar).",
        "instructions": "Take immediately with or right after meals unless prescribed otherwise.",
    },
    {
        "keywords": ["ors", "electral", "ondansetron", "emeset", "vomikind", "domperidone", "loperamide"],
        "canonical_name": "Oral Rehydration Solution (ORS)",
        "generic_name": "Fluid & Electrolyte Replacement",
        "category": "Digestive & Hydration Care",
        "type": "Powder / Liquid",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Sachet in 1L clean water",
        "default_frequency": "Frequent sips through the day",
        "default_timing": {"morning": True, "afternoon": True, "evening": True, "night": False},
        "default_meal_relation": "WITH_FOOD",
        "default_duration": "3 Days",
        "purpose": "Restores water and essential salts lost during diarrhoea or vomiting",
        "caution": "Seek urgent medical care if there is blood in stool, high fever, severe belly pain, or inability to keep fluids down.",
        "instructions": "Sip slowly in small amounts throughout the day.",
    },
    {
        "keywords": ["lubricant", "carboxymethylcellulose", "refresh", "systane", "eye drop", "moxifloxacin drop", "tobramycin", "timolol"],
        "canonical_name": "Ophthalmic Eye Drops",
        "generic_name": "Prescribed Eye Drop Solution",
        "category": "Ophthalmic Care",
        "type": "Eye Drops",
        "route": "Ophthalmic (Into Eye)",
        "default_dosage": "1 Drop",
        "default_frequency": "Three times daily",
        "default_timing": {"morning": True, "afternoon": True, "evening": False, "night": True},
        "default_meal_relation": "ANYTIME",
        "default_duration": "7 Days",
        "purpose": "Soothes ocular irritation or treats diagnosed eye infection under specialist care",
        "caution": "Never use leftover or steroid eye drops without an eye exam. Remove contact lenses before applying.",
        "instructions": "Wash hands, instill 1 drop into lower eyelid pocket without touching tip to eye.",
    },
    {
        "keywords": ["iron", "ferrous", "folic", "folate", "b12", "methylcobalamin", "shelcal", "calcium", "vitamin d3", "becozinc", "multivitamin", "zinc"],
        "canonical_name": "Targeted Supplement / Vitamin",
        "generic_name": "Confirmed Deficiency / Recovery Supplement",
        "category": "Nutritional / Deficiency Support",
        "type": "Tablet / Capsule",
        "route": "Oral (By Mouth)",
        "default_dosage": "1 Capsule / Tablet",
        "default_frequency": "Once daily (0-1-0)",
        "default_timing": {"morning": False, "afternoon": True, "evening": False, "night": False},
        "default_meal_relation": "AFTER_FOOD",
        "default_duration": "15 Days",
        "purpose": "Restores confirmed nutritional deficiencies and supports recovery",
        "caution": "Keep iron tablets strictly out of reach of children; avoid taking calcium and iron at the exact same hour.",
        "instructions": "Take after lunch with water.",
    },
]


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def match_medicine_catalog(name: str) -> Optional[Dict[str, Any]]:
    """Find structured clinical & patient-friendly guidance for a drug or brand string."""
    nl = _normalize_text(name)
    if not nl:
        return None
    for entry in MEDICINE_KNOWLEDGE_CATALOG:
        if any(kw in nl for kw in entry["keywords"]):
            return entry
    return None


def translate_frequency_to_patient_schedule(frequency: str = "", meal_relation: str = "") -> Tuple[str, Dict[str, bool], str]:
    """Converts clinical frequency notation (1-0-1, BD, TDS, OD, HS, SOS) into patient-understandable slots."""
    fl = _normalize_text(frequency)
    ml = _normalize_text(meal_relation)

    timing = {"morning": False, "afternoon": False, "evening": False, "night": False}
    readable_parts: List[str] = []

    if re.search(r"\b1\s*[-/]\s*1\s*[-/]\s*1\b|\btds\b|\btid\b|thrice|three\s+times", fl):
        timing = {"morning": True, "afternoon": True, "evening": False, "night": True}
        readable_parts = ["Morning", "Afternoon", "Night"]
    elif re.search(r"\b1\s*[-/]\s*0\s*[-/]\s*1\b|\bbd\b|\bbid\b|twice|two\s+times", fl):
        timing = {"morning": True, "afternoon": False, "evening": False, "night": True}
        readable_parts = ["Morning", "Night"]
    elif re.search(r"\b1\s*[-/]\s*1\s*[-/]\s*1\s*[-/]\s*1\b|\bqid\b|four\s+times", fl):
        timing = {"morning": True, "afternoon": True, "evening": True, "night": True}
        readable_parts = ["Morning", "Afternoon", "Evening", "Night"]
    elif re.search(r"\b0\s*[-/]\s*0\s*[-/]\s*1\b|\bhs\b|bedtime|night", fl):
        timing = {"morning": False, "afternoon": False, "evening": False, "night": True}
        readable_parts = ["Night (Bedtime)"]
    elif re.search(r"\b0\s*[-/]\s*1\s*[-/]\s*0\b|afternoon|lunch", fl):
        timing = {"morning": False, "afternoon": True, "evening": False, "night": False}
        readable_parts = ["Afternoon"]
    elif re.search(r"\b1\s*[-/]\s*0\s*[-/]\s*0\b|\bod\b|once|morning", fl):
        timing = {"morning": True, "afternoon": False, "evening": False, "night": False}
        readable_parts = ["Morning"]
    elif re.search(r"\bsos\b|\bprn\b|as\s+needed|when\s+needed", fl):
        timing = {"morning": True, "afternoon": False, "evening": False, "night": False}
        readable_parts = ["Only When Needed (As Directed)"]
    else:
        timing = {"morning": True, "afternoon": False, "evening": False, "night": True}
        readable_parts = [frequency.strip() or "As Directed"]

    if "before" in fl or "before" in ml or re.search(r"\bac\b|\bbf\b|empty\s+stomach", fl):
        meal_code = "BEFORE_FOOD"
        meal_human = "Before Food (approx. 30 mins prior)"
    elif "with" in fl or "with" in ml:
        meal_code = "WITH_FOOD"
        meal_human = "With Food"
    elif "anytime" in ml:
        meal_code = "ANYTIME"
        meal_human = "As Directed"
    else:
        meal_code = "AFTER_FOOD"
        meal_human = "After Food"

    human_summary = f"{' • '.join(readable_parts)} ({meal_human})"
    return human_summary, timing, meal_code


class DigitalPrescriptionEngine:
    """Trained ML & Reference Engine over all 433 Health Issues + Medicine Info records."""

    _records: List[Dict[str, Any]] = []
    _safety_guide: List[Dict[str, str]] = []
    _vectorizer: Optional[FeatureUnion] = None
    _tfidf_matrix: Any = None
    _classifier: Optional[LinearSVC] = None
    _metrics: Dict[str, Any] = {}
    _loaded: bool = False

    @classmethod
    def _load_records_from_csv(cls) -> List[Dict[str, Any]]:
        if cls._records:
            return cls._records
        records: List[Dict[str, Any]] = []
        if os.path.exists(PRESCRIPTION_CSV_PATH):
            with open(PRESCRIPTION_CSV_PATH, "r", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    issue_text = (row.get("Health Issue") or "").strip()
                    if not issue_text:
                        continue
                    records.append({
                        "issue_no": int(row.get("No.") or len(records) + 1),
                        "category": (row.get("Category") or "").strip(),
                        "health_issue": issue_text,
                        "health_issue_lower": issue_text.lower(),
                        "common_symptoms": (row.get("Common / Possible Symptoms") or "").strip(),
                        "initial_care": (row.get("Initial Care / What to Do") or "").strip(),
                        "usual_treatment": (row.get("Usual Treatment / Management") or "").strip(),
                        "when_to_seek_help": (row.get("When to Seek Medical Help") or "").strip(),
                        "urgency": (row.get("Urgency") or "Depends on severity").strip(),
                        "medicine_category": (row.get("Possible medicine category (educational)") or "").strip(),
                        "common_examples": (row.get("Common medicine examples / treatment approach") or "").strip(),
                        "prescription_status": (row.get("Prescription status") or "").strip(),
                        "important_cautions": (row.get("Important cautions / avoid") or "").strip(),
                        "dose_guidance": (row.get("Dose and duration guidance") or "").strip(),
                        "record_fields_template": (row.get("Prescription record fields (clinician to complete)") or "").strip(),
                        "safety_note": (row.get("Safety note") or "").strip(),
                    })
        cls._records = records

        if os.path.exists(SAFETY_GUIDE_JSON_PATH):
            with open(SAFETY_GUIDE_JSON_PATH, "r", encoding="utf-8") as sfh:
                cls._safety_guide = json.load(sfh)
        return cls._records

    @classmethod
    def train_and_save(cls, force_retrain: bool = False) -> Dict[str, Any]:
        if cls._loaded and not force_retrain:
            return cls._metrics

        if not force_retrain and os.path.exists(PRESCRIPTION_MODEL_PATH):
            try:
                cls._load_records_from_csv()
                with open(PRESCRIPTION_MODEL_PATH, "rb") as fh:
                    artifact = pickle.load(fh)
                if len(artifact.get("records", [])) == len(cls._records) and cls._records:
                    cls._vectorizer = artifact["vectorizer"]
                    cls._tfidf_matrix = artifact["tfidf_matrix"]
                    cls._classifier = artifact["classifier"]
                    cls._metrics = artifact["metrics"]
                    cls._loaded = True
                    return cls._metrics
            except Exception as exc:
                logger.warning("Failed to load cached prescription engine model: %s", exc)

        records = cls._load_records_from_csv()
        if not records:
            raise FileNotFoundError(f"Prescription dataset missing at {PRESCRIPTION_CSV_PATH}")

        corpus: List[str] = []
        labels: List[str] = []
        for r in records:
            doc = (
                f"{r['health_issue']} {r['health_issue']} {r['category']} "
                f"{r['common_symptoms']} {r['medicine_category']} "
                f"{r['common_examples']} {r['usual_treatment']}"
            )
            corpus.append(doc)
            labels.append(r["medicine_category"] or r["category"])

        vectorizer = FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
        ])
        tfidf_matrix = vectorizer.fit_transform(corpus)

        classifier = LinearSVC(C=1.4, random_state=42)
        classifier.fit(tfidf_matrix, labels)
        train_preds = classifier.predict(tfidf_matrix)
        category_acc = round(float(accuracy_score(labels, train_preds)) * 100.0, 2)

        # Evaluate top-1 and top-3 health-issue retrieval across all 433 records
        top1_hits = 0
        top3_hits = 0
        for idx, r in enumerate(records):
            q_vec = vectorizer.transform([f"{r['health_issue']} {r['common_symptoms']}"])
            sims = cosine_similarity(q_vec, tfidf_matrix).ravel()
            top3 = np.argsort(-sims)[:3]
            if int(top3[0]) == idx:
                top1_hits += 1
            if idx in top3:
                top3_hits += 1

        metrics = {
            "total_records": len(records),
            "safety_rules": len(cls._safety_guide),
            "medicine_categories": len(set(labels)),
            "category_accuracy": category_acc,
            "top1_recall": round((top1_hits / len(records)) * 100.0, 2),
            "top3_recall": round((top3_hits / len(records)) * 100.0, 2),
            "dataset": "433 Issues + Medicine Info & Medicine Safety Guide",
        }

        os.makedirs(MODEL_DIR, exist_ok=True)
        with open(PRESCRIPTION_MODEL_PATH, "wb") as fh:
            pickle.dump(
                {
                    "records": records,
                    "vectorizer": vectorizer,
                    "tfidf_matrix": tfidf_matrix,
                    "classifier": classifier,
                    "metrics": metrics,
                },
                fh,
            )

        cls._vectorizer = vectorizer
        cls._tfidf_matrix = tfidf_matrix
        cls._classifier = classifier
        cls._metrics = metrics
        cls._loaded = True
        return metrics

    @classmethod
    def ensure_ready(cls) -> None:
        if not cls._loaded:
            cls.train_and_save(force_retrain=False)

    @classmethod
    def get_metrics(cls) -> Dict[str, Any]:
        cls.ensure_ready()
        return {**cls._metrics, "safety_guide": cls._safety_guide}

    @classmethod
    def suggest_for_issue(cls, query: str, extra_context: str = "") -> Dict[str, Any]:
        """Match a patient condition/diagnosis/symptoms to the trained 433-issue medicine guide."""
        cls.ensure_ready()
        q_text = f"{query or ''} {extra_context or ''}".strip()
        if not q_text:
            q_text = "Fever"

        ql = q_text.lower()
        exact_idx = None
        best_len = 0
        for idx, r in enumerate(cls._records):
            hi = r["health_issue_lower"]
            if hi == ql.strip():
                exact_idx = idx
                break
            if hi in ql and len(hi) > best_len:
                exact_idx = idx
                best_len = len(hi)

        q_vec = cls._vectorizer.transform([q_text])
        sims = cosine_similarity(q_vec, cls._tfidf_matrix).ravel()
        top_indices = list(np.argsort(-sims)[:5])

        best_idx = exact_idx if exact_idx is not None else int(top_indices[0])
        matched = cls._records[best_idx]
        predicted_med_cat = str(cls._classifier.predict(q_vec)[0])

        # Also extract relevant example starter medications for doctor authoring convenience
        example_text = f"{matched['common_examples']} {matched['health_issue']}".lower()
        suggested_starters: List[Dict[str, Any]] = []
        seen_names = set()
        for entry in MEDICINE_KNOWLEDGE_CATALOG:
            if any(kw in example_text for kw in entry["keywords"]):
                cname = entry["canonical_name"]
                if cname not in seen_names:
                    seen_names.add(cname)
                    suggested_starters.append({
                        "name": entry["canonical_name"],
                        "generic": entry["generic_name"],
                        "type": entry["type"],
                        "route": entry["route"],
                        "dosage": entry["default_dosage"],
                        "frequency": entry["default_frequency"],
                        "timing": entry["default_timing"],
                        "meal_relation": entry["default_meal_relation"],
                        "duration": entry["default_duration"],
                        "purpose": entry["purpose"],
                        "caution": entry["caution"],
                        "instructions": entry["instructions"],
                    })

        return {
            "issue_no": matched["issue_no"],
            "health_issue": matched["health_issue"],
            "category": matched["category"],
            "urgency": matched["urgency"],
            "predicted_medicine_category": predicted_med_cat,
            "medicine_category": matched["medicine_category"],
            "common_examples": matched["common_examples"],
            "prescription_status": matched["prescription_status"],
            "important_cautions": matched["important_cautions"],
            "dose_guidance": matched["dose_guidance"],
            "record_fields_template": matched["record_fields_template"],
            "usual_treatment": matched["usual_treatment"],
            "initial_care": matched["initial_care"],
            "when_to_seek_help": matched["when_to_seek_help"],
            "safety_note": matched["safety_note"],
            "starter_medications": suggested_starters[:4],
            "related_matches": [
                {
                    "issue_no": cls._records[i]["issue_no"],
                    "health_issue": cls._records[i]["health_issue"],
                    "medicine_category": cls._records[i]["medicine_category"],
                    "prescription_status": cls._records[i]["prescription_status"],
                }
                for i in top_indices[:4]
                if i != best_idx
            ],
        }

    @classmethod
    def enrich_prescription_payload(cls, rx_dict: Dict[str, Any], symptoms: str = "") -> Dict[str, Any]:
        """Enrich any digital prescription dictionary with plain-language patient explanations & dataset safety context."""
        cls.ensure_ready()
        diag = str(rx_dict.get("diagnosis") or "").strip()
        match = cls.suggest_for_issue(diag or symptoms or "General Consultation", symptoms)

        enriched_meds: List[Dict[str, Any]] = []
        collected_cautions: List[str] = []
        for med in rx_dict.get("medications") or []:
            m_copy = dict(med)
            cat_hit = match_medicine_catalog(f"{m_copy.get('name', '')} {m_copy.get('brand', '')}")
            human_sched, inferred_timing, meal_code = translate_frequency_to_patient_schedule(
                m_copy.get("frequency", ""), m_copy.get("meal_relation", "")
            )
            if not m_copy.get("timing"):
                m_copy["timing"] = cat_hit["default_timing"] if cat_hit and not m_copy.get("frequency") else inferred_timing
            if not m_copy.get("meal_relation"):
                m_copy["meal_relation"] = cat_hit["default_meal_relation"] if cat_hit and not m_copy.get("frequency") else meal_code
            if not m_copy.get("route"):
                m_copy["route"] = cat_hit["route"] if cat_hit else "Oral (By Mouth)"
            if not m_copy.get("type"):
                m_copy["type"] = cat_hit["type"] if cat_hit else "Tablet"
            if not m_copy.get("purpose"):
                m_copy["purpose"] = cat_hit["purpose"] if cat_hit else (m_copy.get("instructions") or "Supports clinical recovery as prescribed")
            if not m_copy.get("patient_schedule_label"):
                m_copy["patient_schedule_label"] = human_sched
            if cat_hit and cat_hit["caution"] not in collected_cautions:
                collected_cautions.append(cat_hit["caution"])
            enriched_meds.append(m_copy)

        dataset_caution = match.get("important_cautions") or ""
        if dataset_caution and dataset_caution not in collected_cautions:
            collected_cautions.insert(0, dataset_caution)

        out = dict(rx_dict)
        out["medications"] = enriched_meds
        out.setdefault("patient_plain_summary", match.get("usual_treatment") or "Follow your doctor's prescribed medicine schedule and complete the review.")
        out.setdefault("cautions", " ".join(collected_cautions[:2]))
        out.setdefault("when_to_seek_help", match.get("when_to_seek_help") or "Seek urgent medical care (Call 112 / 108) for severe breathing trouble, chest pain, fainting, severe bleeding, or rapid worsening.")
        out.setdefault("medicine_category", match.get("medicine_category"))
        out.setdefault("prescription_status", match.get("prescription_status"))
        out.setdefault("safety_note", match.get("safety_note") or "Take only medicines prescribed by a licensed clinician.")
        return out
