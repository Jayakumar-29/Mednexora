"""
MedNexora AI Problem Analyzer Engine (Clinical Healthcare Navigation)
Identifies relevant clinical departments and verified treatments from natural language descriptions.
Strict Safety Compliance: Healthcare navigation assistance only; NEVER performs medical diagnosis.
"""

from typing import Dict, List, Optional
from pydantic import BaseModel


class ClinicalCategoryMatch(BaseModel):
    category: str
    confidence: float
    matched_keywords: List[str]
    suggested_action: str
    explanation: str
    suggested_treatments: List[str]
    is_emergency: bool
    navigation_disclaimer: str


class ProblemAnalyzer:
    """
    Semantic keyword & clinical specialty matcher.
    Maps patient descriptions to departments and verified treatment categories.
    """

    MANDATORY_DISCLAIMER = (
        "This recommendation is healthcare navigation assistance to help you find the appropriate "
        "medical department and hospital services. It is not a clinical diagnosis or medical advice. "
        "Please consult a qualified healthcare professional."
    )

    SYMPTOM_SPECIALTY_MAP: Dict[str, Dict] = {
        "Cardiology": {
            "keywords": ["chest pain", "heart", "palpitations", "shortness of breath", "angina", "high bp", "hypertension", "arrhythmia", "cardiac"],
            "explanation": "Based on your description, Cardiology may be a relevant department.",
            "urgency": "High",
            "is_emergency": True,
            "treatments": ["Heart Consultation", "ECG", "Echocardiogram", "Cardiac Evaluation", "Cardiology Follow-up"],
        },
        "Dermatology": {
            "keywords": ["skin", "skin problem", "rash", "itching", "acne", "allergy", "eczema", "boil", "hives", "psoriasis", "dry skin", "dermatitis"],
            "explanation": "Based on your description, Dermatology may be a relevant department.",
            "urgency": "Low",
            "is_emergency": False,
            "treatments": ["Dermatology Consultation", "Skin Allergy Assessment", "Acne & Scar Treatment", "Dermatoscopy", "Biopsy Evaluation"],
        },
        "Orthopedics": {
            "keywords": ["bone", "joint", "fracture", "knee pain", "back pain", "sprain", "arthritis", "shoulder pain", "ligament", "muscle ache", "spine"],
            "explanation": "Based on your description, Orthopedics may be a relevant department.",
            "urgency": "Medium",
            "is_emergency": False,
            "treatments": ["Orthopedic Consultation", "Joint Pain Evaluation", "Digital X-Ray & Bone Scan", "Physiotherapy Guidance", "Fracture Care"],
        },
        "Neurology": {
            "keywords": ["headache", "migraine", "dizziness", "seizure", "numbness", "paralysis", "tremor", "nerve", "stroke", "concussion", "vertigo"],
            "explanation": "Based on your description, Neurology may be a relevant department.",
            "urgency": "High",
            "is_emergency": True,
            "treatments": ["Neurology Consultation", "EEG / Nerve Conduction Study", "Migraine Management", "Stroke Risk Evaluation"],
        },
        "Pediatrics": {
            "keywords": ["child", "baby", "infant", "toddler", "pediatric", "vaccination", "newborn", "kid"],
            "explanation": "Based on your description, Pediatrics may be a relevant department.",
            "urgency": "Medium",
            "is_emergency": False,
            "treatments": ["Pediatric Consultation", "Child Immunization", "Growth & Nutrition Assessment", "Pediatric Allergy Care"],
        },
        "Obstetrics & Gynecology": {
            "keywords": ["pregnancy", "period", "menstrual", "gynec", "cramps", "pelvic", "ovary", "pcos", "maternity", "womens health"],
            "explanation": "Based on your description, Obstetrics & Gynecology may be a relevant department.",
            "urgency": "Medium",
            "is_emergency": False,
            "treatments": ["Gynecological Consultation", "Antenatal Care", "Pelvic Ultrasound", "PCOS Assessment", "Maternity Consultation"],
        },
        "Ophthalmology": {
            "keywords": ["eye", "vision", "blur", "red eye", "cataract", "glasses", "irritation in eye", "tearing", "sight"],
            "explanation": "Based on your description, Ophthalmology may be a relevant department.",
            "urgency": "Low",
            "is_emergency": False,
            "treatments": ["Comprehensive Eye Exam", "Cataract Evaluation", "Refraction & Vision Test", "Glaucoma Screening"],
        },
        "ENT": {
            "keywords": ["ear pain", "throat", "cough", "runny nose", "sinus", "hearing", "tonsil", "nasal", "voice", "hoarseness"],
            "explanation": "Based on your description, ENT (Ear, Nose & Throat) may be a relevant department.",
            "urgency": "Low",
            "is_emergency": False,
            "treatments": ["ENT Consultation", "Audiometry Hearing Test", "Endoscopic Nasal Exam", "Throat & Tonsil Care"],
        },
        "Emergency Medicine": {
            "keywords": ["unconscious", "heavy bleeding", "severe trauma", "poison", "choking", "electric shock", "accident", "ambulance", "collapsed", "cannot breathe"],
            "explanation": "Immediate emergency attention may be required. Please access Emergency Care immediately.",
            "urgency": "Critical",
            "is_emergency": True,
            "treatments": ["Emergency Trauma Care", "Critical Resuscitation", "Immediate Triage"],
        },
        "General Medicine": {
            "keywords": ["fever", "body pain", "fatigue", "weakness", "cold", "flu", "general check-up", "routine", "unwell", "viral", "infection"],
            "explanation": "Based on your description, General Medicine may be a relevant department.",
            "urgency": "Normal",
            "is_emergency": False,
            "treatments": ["General Health Consultation", "Routine Check-up", "Vital Signs & Blood Work", "Preventive Health Screening"],
        }
    }

    @classmethod
    def analyze(cls, user_query: str) -> ClinicalCategoryMatch:
        cleaned_query = user_query.lower().strip()
        best_category = "General Medicine"
        best_score = 0
        matched_words: List[str] = []
        explanation = "Based on your description, General Medicine may be a relevant department."
        action = "Consult a General Physician for evaluation and department routing."
        is_emergency = False
        treatments = ["General Health Consultation", "Vital Signs & Blood Work"]

        for category, info in cls.SYMPTOM_SPECIALTY_MAP.items():
            score = 0
            current_matches = []
            for kw in info["keywords"]:
                if kw in cleaned_query:
                    match_weight = len(kw.split()) * 2
                    score += match_weight
                    current_matches.append(kw)

            if score > best_score:
                best_score = score
                best_category = category
                matched_words = current_matches
                explanation = info["explanation"]
                action = f"Please consult a qualified healthcare professional in {category}."
                is_emergency = info.get("is_emergency", False)
                treatments = info.get("treatments", [])

        confidence = min(0.95, 0.45 + (best_score * 0.12)) if best_score > 0 else 0.40

        return ClinicalCategoryMatch(
            category=best_category,
            confidence=round(confidence, 2),
            matched_keywords=matched_words if matched_words else ["general wellness"],
            suggested_action=action,
            explanation=f"{explanation} Please consult a qualified healthcare professional.",
            suggested_treatments=treatments,
            is_emergency=is_emergency,
            navigation_disclaimer=cls.MANDATORY_DISCLAIMER
        )
