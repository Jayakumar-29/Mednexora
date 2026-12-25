"""
MedNexora Clinical Knowledge Base Engine.
Loads and indexes the ST001-ST030 Symptoms reference dataset and
HP001-HP030 Health Problems & Conditions reference dataset.
Provides semantic and fuzzy matching for clinical specialty triage,
urgent care detection, and management advice.
"""

import csv
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(CURRENT_DIR), "data")
SYMPTOMS_CSV = os.path.join(DATA_DIR, "symptoms_reference.csv")
CONDITIONS_CSV = os.path.join(DATA_DIR, "conditions_reference.csv")


class ClinicalKnowledgeBase:
    _symptoms: List[Dict[str, str]] = []
    _conditions: List[Dict[str, str]] = []
    _initialized: bool = False

    @classmethod
    def initialize(cls):
        if cls._initialized:
            return

        cls._symptoms = []
        if os.path.exists(SYMPTOMS_CSV):
            with open(SYMPTOMS_CSV, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    cls._symptoms.append(row)

        cls._conditions = []
        if os.path.exists(CONDITIONS_CSV):
            with open(CONDITIONS_CSV, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    cls._conditions.append(row)

        cls._initialized = True
        logger.info(
            "ClinicalKnowledgeBase initialized with %d symptoms and %d conditions",
            len(cls._symptoms),
            len(cls._conditions),
        )

    @classmethod
    def match_clinical_query(cls, query: str) -> Dict[str, Any]:
        """
        Analyzes the patient input message against the 30 Symptoms and 30 Conditions datasets.
        Returns the top matched clinical condition, primary specialty, causes, management,
        urgent care warnings, and safety notes.
        """
        cls.initialize()
        try:
            from app.ai.clinical_engine import ClinicalIntelligenceEngine
            eng = ClinicalIntelligenceEngine.analyze(query)
            return {
                "matched_id": f"HI-{eng['issue_no']:03d}",
                "matched_title": eng["matched_condition"],
                "relevant_specialty_raw": f"{eng['detected_specialty']} ({eng['category']})",
                "primary_specialty": eng["detected_specialty"],
                "common_symptoms": eng["possible_causes"],
                "possible_causes": eng["possible_causes"],
                "general_management": eng["general_management"],
                "when_to_seek_care": eng["when_to_seek_care"],
                "safety_note": eng["safety_note"],
                "is_emergency": eng["is_emergency"],
                "match_confidence": eng["confidence"],
                "urgency": eng["urgency"],
            }
        except Exception as err:
            logger.warning("ClinicalIntelligenceEngine fallback to legacy CSV (%s)", err)

        q_norm = query.lower().strip()
        tokens = set(re.findall(r"\b[a-z]{3,}\b", q_norm))

        best_condition = None
        best_cond_score = 0

        for cond in cls._conditions:
            score = 0
            name = cond.get("health_problem_or_condition", "").lower()
            syms = cond.get("common_symptoms", "").lower()
            causes = cond.get("possible_causes_or_risk_factors", "").lower()

            # Direct phrase matching
            if name in q_norm or q_norm in name:
                score += 40

            # Token overlap in condition name
            name_tokens = set(re.findall(r"\b[a-z]{3,}\b", name))
            score += len(tokens.intersection(name_tokens)) * 15

            # Token overlap in common symptoms
            sym_tokens = set(re.findall(r"\b[a-z]{3,}\b", syms))
            score += len(tokens.intersection(sym_tokens)) * 8

            # Substring matching
            for token in tokens:
                if token in syms:
                    score += 5
                if token in causes:
                    score += 2

            if score > best_cond_score:
                best_cond_score = score
                best_condition = cond

        best_symptom = None
        best_sym_score = 0

        for sym in cls._symptoms:
            score = 0
            name = sym.get("symptom", "").lower()
            pres = sym.get("common_presentation", "").lower()
            causes = sym.get("possible_causes", "").lower()

            if name in q_norm or q_norm in name:
                score += 35

            name_tokens = set(re.findall(r"\b[a-z]{3,}\b", name))
            score += len(tokens.intersection(name_tokens)) * 12

            pres_tokens = set(re.findall(r"\b[a-z]{3,}\b", pres))
            score += len(tokens.intersection(pres_tokens)) * 7

            for token in tokens:
                if token in pres:
                    score += 4
                if token in causes:
                    score += 2

            if score > best_sym_score:
                best_sym_score = score
                best_symptom = sym

        # Combine matching insights
        matched_title = ""
        matched_id = ""
        relevant_specialty_raw = "General Medicine"
        possible_causes = ""
        general_management = ""
        when_to_seek_care = ""
        safety_note = ""
        common_symptoms = ""

        if best_condition and best_cond_score >= 8:
            matched_id = best_condition.get("problem_id", "")
            matched_title = best_condition.get("health_problem_or_condition", "")
            relevant_specialty_raw = best_condition.get("relevant_specialty", "General Medicine")
            common_symptoms = best_condition.get("common_symptoms", "")
            possible_causes = best_condition.get("possible_causes_or_risk_factors", "")
            general_management = best_condition.get("prevention_or_risk_reduction", "")
            when_to_seek_care = best_condition.get("when_to_seek_care", "")
            safety_note = best_condition.get("important_note", "")
        elif best_symptom and best_sym_score >= 6:
            matched_id = best_symptom.get("record_id", "")
            matched_title = best_symptom.get("symptom", "")
            relevant_specialty_raw = best_symptom.get("relevant_specialty", "General Medicine")
            common_symptoms = best_symptom.get("common_presentation", "")
            possible_causes = best_symptom.get("possible_causes", "")
            general_management = best_symptom.get("general_treatment_or_management", "")
            when_to_seek_care = best_symptom.get("when_to_seek_urgent_care", "")
            safety_note = best_symptom.get("safety_note", "")
        else:
            matched_title = "General Health Consultation"
            relevant_specialty_raw = "General Medicine"
            common_symptoms = "Nonspecific clinical symptoms"
            possible_causes = "Multiple potential physiological or environmental factors"
            general_management = "Consult a licensed healthcare clinician for structured assessment."
            when_to_seek_care = "Seek urgent care immediately if experiencing chest pain, severe shortness of breath, confusion, or severe bleeding."
            safety_note = "Educational guidance only; does not replace personalized clinical examination."

        # Parse primary specialty for hospital department matching
        primary_specialty = cls._extract_primary_specialty(relevant_specialty_raw)

        # Check for urgent/emergency warning pattern
        is_emergency = cls._check_is_emergency(q_norm, relevant_specialty_raw, when_to_seek_care)

        return {
            "matched_id": matched_id,
            "matched_title": matched_title,
            "relevant_specialty_raw": relevant_specialty_raw,
            "primary_specialty": primary_specialty,
            "common_symptoms": common_symptoms,
            "possible_causes": possible_causes,
            "general_management": general_management,
            "when_to_seek_care": when_to_seek_care,
            "safety_note": safety_note,
            "is_emergency": is_emergency,
            "match_confidence": max(best_cond_score, best_sym_score),
        }

    @staticmethod
    def _extract_primary_specialty(raw_specialty: str) -> str:
        """
        Converts multi-specialty strings like 'Emergency Medicine first; Cardiology as directed'
        or 'General Medicine / Pulmonology' into standard department strings.
        """
        if "Cardiology" in raw_specialty:
            return "Cardiology"
        if "Pulmonology" in raw_specialty:
            return "Pulmonology"
        if "Neurology" in raw_specialty or "Stroke" in raw_specialty:
            return "Neurology"
        if "Orthopedics" in raw_specialty or "Rheumatology" in raw_specialty:
            return "Orthopedics"
        if "Gastroenterology" in raw_specialty:
            return "Gastroenterology"
        if "General Surgery" in raw_specialty or "Surgery" in raw_specialty:
            return "General Surgery"
        if "Dermatology" in raw_specialty:
            return "Dermatology"
        if "Ophthalmology" in raw_specialty:
            return "Ophthalmology"
        if "ENT" in raw_specialty:
            return "ENT"
        if "Pediatrics" in raw_specialty:
            return "Pediatrics"
        if "Gynecology" in raw_specialty:
            return "Gynecology"
        if "Urology" in raw_specialty or "Nephrology" in raw_specialty:
            return "Urology"
        if "Endocrinology" in raw_specialty:
            return "Endocrinology"
        if "Dentistry" in raw_specialty:
            return "Dentistry"
        if "Emergency Medicine" in raw_specialty:
            return "Emergency Care"
        return "General Medicine"

    @staticmethod
    def _check_is_emergency(q_norm: str, raw_specialty: str, when_to_seek: str) -> bool:
        emergency_keywords = [
            "chest pain", "heart attack", "can't breathe", "cannot breathe", "shortness of breath",
            "unconscious", "heavy bleeding", "stroke", "paralysis", "seizure", "convulsion",
            "severe burn", "poisoning", "head injury", "facial droop", "slurred speech",
            "anaphylaxis", "severe swelling of throat", "rigid abdomen"
        ]
        if any(k in q_norm for k in emergency_keywords):
            return True
        if "emergency" in raw_specialty.lower():
            return True
        if any(k in when_to_seek.lower() for k in ["call emergency", "immediate emergency", "emergency care"]):
            return True
        return False
