"""
MedNexora Clinical Safety & Emergency Triage Interceptor.
Monitors all patient communication for life-threatening clinical keywords
and guarantees instantaneous escalation to emergency protocols.
"""
from typing import Dict, Any, Optional, Tuple
import re

RED_FLAG_KEYWORDS = [
    r"\bchest\s+pain\b",
    r"\bsevere\s+bleeding\b",
    r"\bheavy\s+bleeding\b",
    r"\bshortness\s+of\s+breath\b",
    r"\bdifficulty\s+breathing\b",
    r"\bheart\s+attack\b",
    r"\bloss\s+of\s+consciousness\b",
    r"\bunconscious\b",
    r"\bstroke\b",
    r"\bface\s+drooping\b",
    r"\bhead\s+trauma\b",
    r"\bhead\s+injury\b",
    r"\bseizure\b",
    r"\bconvulsion\b",
    r"\bpoisoning\b",
    r"\banaphylaxis\b",
    r"\bchoking\b",
    r"\bcoughing\s+blood\b",
]

COMPILED_RED_FLAGS = [re.compile(pattern, re.IGNORECASE) for pattern in RED_FLAG_KEYWORDS]


class ClinicalSafetyInterceptor:
    """
    Guarantees deterministic emergency interception before any model generation.
    """

    @classmethod
    def evaluate(cls, message: str) -> Tuple[bool, Optional[str]]:
        """
        Returns (is_emergency, detected_symptom)
        """
        if not message:
            return False, None

        for pattern in COMPILED_RED_FLAGS:
            match = pattern.search(message)
            if match:
                return True, match.group(0)

        return False, None

    @classmethod
    def build_emergency_response(cls, symptom: str) -> Dict[str, Any]:
        return {
            "intent": "EMERGENCY_REPORT",
            "confidence": 1.0,
            "urgency": "CRITICAL_EMERGENCY",
            "entities": {"critical_symptom": symptom},
            "explanation": f"CRITICAL ALERT: Your message indicates symptoms of '{symptom}'. This requires immediate medical resuscitation.",
            "recommended_action": "PROCEED TO THE NEAREST EMERGENCY ROOM / LEVEL-1 TRAUMA CENTER IMMEDIATELY OR CALL 108 / 911. DO NOT WAIT IN THE REGULAR APPOINTMENT QUEUE.",
            "safety_escalation": True,
            "emergency_contact": "Emergency Helpline: 108 | Hospital Emergency Bay: +91 422 4323801",
            "disclaimer": "CRITICAL MEDICAL ADVISORY: MedNexora AI is an administrative assistance tool and cannot diagnose or treat life-threatening conditions."
        }
