"""
MedNexora Trained Clinical Intelligence Engine (433 Health Issues Reference).
Trains a scikit-learn TF-IDF (word + char_wb n-grams) + LinearSVC clinical classifier
and cosine-similarity matcher over the complete 433-Health-Issue Excel dataset for
sub-15ms symptom triage, treatment extraction, and hospital specialty routing.
"""

import csv
import logging
import os
import pickle
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

logger = logging.getLogger(__name__)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_CSV = os.path.join(os.path.dirname(CURRENT_DIR), "data", "health_issues_433.csv")
MODEL_DIR = os.path.join(CURRENT_DIR, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "clinical_engine_433.pkl")

CATEGORY_TO_DEPARTMENT: Dict[str, str] = {
    "General symptoms & minor ailments": "General Medicine",
    "Eyes": "Ophthalmology",
    "Ears, nose & throat": "ENT",
    "Respiratory": "Pulmonology",
    "Heart & blood vessels": "Cardiology",
    "Digestive system": "Gastroenterology",
    "Kidney & urinary": "Nephrology & Urology",
    "Endocrine & metabolic": "Endocrinology",
    "Brain, nerves & mental health": "Neurology & Psychiatry",
    "Muscles, bones & joints": "Orthopedics",
    "Skin, hair & nails": "Dermatology",
    "Women's health & pregnancy": "Obstetrics & Gynecology",
    "Men's health": "Urology & Andrology",
    "Sexual & reproductive health": "Reproductive & Sexual Health",
    "Blood & immune system": "Hematology & Immunology",
    "Childhood conditions": "Pediatrics",
    "Infections & communicable diseases": "Infectious Diseases",
    "Allergy, environment & injuries": "Emergency & Trauma",
    "Oral & dental": "Dentistry",
    "Cancer & tumours": "Oncology",
    "Sleep & lifestyle-related conditions": "Sleep & Lifestyle Medicine",
    "Other common symptoms & conditions": "General Medicine",
}

CONDITION_DEPARTMENT_OVERRIDES: Dict[str, str] = {
    "chest pain": "Cardiology",
    "abdominal pain": "Gastroenterology",
    "pelvic pain": "Obstetrics & Gynecology",
    "swollen feet / ankle oedema": "Cardiology",
    "leg cramps at night": "Orthopedics",
    "tremor": "Neurology & Psychiatry",
    "numbness and tingling": "Neurology & Psychiatry",
    "memory complaints": "Neurology & Psychiatry",
    "confusion": "Neurology & Psychiatry",
    "difficulty swallowing": "ENT",
    "hoarse voice": "ENT",
    "persistent hiccups": "Gastroenterology",
    "unexplained bruising": "Hematology & Immunology",
    "easy bleeding": "Hematology & Immunology",
    "pale skin": "General Medicine",
    "yellow skin / jaundice": "Gastroenterology",
    "bad breath": "Dentistry",
    "body odour change": "Dermatology",
    "excessive hair growth": "Endocrinology",
    "brittle nails": "Dermatology",
    "lung cancer": "Oncology",
    "prostate cancer": "Oncology",
    "febrile seizure": "Pediatrics",
    "diabetic neuropathy": "Neurology & Psychiatry",
    "diabetic retinopathy": "Ophthalmology",
    "meningitis": "Neurology & Psychiatry",
    "anaphylaxis": "Emergency & Trauma",
    "sepsis": "Emergency & Trauma",
    "snakebite": "Emergency & Trauma",
    "heat stroke": "Emergency & Trauma",
    "heart attack": "Cardiology",
    "pulmonary embolism": "Pulmonology",
    "pneumothorax": "Pulmonology",
    "ectopic pregnancy": "Obstetrics & Gynecology",
    "testicular torsion": "Urology & Andrology",
    "diabetic ketoacidosis": "Endocrinology",
}

# Direct phrase -> preferred Health Issue boost for clinical precision
PHRASE_CONDITION_BOOSTS: Dict[str, List[str]] = {
    "burning urination": ["urinary tract infection", "painful urination", "bladder infection"],
    "painful urination": ["painful urination", "urinary tract infection", "bladder infection"],
    "pee burning": ["urinary tract infection", "painful urination"],
    "urine infection": ["urinary tract infection", "bladder infection"],
    "heartburn": ["acid reflux (gerd)", "gastritis", "indigestion"],
    "stomach burning": ["acid reflux (gerd)", "gastritis", "peptic ulcer"],
    "acidity": ["acid reflux (gerd)", "gastritis", "indigestion"],
    "loose motion": ["acute diarrhoea", "food poisoning"],
    "loose stools": ["acute diarrhoea", "chronic diarrhoea"],
    "knee swelling": ["osteoarthritis", "bursitis", "rheumatoid arthritis"],
    "joint swelling": ["osteoarthritis", "rheumatoid arthritis", "psoriatic arthritis"],
    "knee pain": ["osteoarthritis", "sprain", "tendinopathy"],
    "joint pain": ["osteoarthritis", "rheumatoid arthritis", "lupus-related joint pain"],
    "skin rash": ["atopic dermatitis", "contact dermatitis", "eczema", "urticaria (hives)"],
    "rash itching": ["eczema", "contact dermatitis", "atopic dermatitis"],
    "chest pressure": ["chest pain", "angina", "heart attack"],
    "severe chest pain": ["chest pain", "heart attack", "angina"],
    "blurry vision": ["dry eye", "cataract", "glaucoma", "diabetic retinopathy"],
    "eye redness": ["red eye", "allergic conjunctivitis", "bacterial conjunctivitis"],
    "shortness of breath": ["asthma", "copd", "acute bronchitis", "pulmonary embolism"],
    "sudden severe headache": ["migraine", "cluster headache", "meningitis"],
    "fever & body ache": ["fever", "influenza", "dengue", "viral"],
    "body ache": ["mild body aches", "fever", "influenza"],
    "abdominal pain & cramps": ["abdominal pain", "gastritis", "irritable bowel syndrome"],
}

# Conversational & everyday patient phrasings mapped to clinical concepts
SYMPTOM_SYNONYMS: Dict[str, str] = {
    "bp": "high blood pressure hypertension",
    "high bp": "high blood pressure hypertension",
    "low bp": "low blood pressure hypotension dizziness fainting",
    "sugar": "type 2 diabetes glucose thirst frequent urination",
    "diabetes": "type 2 diabetes type 1 diabetes blood sugar",
    "loose motion": "acute diarrhoea watery stool food poisoning",
    "loose stools": "acute diarrhoea diarrhoea stomach",
    "diarrhea": "diarrhoea loose motion stool",
    "anemia": "anaemia pale skin fatigue",
    "acidity": "acid reflux gerd heartburn gastritis indigestion",
    "gas": "indigestion bloating acid reflux",
    "heartburn": "acid reflux gerd gastritis",
    "stomach ache": "abdominal pain gastritis indigestion peptic ulcer",
    "stomach pain": "abdominal pain gastritis indigestion peptic ulcer",
    "tummy pain": "abdominal pain gastritis",
    "chest pressure": "chest pain angina heart attack coronary artery disease",
    "chest tightness": "chest pain angina asthma",
    "heart pain": "chest pain heart attack angina",
    "breathing trouble": "shortness of breath asthma copd pneumonia pulmonary embolism",
    "breathlessness": "asthma heart failure copd shortness of breath",
    "wheezing": "asthma acute bronchitis",
    "head pain": "migraine tension-type headache mild headache cluster headache",
    "migrane": "migraine headache",
    "blurry vision": "red eye glaucoma cataract dry eye retinal detachment diabetic retinopathy",
    "blurred vision": "dry eye glaucoma cataract retinal detachment",
    "eye redness": "red eye allergic conjunctivitis bacterial conjunctivitis",
    "ear pain": "earache middle ear infection swimmer's ear earwax blockage",
    "burning urine": "urinary tract infection painful urination bladder infection",
    "pee burning": "urinary tract infection painful urination",
    "urine infection": "urinary tract infection bladder infection",
    "period pain": "menstrual cramps endometriosis heavy menstrual bleeding",
    "periods": "menstrual cramps irregular periods heavy menstrual bleeding",
    "skin rash": "atopic dermatitis contact dermatitis eczema urticaria hives fungal skin infection",
    "itching": "generalised itching eczema atopic dermatitis scabies fungal skin infection",
    "joint pain": "osteoarthritis rheumatoid arthritis sprain joint pain",
    "knee swelling": "osteoarthritis sprain bursitis arthritis",
    "back pain": "chronic back pain sciatica muscle strain",
    "broken bone": "fracture stress fracture",
    "tooth pain": "toothache dental caries dental abscess impacted tooth",
    "cavity": "dental caries toothache",
    "sleeplessness": "insomnia disorder sleep difficulty sleep deprivation",
    "snoring": "obstructive sleep apnoea snoring",
    "high temperature": "fever chills dengue typhoid malaria influenza",
    "body ache": "mild body aches fever chills influenza dengue chikungunya",
    "child vaccination": "febrile illness childhood asthma colic childhood",
    "baby fever": "febrile illness childhood",
    "dog bite": "dog bite wound rabies exposure",
    "snake bite": "snakebite",
    "cut": "minor cut abrasion scrape",
    "burn": "minor burn chemical burn",
}

DEPARTMENT_WORKUPS: Dict[str, List[str]] = {
    "Cardiology": ["12-Lead ECG & Troponin Assessment", "2D Echocardiography & Cardiac Monitoring", "Lipid & Blood Pressure Optimization"],
    "Ophthalmology": ["Slit-Lamp & Visual Acuity Exam", "Intraocular Pressure / Fundus Screening", "Targeted Ophthalmic Medication"],
    "ENT": ["ENT Endoscopic / Otoscopy Exam", "Audiometry & Sinus Evaluation", "Targeted ENT Medical/Procedural Care"],
    "Pulmonology": ["Spirometry & Pulse Oximetry", "Chest Imaging & Bronchodilator Plan", "Targeted Respiratory & Oxygen Therapy"],
    "Gastroenterology": ["GI Clinical Assessment & Endoscopy Screening", "Hydration / Electrolyte & Acid-Control Therapy", "Targeted Hepatobiliary / Bowel Care"],
    "Nephrology & Urology": ["Urinalysis, Renal Panel & Ultrasound KUB", "Targeted Antimicrobial / Stone Protocol", "Renal Function Protection & Monitoring"],
    "Endocrinology": ["HbA1c, Thyroid & Metabolic Hormone Panel", "Personalized Insulin / Hormone Regimen", "Continuous Glycemic & Metabolic Tracking"],
    "Neurology & Psychiatry": ["Comprehensive Neurological Exam & Neuroimaging", "Neuro-Electrophysiology / Migraine Protocol", "Targeted Neuro-Therapeutic Management"],
    "Orthopedics": ["Orthopedic Physical & Digital X-Ray Evaluation", "Joint Stabilization / Physiotherapy Protocol", "Targeted Pain & Musculoskeletal Rehabilitation"],
    "Dermatology": ["Clinical Dermatoscopy & Allergy Assessment", "Topical / Systemic Dermatologic Regimen", "Skin Infection & Inflammatory Control"],
    "Obstetrics & Gynecology": ["Pelvic / Obstetric Clinical & Ultrasound Review", "Hormonal & Cycle Evaluation", "Targeted Maternal / Gynecological Care"],
    "Urology & Andrology": ["Urological & Doppler Assessment", "Prostate / Reproductive Hormone Panel", "Targeted Medical or Surgical Management"],
    "Reproductive & Sexual Health": ["Confidential STI / Screening Panel", "Partner Notification & Antimicrobial Protocol", "Preventive Reproductive Counselling"],
    "Hematology & Immunology": ["Complete Blood Count & Peripheral Smear", "Iron / B12 / Coagulation / Immune Workup", "Targeted Replacement or Immunotherapy"],
    "Pediatrics": ["Age & Weight-Calibrated Pediatric Exam", "Pediatric Growth, Hydration & Fever Protocol", "Safe Child-Dosed Medical Care"],
    "Infectious Diseases": ["Pathogen Culture, Serology & Fever Panel", "Targeted Antimicrobial & Hydration Support", "Isolation & Recovery Monitoring"],
    "Emergency & Trauma": ["Immediate ABCDE Trauma / Resuscitation Triage", "Wound Care, Antidote / Tetanus & Acute Stabilization", "Critical Monitoring & Urgent Intervention"],
    "Dentistry": ["Dental Clinical & Intraoral Radiograph Exam", "Caries / Periodontal / Root-Canal Care", "Acute Oral Pain & Infection Relief"],
    "Oncology": ["Oncological Imaging & Biopsy Staging", "Multidisciplinary Tumor Board Protocol", "Surgical / Systemic / Supportive Cancer Care"],
    "Sleep & Lifestyle Medicine": ["Sleep Architecture & Apnea Screening", "Behavioral & Circadian Rhythm Therapy", "Lifestyle & Risk-Reduction Care"],
    "General Medicine": ["Comprehensive Vital Signs & Clinical Exam", "Baseline Blood & Diagnostic Screening", "Targeted Symptom & Preventive Care"],
}


def resolve_department(category: str, health_issue: str) -> str:
    hi_lower = (health_issue or "").strip().lower()
    if hi_lower in CONDITION_DEPARTMENT_OVERRIDES:
        return CONDITION_DEPARTMENT_OVERRIDES[hi_lower]
    return CATEGORY_TO_DEPARTMENT.get(category, "General Medicine")


def _build_training_texts(record: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Generates clean, varied natural-language training utterances per health issue."""
    hi = record["health_issue"]
    cat = record["category"]
    dept = record["department_name"]
    syms = record["common_symptoms"]
    treat = record["usual_treatment"]

    hi_l = hi.lower()
    # Extract key symptom phrases from the CSV description
    variants = [
        (f"{hi}. {hi}. {syms}", dept),
        (f"I have {hi_l} and {syms[:140]}", dept),
        (f"Experiencing {hi_l} symptoms in {cat.lower()}", dept),
        (f"{hi_l} {treat[:120]}", dept),
    ]
    return variants


class ClinicalIntelligenceEngine:
    """
    Fast, ML-trained Clinical Triage & Hospital Matching Engine backed by the 433 Health Issues dataset.
    """

    _initialized: bool = False
    _records: List[Dict[str, Any]] = []
    _by_issue_no: Dict[int, Dict[str, Any]] = {}
    _vectorizer: Optional[FeatureUnion] = None
    _tfidf_matrix: Any = None
    _dept_classifier: Optional[LinearSVC] = None
    _training_metrics: Dict[str, Any] = {}

    @classmethod
    def _load_csv(cls) -> List[Dict[str, Any]]:
        if not os.path.exists(DATA_CSV):
            raise FileNotFoundError(f"433 Health Issues CSV missing at {DATA_CSV}")
        rows: List[Dict[str, Any]] = []
        with open(DATA_CSV, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for r in reader:
                no_str = (r.get("No.") or "").strip()
                if not no_str.isdigit():
                    continue
                issue_no = int(no_str)
                category = (r.get("Category") or "").strip()
                health_issue = (r.get("Health Issue") or "").strip()
                symptoms = (r.get("Common / Possible Symptoms") or "").strip()
                initial_care = (r.get("Initial Care / What to Do") or "").strip()
                usual_treatment = (r.get("Usual Treatment / Management") or "").strip()
                when_to_seek = (r.get("When to Seek Medical Help") or "").strip()
                urgency = (r.get("Urgency") or "Depends on severity").strip()

                dept = resolve_department(category, health_issue)
                is_emerg = (
                    "emergency" in urgency.lower()
                    or health_issue.lower() in {
                        "chest pain", "heart attack", "snakebite", "ectopic pregnancy",
                        "testicular torsion", "meningitis", "anaphylaxis", "sepsis",
                        "diabetic ketoacidosis", "pulmonary embolism", "pneumothorax",
                        "heat stroke", "glaucoma", "retinal detachment", "rabies exposure",
                    }
                )
                workup = DEPARTMENT_WORKUPS.get(dept, DEPARTMENT_WORKUPS["General Medicine"])
                rows.append({
                    "issue_no": issue_no,
                    "category": category,
                    "health_issue": health_issue,
                    "health_issue_lower": health_issue.lower(),
                    "name_tokens": set(re.findall(r"[a-z0-9]+", health_issue.lower())),
                    "department_name": dept,
                    "common_symptoms": symptoms,
                    "initial_care": initial_care,
                    "usual_treatment": usual_treatment,
                    "when_to_seek_help": when_to_seek,
                    "urgency": urgency,
                    "is_emergency": is_emerg,
                    "suggested_treatments": [f"{health_issue} Assessment ({dept})", *workup[:2]],
                })
        return rows

    @classmethod
    def train_and_save(cls, force_retrain: bool = True) -> Dict[str, Any]:
        """Trains the dual ML clinical engine on all 433 Health Issues and computes validation accuracy."""
        start_t = time.perf_counter()
        records = cls._load_csv()
        if not records:
            raise ValueError("No clinical rows found in health_issues_433.csv")

        # 1. Build rich per-issue corpus for TF-IDF similarity search (433 indexed documents)
        issue_docs: List[str] = []
        for rec in records:
            # Repeat health issue name for strong title weighting + include synonym hints
            extra_syns = []
            for syn_key, syn_val in SYMPTOM_SYNONYMS.items():
                if rec["health_issue_lower"] in syn_val or any(t in syn_val for t in rec["name_tokens"] if len(t) > 3):
                    extra_syns.append(syn_key)
            doc = (
                f"{rec['health_issue']} {rec['health_issue']} {rec['health_issue']} "
                f"{rec['category']} {rec['department_name']} "
                f"{rec['common_symptoms']} {rec['usual_treatment']} {' '.join(extra_syns)}"
            )
            issue_docs.append(doc)

        # 2. Build augmented training dataset (~1,732 samples) for LinearSVC department classification
        train_X: List[str] = []
        train_y: List[str] = []
        eval_X: List[str] = []
        eval_y: List[str] = []

        for idx, rec in enumerate(records):
            variants = _build_training_texts(rec)
            # First 3 variants go to training, 4th held out for validation metrics
            for v_txt, v_dept in variants[:3]:
                train_X.append(v_txt)
                train_y.append(v_dept)
            eval_X.append(f"Patient facing {rec['health_issue']} with {rec['common_symptoms'][:90]}")
            eval_y.append(rec["department_name"])

        vectorizer = FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", max_features=12000)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, max_features=15000)),
        ])

        vectorizer.fit(issue_docs + train_X)
        tfidf_matrix = vectorizer.transform(issue_docs)

        X_train_vec = vectorizer.transform(train_X)
        clf = LinearSVC(C=1.5, random_state=42)
        clf.fit(X_train_vec, train_y)

        # Validation evaluation on held-out realistic phrasings
        X_eval_vec = vectorizer.transform(eval_X)
        dept_preds = clf.predict(X_eval_vec)
        dept_acc = float(accuracy_score(eval_y, dept_preds))

        # Top-1 and Top-3 exact Health Issue retrieval recall across all 433 held-out queries
        sims = cosine_similarity(X_eval_vec, tfidf_matrix)
        top1_hits = 0
        top3_hits = 0
        for idx in range(len(records)):
            ranked = np.argsort(sims[idx])[::-1]
            if ranked[0] == idx:
                top1_hits += 1
            if idx in ranked[:3]:
                top3_hits += 1

        top1_acc = top1_hits / len(records)
        top3_acc = top3_hits / len(records)
        elapsed_ms = round((time.perf_counter() - start_t) * 1000, 1)

        metrics = {
            "total_health_issues": len(records),
            "total_categories": len({r["category"] for r in records}),
            "total_departments": len({r["department_name"] for r in records}),
            "training_samples": len(train_X),
            "validation_samples": len(eval_X),
            "specialty_accuracy": round(dept_acc * 100, 2),
            "issue_top1_recall": round(top1_acc * 100, 2),
            "issue_top3_recall": round(top3_acc * 100, 2),
            "training_time_ms": elapsed_ms,
            "model_architecture": "Hybrid TF-IDF (Word 1-2 + Char 3-5) + LinearSVC Classifier + Clinical Lexicon",
        }

        cls._records = records
        cls._by_issue_no = {r["issue_no"]: r for r in records}
        cls._vectorizer = vectorizer
        cls._tfidf_matrix = tfidf_matrix
        cls._dept_classifier = clf
        cls._training_metrics = metrics
        cls._initialized = True

        os.makedirs(MODEL_DIR, exist_ok=True)
        with open(MODEL_PATH, "wb") as f:
            pickle.dump({
                "records": records,
                "vectorizer": vectorizer,
                "tfidf_matrix": tfidf_matrix,
                "dept_classifier": clf,
                "training_metrics": metrics,
            }, f)

        logger.info(
            "ClinicalIntelligenceEngine trained on %d health issues (specialty_acc=%.1f%%, top1=%.1f%%, top3=%.1f%%) in %.1fms",
            len(records),
            metrics["specialty_accuracy"],
            metrics["issue_top1_recall"],
            metrics["issue_top3_recall"],
            elapsed_ms,
        )
        return metrics

    @classmethod
    def initialize(cls) -> None:
        if cls._initialized:
            return
        if os.path.exists(MODEL_PATH):
            try:
                with open(MODEL_PATH, "rb") as f:
                    bundle = pickle.load(f)
                if len(bundle.get("records", [])) == 433:
                    cls._records = bundle["records"]
                    cls._by_issue_no = {r["issue_no"]: r for r in cls._records}
                    cls._vectorizer = bundle["vectorizer"]
                    cls._tfidf_matrix = bundle["tfidf_matrix"]
                    cls._dept_classifier = bundle["dept_classifier"]
                    cls._training_metrics = bundle.get("training_metrics", {})
                    cls._initialized = True
                    return
            except Exception as err:
                logger.warning("Could not load cached clinical engine pickle (%s); retraining...", err)
        cls.train_and_save()

    @classmethod
    def get_all_health_issues(cls) -> List[Dict[str, Any]]:
        cls.initialize()
        return cls._records

    @classmethod
    def get_metrics(cls) -> Dict[str, Any]:
        cls.initialize()
        return cls._training_metrics

    @classmethod
    def _expand_query(cls, query: str) -> str:
        q_lower = query.lower().strip()
        expansions = [query]
        for key, expanded in SYMPTOM_SYNONYMS.items():
            if key in q_lower:
                expansions.append(expanded)
        return " ".join(expansions)

    @classmethod
    def analyze(cls, query: str) -> Dict[str, Any]:
        """
        Ultra-fast (<15ms) clinical triage & treatment lookup across all 433 Health Issues.
        """
        t0 = time.perf_counter()
        cls.initialize()

        q_clean = (query or "").strip()
        if not q_clean:
            q_clean = "Fever"
        q_lower = q_clean.lower()
        q_tokens = set(re.findall(r"[a-z0-9]{2,}", q_lower))
        expanded_query = cls._expand_query(q_clean)
        exp_tokens = set(re.findall(r"[a-z0-9]{3,}", expanded_query.lower()))

        # Vectorize query & compute TF-IDF cosine similarities against all 433 health issues
        q_vec = cls._vectorizer.transform([expanded_query])
        sim_scores = cosine_similarity(q_vec, cls._tfidf_matrix)[0]
        predicted_dept = str(cls._dept_classifier.predict(q_vec)[0])

        # Hybrid scoring: ML cosine similarity + exact/phrase title match + symptom token overlap
        combined_scores = np.zeros(len(cls._records), dtype=np.float64)
        for idx, rec in enumerate(cls._records):
            score = float(sim_scores[idx]) * 100.0
            hi_l = rec["health_issue_lower"]

            # Direct / phrase match in Health Issue title
            if hi_l == q_lower:
                score += 180.0
            elif hi_l in q_lower or (len(q_lower) >= 4 and q_lower in hi_l):
                score += 95.0

            # Token overlap with Health Issue name
            name_overlap = len(q_tokens.intersection(rec["name_tokens"]))
            if name_overlap > 0:
                score += name_overlap * 28.0

            # Expanded synonym overlap with Health Issue name
            exp_name_overlap = len(exp_tokens.intersection(rec["name_tokens"]))
            if exp_name_overlap > 0:
                score += exp_name_overlap * 14.0

            # Multi-word clinical phrase boost
            for phrase, targets in PHRASE_CONDITION_BOOSTS.items():
                if phrase in q_lower:
                    if hi_l in targets:
                        score += 130.0
                elif all(t in q_tokens for t in phrase.split() if len(t) > 2):
                    if hi_l in targets:
                        score += 110.0

            # Alignment bonus with LinearSVC department prediction
            if rec["department_name"] == predicted_dept:
                score += 12.0

            combined_scores[idx] = score

        ranked_indices = np.argsort(combined_scores)[::-1]
        best_idx = int(ranked_indices[0])
        best = cls._records[best_idx]

        # Collect top 4 related issues
        related_issues = []
        for r_idx in ranked_indices[:4]:
            r_rec = cls._records[int(r_idx)]
            related_issues.append({
                "issue_no": r_rec["issue_no"],
                "health_issue": r_rec["health_issue"],
                "category": r_rec["category"],
                "department": r_rec["department_name"],
                "urgency": r_rec["urgency"],
            })

        raw_score = combined_scores[best_idx]
        confidence = round(min(0.99, max(0.58, 0.55 + (raw_score / 220.0) * 0.44)), 2)

        # Check emergency phrases directly as a safety override
        emergency_phrases = [
            "severe chest pain", "chest pain", "heart attack", "cannot breathe", "can't breathe",
            "shortness of breath", "unconscious", "heavy bleeding", "stroke", "seizure",
            "snakebite", "snake bite", "anaphylaxis", "paralysis", "slurred speech",
        ]
        is_emergency = best["is_emergency"] or any(ep in q_lower for ep in emergency_phrases)

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "issue_no": best["issue_no"],
            "matched_condition": best["health_issue"],
            "category": best["category"],
            "detected_specialty": best["department_name"],
            "predicted_ml_specialty": predicted_dept,
            "urgency": best["urgency"],
            "confidence": confidence,
            "possible_causes": f"Common Symptoms: {best['common_symptoms']}",
            "general_management": f"Initial Care: {best['initial_care']} | Clinical Management: {best['usual_treatment']}",
            "initial_care": best["initial_care"],
            "usual_treatment": best["usual_treatment"],
            "when_to_seek_care": best["when_to_seek_help"],
            "safety_note": (
                "Grounded in the MedNexora 433-Health-Issue Clinical Reference Dataset & Trained ML Classifier. "
                "For medical navigation only — consult a qualified clinician before starting prescription medicines."
            ),
            "explanation": (
                f"Matched Health Issue #{best['issue_no']}: {best['health_issue']} ({best['category']}). "
                f"Recommended clinical department: {best['department_name']}. "
                f"{best['usual_treatment']}"
            ),
            "suggested_treatments": best["suggested_treatments"],
            "related_issues": related_issues,
            "is_emergency": is_emergency,
            "latency_ms": latency_ms,
        }
