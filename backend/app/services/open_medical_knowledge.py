"""
Live Zero-Key Open-Source Medical Knowledge Retrieval (`OpenMedicalKnowledge`).

Provides real-time agentic RAG lookup against authoritative public open-source
health APIs (with fast timeouts and in-memory TTL caching):
- OpenFDA Drug Label API (`https://api.fda.gov/drug/label.json`)
- NIH MedlinePlus Health Topics (`https://wsearch.nlm.nih.gov/ws/query`)
- Wikipedia Medical Summary API (`https://en.wikipedia.org/w/api.php`)
"""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

_CACHE: Dict[str, Tuple[Dict[str, Any], float]] = {}
_CACHE_TTL_S = 1800.0  # 30 minutes

# Map common Indian brand names to generic names for OpenFDA / MedlinePlus / Wikipedia queries
_BRAND_TO_GENERIC: Dict[str, str] = {
    "dolo": "acetaminophen",
    "dolo 650": "acetaminophen",
    "crocin": "acetaminophen",
    "calpol": "acetaminophen",
    "paracetamol": "acetaminophen",
    "pan 40": "pantoprazole",
    "pan40": "pantoprazole",
    "pantocid": "pantoprazole",
    "razo": "rabeprazole",
    "omez": "omeprazole",
    "augmentin": "amoxicillin",
    "mox": "amoxicillin",
    "azithral": "azithromycin",
    "azee": "azithromycin",
    "ciplox": "ciprofloxacin",
    "flagyl": "metronidazole",
    "combiflam": "ibuprofen",
    "brufen": "ibuprofen",
    "hifenac": "aceclofenac",
    "zerodol": "aceclofenac",
    "voveran": "diclofenac",
    "telma": "telmisartan",
    "atorva": "atorvastatin",
    "ecosprin": "aspirin",
    "glycomet": "metformin",
    "montair": "montelukast",
    "allegra": "fexofenadine",
    "cetzine": "cetirizine",
}

_STOP_WORDS = {
    "what", "is", "are", "the", "for", "of", "to", "in", "on", "a", "an", "my",
    "i", "me", "have", "has", "had", "with", "about", "tell", "explain", "can",
    "you", "please", "give", "how", "when", "why", "take", "used", "use", "side",
    "effects", "effect", "dosage", "dose", "tablet", "tablets", "pill", "pills",
    "medicine", "medicines", "drug", "syrup", "capsule", "does", "should", "do",
    "information", "info", "details", "help", "and", "or", "if", "this", "that",
    "good", "best", "safe", "before", "after", "food", "water", "days", "day",
}

_UA = {"User-Agent": "MedNexoraPatientApp/1.0 (https://mednexora.local; support@mednexora.local)"}


def _clean_text(raw: str, max_len: int = 380) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    txt = re.sub(r"\s+", " ", txt).strip()
    if len(txt) > max_len:
        cut = txt[:max_len].rsplit(" ", 1)[0]
        return f"{cut}..."
    return txt


def _extract_search_term(message: str) -> str:
    low = (message or "").lower()
    for brand, generic in sorted(_BRAND_TO_GENERIC.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(brand)}\b", low):
            return generic
    tokens = [t for t in re.findall(r"[a-zA-Z]{3,}", low) if t not in _STOP_WORDS]
    return " ".join(tokens[:3]).strip()


class OpenMedicalKnowledge:
    """Zero-key real-time open-source medical retriever (OpenFDA, MedlinePlus, Wikipedia)."""

    @staticmethod
    def fetch_openfda_drug(generic_name: str) -> Optional[Dict[str, str]]:
        if not generic_name or len(generic_name) < 3:
            return None
        key = f"fda:{generic_name.lower()}"
        cached = _CACHE.get(key)
        if cached and (time.monotonic() - cached[1]) < _CACHE_TTL_S:
            return cached[0]

        term = generic_name.split()[0]
        url = f"https://api.fda.gov/drug/label.json?search=openfda.generic_name:{term}&limit=1"
        try:
            with httpx.Client(timeout=httpx.Timeout(3.2, connect=1.5), headers=_UA) as client:
                resp = client.get(url)
                if resp.status_code != 200:
                    return None
                results = resp.json().get("results") or []
                if not results:
                    return None
                r = results[0]
                purpose = _clean_text(" ".join(r.get("purpose") or r.get("indications_and_usage") or []), 260)
                dosage = _clean_text(" ".join(r.get("dosage_and_administration") or []), 260)
                warnings = _clean_text(" ".join(r.get("do_not_use") or r.get("warnings") or []), 260)
                if not (purpose or dosage or warnings):
                    return None
                out = {
                    "source": "OpenFDA",
                    "name": term.title(),
                    "purpose": purpose,
                    "dosage": dosage,
                    "warnings": warnings,
                }
                _CACHE[key] = (out, time.monotonic())
                return out
        except Exception as exc:
            logger.debug("OpenFDA lookup skipped for %s: %s", term, exc)
            return None

    @staticmethod
    def fetch_medlineplus_topic(term: str) -> Optional[Dict[str, str]]:
        if not term or len(term) < 3:
            return None
        key = f"mlp:{term.lower()}"
        cached = _CACHE.get(key)
        if cached and (time.monotonic() - cached[1]) < _CACHE_TTL_S:
            return cached[0]

        try:
            with httpx.Client(timeout=httpx.Timeout(3.2, connect=1.5), headers=_UA) as client:
                resp = client.get(
                    "https://wsearch.nlm.nih.gov/ws/query",
                    params={"db": "healthTopics", "term": term, "retmax": "1"},
                )
                if resp.status_code != 200:
                    return None
                root = ET.fromstring(resp.text)
                doc = root.find(".//document")
                if doc is None:
                    return None
                title = ""
                summary = ""
                for content in doc.findall("content"):
                    cname = content.attrib.get("name", "")
                    if cname == "title" and content.text:
                        title = _clean_text(content.text, 90)
                    elif cname == "FullSummary" and content.text:
                        summary = _clean_text(content.text, 340)
                if not summary:
                    return None
                out = {
                    "source": "MedlinePlus (NIH)",
                    "title": title or term.title(),
                    "summary": summary,
                    "url": doc.attrib.get("url", ""),
                }
                _CACHE[key] = (out, time.monotonic())
                return out
        except Exception as exc:
            logger.debug("MedlinePlus lookup skipped for %s: %s", term, exc)
            return None

    @staticmethod
    def fetch_wikipedia_summary(term: str) -> Optional[Dict[str, str]]:
        if not term or len(term) < 3:
            return None
        key = f"wiki:{term.lower()}"
        cached = _CACHE.get(key)
        if cached and (time.monotonic() - cached[1]) < _CACHE_TTL_S:
            return cached[0]

        title_guess = " ".join(w.title() for w in term.split()[:2])
        try:
            with httpx.Client(timeout=httpx.Timeout(3.0, connect=1.5), headers=_UA) as client:
                resp = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "prop": "extracts",
                        "exintro": "1",
                        "explaintext": "1",
                        "redirects": "1",
                        "titles": title_guess,
                        "format": "json",
                    },
                )
                if resp.status_code != 200:
                    return None
                pages = (resp.json().get("query") or {}).get("pages") or {}
                for pid, page in pages.items():
                    if pid == "-1":
                        continue
                    extract = _clean_text(page.get("extract") or "", 340)
                    if extract and len(extract) > 40:
                        out = {
                            "source": "Wikipedia Medical Reference",
                            "title": page.get("title") or title_guess,
                            "summary": extract,
                        }
                        _CACHE[key] = (out, time.monotonic())
                        return out
        except Exception as exc:
            logger.debug("Wikipedia lookup skipped for %s: %s", term, exc)
        return None

    @classmethod
    def retrieve(cls, message: str, is_medicine: bool = False) -> Dict[str, Any]:
        """Agentic router retrieving concise verified context from live open-source health APIs."""
        term = _extract_search_term(message)
        if not term or len(term) < 3:
            return {"term": "", "sources": []}

        sources: List[Dict[str, str]] = []
        if is_medicine:
            fda = cls.fetch_openfda_drug(term)
            if fda:
                sources.append(fda)
            if not fda:
                wiki = cls.fetch_wikipedia_summary(term)
                if wiki:
                    sources.append(wiki)
        else:
            mlp = cls.fetch_medlineplus_topic(term)
            if mlp:
                sources.append(mlp)
            wiki = cls.fetch_wikipedia_summary(term)
            if wiki and (not mlp or len(sources) < 2):
                sources.append(wiki)

        return {"term": term, "sources": sources}
