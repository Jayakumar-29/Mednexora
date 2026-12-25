"""Catalog of 29 languages of India and multilingual translation helpers.

Supports OpenAI native generation and batch UI translation as well as
Markdown-preserving fallback translation so every patient receives accurate,
understandable guidance in their selected Indian language alongside English key points.
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Dict, List, Optional, Tuple
import httpx

logger = logging.getLogger(__name__)

# 29 Languages of India (English + all 22 Eighth Schedule languages + 6 major regional languages)
INDIAN_LANGUAGES: List[Dict[str, str]] = [
    {"code": "en", "name": "English", "native_name": "English", "gt_code": "en", "fallback_gt": "en", "region": "Pan-India"},
    {"code": "hi", "name": "Hindi", "native_name": "हिन्दी", "gt_code": "hi", "fallback_gt": "hi", "region": "North & Central India"},
    {"code": "te", "name": "Telugu", "native_name": "తెలుగు", "gt_code": "te", "fallback_gt": "te", "region": "Andhra Pradesh & Telangana"},
    {"code": "ta", "name": "Tamil", "native_name": "தமிழ்", "gt_code": "ta", "fallback_gt": "ta", "region": "Tamil Nadu & Puducherry"},
    {"code": "kn", "name": "Kannada", "native_name": "ಕನ್ನಡ", "gt_code": "kn", "fallback_gt": "kn", "region": "Karnataka"},
    {"code": "ml", "name": "Malayalam", "native_name": "മലയാളം", "gt_code": "ml", "fallback_gt": "ml", "region": "Kerala & Lakshadweep"},
    {"code": "mr", "name": "Marathi", "native_name": "मराठी", "gt_code": "mr", "fallback_gt": "mr", "region": "Maharashtra & Goa"},
    {"code": "bn", "name": "Bengali", "native_name": "বাংলা", "gt_code": "bn", "fallback_gt": "bn", "region": "West Bengal & Tripura"},
    {"code": "gu", "name": "Gujarati", "native_name": "ગુજરાતી", "gt_code": "gu", "fallback_gt": "gu", "region": "Gujarat"},
    {"code": "pa", "name": "Punjabi", "native_name": "ਪੰਜਾਬੀ", "gt_code": "pa", "fallback_gt": "pa", "region": "Punjab & Chandigarh"},
    {"code": "or", "name": "Odia", "native_name": "ଓଡ଼ିଆ", "gt_code": "or", "fallback_gt": "or", "region": "Odisha"},
    {"code": "as", "name": "Assamese", "native_name": "অসমীয়া", "gt_code": "as", "fallback_gt": "as", "region": "Assam"},
    {"code": "ur", "name": "Urdu", "native_name": "اردو", "gt_code": "ur", "fallback_gt": "ur", "region": "Pan-India"},
    {"code": "kok", "name": "Konkani", "native_name": "कोंकणी", "gt_code": "gom", "fallback_gt": "mr", "region": "Goa & Coastal Karnataka"},
    {"code": "mni", "name": "Manipuri", "native_name": "মৈতৈলোন্", "gt_code": "mni-Mtei", "fallback_gt": "bn", "region": "Manipur"},
    {"code": "ne", "name": "Nepali", "native_name": "नेपाली", "gt_code": "ne", "fallback_gt": "ne", "region": "Sikkim & Darjeeling"},
    {"code": "sa", "name": "Sanskrit", "native_name": "संस्कृतम्", "gt_code": "sa", "fallback_gt": "hi", "region": "Classical India"},
    {"code": "sd", "name": "Sindhi", "native_name": "سنڌي", "gt_code": "sd", "fallback_gt": "sd", "region": "Gujarat & Maharashtra"},
    {"code": "ks", "name": "Kashmiri", "native_name": "کٲشُر", "gt_code": "ks", "fallback_gt": "ur", "region": "Jammu & Kashmir"},
    {"code": "doi", "name": "Dogri", "native_name": "डोगरी", "gt_code": "doi", "fallback_gt": "hi", "region": "Jammu & Himachal"},
    {"code": "mai", "name": "Maithili", "native_name": "मैथिली", "gt_code": "mai", "fallback_gt": "hi", "region": "Bihar & Jharkhand"},
    {"code": "sat", "name": "Santali", "native_name": "ᱥᱟᱱᱛᱟᱲᱤ", "gt_code": "sat", "fallback_gt": "hi", "region": "Jharkhand, Odisha & Bengal"},
    {"code": "brx", "name": "Bodo", "native_name": "बर'", "gt_code": "brx", "fallback_gt": "hi", "region": "Assam (Bodoland)"},
    {"code": "bho", "name": "Bhojpuri", "native_name": "भोजपुरी", "gt_code": "bho", "fallback_gt": "hi", "region": "Uttar Pradesh & Bihar"},
    {"code": "raj", "name": "Rajasthani", "native_name": "राजस्थानी", "gt_code": "raj", "fallback_gt": "hi", "region": "Rajasthan"},
    {"code": "bgc", "name": "Haryanvi", "native_name": "हरियाणवी", "gt_code": "bgc", "fallback_gt": "hi", "region": "Haryana"},
    {"code": "hne", "name": "Chhattisgarhi", "native_name": "छत्तीसगढ़ी", "gt_code": "hne", "fallback_gt": "hi", "region": "Chhattisgarh"},
    {"code": "tcy", "name": "Tulu", "native_name": "ತುಳು", "gt_code": "tcy", "fallback_gt": "kn", "region": "Coastal Karnataka & Kerala"},
    {"code": "lus", "name": "Mizo", "native_name": "Mizo ṭawng", "gt_code": "lus", "fallback_gt": "lus", "region": "Mizoram"},
]

LANGUAGE_BY_CODE: Dict[str, Dict[str, str]] = {item["code"]: item for item in INDIAN_LANGUAGES}
LANGUAGE_BY_NAME: Dict[str, Dict[str, str]] = {item["name"].lower(): item for item in INDIAN_LANGUAGES}

# In-memory cache for UI string translations: {(lang_code, original_text): translated_text}
_UI_TRANSLATION_CACHE: Dict[Tuple[str, str], str] = {}

# Unicode script auto-detection when the user writes directly in an Indian script
_SCRIPT_DETECT: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"[\u0C00-\u0C7F]"), "te"),   # Telugu
    (re.compile(r"[\u0B80-\u0BFF]"), "ta"),   # Tamil
    (re.compile(r"[\u0C80-\u0CFF]"), "kn"),   # Kannada
    (re.compile(r"[\u0D00-\u0D7F]"), "ml"),   # Malayalam
    (re.compile(r"[\u0A80-\u0AFF]"), "gu"),   # Gujarati
    (re.compile(r"[\u0A00-\u0A7F]"), "pa"),   # Gurmukhi / Punjabi
    (re.compile(r"[\u0B00-\u0B7F]"), "or"),   # Odia
    (re.compile(r"[\u0980-\u09FF]"), "bn"),   # Bengali / Assamese
    (re.compile(r"[\u0600-\u06FF]"), "ur"),   # Urdu / Sindhi / Kashmiri
    (re.compile(r"[\u1C50-\u1C7F]"), "sat"),  # Ol Chiki / Santali
    (re.compile(r"[\uABC0-\uABFF]"), "mni"),  # Meitei Mayek
    (re.compile(r"[\u0900-\u097F]"), "hi"),   # Devanagari (Hindi/Marathi/etc.)
]


def resolve_language(language_input: Optional[str], user_message: Optional[str] = None) -> Dict[str, str]:
    """Resolve user-selected language code/name, or infer from native script if not chosen."""
    if language_input:
        cleaned = language_input.strip().lower()
        if cleaned in LANGUAGE_BY_CODE:
            return LANGUAGE_BY_CODE[cleaned]
        if cleaned in LANGUAGE_BY_NAME:
            return LANGUAGE_BY_NAME[cleaned]
        for item in INDIAN_LANGUAGES:
            if cleaned in item["name"].lower() or cleaned == item["native_name"].lower():
                return item

    if user_message:
        msg_lower = user_message.lower()
        for item in INDIAN_LANGUAGES:
            if item["code"] != "en" and f"in {item['name'].lower()}" in msg_lower:
                return item
        for pattern, code in _SCRIPT_DETECT:
            if pattern.search(user_message):
                return LANGUAGE_BY_CODE[code]

    return LANGUAGE_BY_CODE["en"]


@lru_cache(maxsize=2048)
def _translate_chunk_google(chunk: str, target_gt_code: str) -> Optional[str]:
    """Translate a single text block using the public Google Translate endpoint."""
    if not chunk.strip() or target_gt_code == "en":
        return chunk
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                "https://translate.googleapis.com/translate_a/single",
                params={
                    "client": "gtx",
                    "sl": "auto",
                    "tl": target_gt_code,
                    "dt": "t",
                    "q": chunk,
                },
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            if isinstance(data, list) and data and isinstance(data[0], list):
                translated = "".join(part[0] for part in data[0] if isinstance(part, list) and part[0])
                return translated.strip() or None
    except Exception as exc:
        logger.debug("Public translation request failed for %s: %s", target_gt_code, exc)
    return None


def _translate_plain_text(text: str, lang_meta: Dict[str, str]) -> Tuple[str, bool]:
    """Translate plain text while keeping inline backtick codes untouched."""
    code = lang_meta["code"]
    if code == "en" or not text.strip():
        return text, True

    # Protect inline code segments like `APT-123` or `108`
    protected_tokens: List[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        protected_tokens.append(match.group(0))
        return f"__CODE_{len(protected_tokens) - 1}__"

    clean_input = re.sub(r"`[^`]+`", _stash_code, text)
    # Strip markdown bold/italic markers so the translator translates full natural sentences cleanly
    clean_input = clean_input.replace("**", "").replace("*", "")

    gt_code = lang_meta.get("gt_code", code)
    fallback_gt = lang_meta.get("fallback_gt", "hi")

    result = _translate_chunk_google(clean_input, gt_code)
    if result is None and fallback_gt and fallback_gt != gt_code:
        result = _translate_chunk_google(clean_input, fallback_gt)

    if not result:
        return text, False

    for idx, token in enumerate(protected_tokens):
        result = result.replace(f"__CODE_{idx}__", token)
    return result, True


def translate_markdown_text(text: str, lang_meta: Dict[str, str]) -> Tuple[str, bool]:
    """Translate structured markdown text line-by-line preserving headings and list markers."""
    code = lang_meta["code"]
    if code == "en":
        return text, True

    translated_lines: List[str] = []
    any_translated = False

    for raw_line in text.splitlines():
        trimmed = raw_line.strip()
        if not trimmed:
            translated_lines.append("")
            continue
        if trimmed in {"---", "***"}:
            translated_lines.append(trimmed)
            continue

        prefix = ""
        body = raw_line
        if trimmed.startswith("#### "):
            prefix = "#### "
            body = trimmed[5:]
        elif trimmed.startswith("### "):
            prefix = "### "
            body = trimmed[4:]
        else:
            bullet_match = re.match(r"^(\s*[-•]\s+)(.+)$", raw_line)
            num_match = re.match(r"^(\s*\d+\.\s+)(.+)$", raw_line)
            if bullet_match:
                prefix = bullet_match.group(1)
                body = bullet_match.group(2)
            elif num_match:
                prefix = num_match.group(1)
                body = num_match.group(2)

        translated_body, ok = _translate_plain_text(body, lang_meta)
        if ok:
            any_translated = True
        translated_lines.append(f"{prefix}{translated_body}")

    return "\n".join(translated_lines), any_translated


def batch_translate_ui_texts(
    texts: List[str],
    lang_meta: Dict[str, str],
    api_key: str = "",
    model: str = "gpt-4o-mini",
) -> Tuple[Dict[str, str], bool]:
    """Translate a batch of UI strings into the target Indian language accurately.

    Returns (mapping_original_to_translated, translated_via_live_service).
    """
    code = lang_meta["code"]
    unique_texts: List[str] = []
    seen = set()
    for t in texts:
        if isinstance(t, str) and t.strip() and t not in seen:
            seen.add(t)
            unique_texts.append(t)

    if code == "en":
        return {t: t for t in unique_texts}, True

    result_map: Dict[str, str] = {}
    missing: List[str] = []
    for t in unique_texts:
        cached = _UI_TRANSLATION_CACHE.get((code, t))
        if cached:
            result_map[t] = cached
        else:
            missing.append(t)

    if not missing:
        return result_map, True

    any_live_success = False

    # 1. Try OpenAI GPT batch translation first (most accurate for natural Indian healthcare phrasing)
    if api_key.strip():
        lang_name = lang_meta["name"]
        native_name = lang_meta["native_name"]
        batch_size = 40
        still_missing: List[str] = []
        for start in range(0, len(missing), batch_size):
            batch = missing[start : start + batch_size]
            try:
                prompt = (
                    f"Translate these hospital & patient-portal UI strings into natural, simple, everyday "
                    f"{lang_name} ({native_name}) that a patient who does NOT know English can clearly understand.\n"
                    f"Return ONLY a JSON object with a single key \"translations\" containing a list of strings in the exact same order and length ({len(batch)} items). "
                    f"Keep brand name 'MedNexora', numbers, and codes unchanged."
                )
                with httpx.Client(timeout=18.0) as client:
                    resp = client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {api_key.strip()}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": model,
                            "response_format": {"type": "json_object"},
                            "temperature": 0.1,
                            "messages": [
                                {"role": "system", "content": prompt},
                                {"role": "user", "content": json.dumps(batch, ensure_ascii=False)},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
                    translated_list = parsed.get("translations")
                    if isinstance(translated_list, list) and len(translated_list) == len(batch):
                        for src, dst in zip(batch, translated_list):
                            val = str(dst).strip() or src
                            result_map[src] = val
                            _UI_TRANSLATION_CACHE[(code, src)] = val
                        any_live_success = True
                        continue
            except Exception as exc:
                logger.warning("OpenAI UI batch translation fallback triggered for %s: %s", code, exc)
            still_missing.extend(batch)
        missing = still_missing

    # 2. Fallback to chunked Google Translate for any remaining strings
    if missing:
        gt_code = lang_meta.get("gt_code", code)
        fallback_gt = lang_meta.get("fallback_gt", "hi")
        # Pack multiple short strings separated by unique delimiter to minimize HTTP calls
        delimiter = "\n|||\n"
        chunk_group: List[str] = []
        chunk_len = 0

        def _flush_group(group: List[str]) -> None:
            nonlocal any_live_success
            if not group:
                return
            joined = delimiter.join(group)
            translated_joined = _translate_chunk_google(joined, gt_code)
            if translated_joined is None and fallback_gt and fallback_gt != gt_code:
                translated_joined = _translate_chunk_google(joined, fallback_gt)
            if translated_joined:
                parts = [p.strip() for p in translated_joined.split("|||")]
                if len(parts) == len(group):
                    for src, dst in zip(group, parts):
                        val = dst or src
                        result_map[src] = val
                        _UI_TRANSLATION_CACHE[(code, src)] = val
                    any_live_success = True
                    return
            # Individual fallback if delimiter count shifted
            for src in group:
                single = _translate_chunk_google(src, gt_code) or (
                    _translate_chunk_google(src, fallback_gt) if fallback_gt != gt_code else None
                )
                if single:
                    result_map[src] = single
                    _UI_TRANSLATION_CACHE[(code, src)] = single
                    any_live_success = True
                else:
                    result_map[src] = src

        for item in missing:
            if chunk_group and (chunk_len + len(item) + len(delimiter) > 1100 or len(chunk_group) >= 18):
                _flush_group(chunk_group)
                chunk_group = []
                chunk_len = 0
            chunk_group.append(item)
            chunk_len += len(item) + len(delimiter)
        _flush_group(chunk_group)

    return result_map, any_live_success
