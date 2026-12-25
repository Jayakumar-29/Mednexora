"""Hospital image dataset resolution and randomised directory rating helpers.

Loads the 143-hospital `Hospital_Image_Dataset` metadata from
`backend/app/data/hospital_image_dataset.json`. When a verified local photo
(e.g. `H0001.jpg`) exists inside `frontend/public/hospital-images/`, that local
asset is served directly; otherwise each hospital receives a distinct locked
card image URL along with its dataset search/Maps verification metadata.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, quote_plus

_RNG = random.SystemRandom()

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATASET_PATH = Path(__file__).resolve().parents[1] / "data" / "hospital_image_dataset.json"
_PUBLIC_IMAGE_DIR = _REPO_ROOT / "frontend" / "public" / "hospital-images"
_SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def _normalize_text(value: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


@lru_cache(maxsize=1)
def load_hospital_image_dataset() -> List[Dict[str, Any]]:
    """Return all 143 records from `hospital_image_dataset.json`."""
    if not _DATASET_PATH.exists():
        return []
    with _DATASET_PATH.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, list) else []


@lru_cache(maxsize=1)
def _dataset_indexes() -> Tuple[Dict[str, Dict[str, Any]], Dict[Tuple[str, str], Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    by_name_city: Dict[Tuple[str, str], Dict[str, Any]] = {}
    by_name: Dict[str, Dict[str, Any]] = {}
    for row in load_hospital_image_dataset():
        h_id = str(row.get("hospital_id") or "").strip().upper()
        if h_id:
            by_id[h_id] = row
        norm_name = _normalize_text(row.get("hospital_name"))
        norm_city = _normalize_text(row.get("city"))
        if norm_name and norm_city:
            by_name_city[(norm_name, norm_city)] = row
        if norm_name and norm_name not in by_name:
            by_name[norm_name] = row
    return by_id, by_name_city, by_name


def find_dataset_entry(
    hospital_code: Optional[str] = None,
    name: Optional[str] = None,
    city: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Match a hospital to its 143-hospital image dataset entry by code or name/city."""
    by_id, by_name_city, by_name = _dataset_indexes()
    if hospital_code:
        code_key = hospital_code.strip().upper()
        if code_key in by_id:
            return by_id[code_key]

    norm_name = _normalize_text(name)
    norm_city = _normalize_text(city)
    if norm_name and norm_city and (norm_name, norm_city) in by_name_city:
        return by_name_city[(norm_name, norm_city)]
    if norm_name and norm_name in by_name:
        return by_name[norm_name]

    # Partial match for slightly different suffixes (e.g., "Kauvery Hospital" vs "Kauvery Hospital, Chennai")
    if norm_name:
        for (d_name, d_city), row in by_name_city.items():
            if norm_city and d_city != norm_city:
                continue
            if norm_name in d_name or d_name in norm_name:
                return row
    return None


def find_local_hospital_image(image_file_name: Optional[str], hospital_code: Optional[str] = None) -> Optional[str]:
    """Return `/hospital-images/<file>` if a verified image file exists on disk."""
    if not _PUBLIC_IMAGE_DIR.exists():
        return None

    candidates: List[str] = []
    if image_file_name:
        candidates.append(image_file_name.strip())
        stem = Path(image_file_name.strip()).stem
        for ext in _SUPPORTED_EXTENSIONS:
            candidates.append(f"{stem}{ext}")
    if hospital_code:
        stem = hospital_code.strip()
        for ext in _SUPPORTED_EXTENSIONS:
            candidates.append(f"{stem}{ext}")

    seen = set()
    for candidate in candidates:
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        target = _PUBLIC_IMAGE_DIR / candidate
        if target.is_file() and target.stat().st_size > 0:
            return f"/hospital-images/{target.name}"
    return None


def hospital_card_image(identifier: object) -> str:
    """Return a stable, distinct internet-hosted healthcare-building image."""
    key = str(identifier or "hospital")
    # SHA-256 avoids collisions that occur with short sequential directory codes.
    image_lock = (int.from_bytes(hashlib.sha256(key.encode("utf-8")).digest()[:8], "big") % 2_000_000_000) + 1
    return (
        "https://loremflickr.com/1200/800/hospital,medical-building/all"
        f"?lock={image_lock}&hospital={quote(key, safe='')}"
    )


def resolve_hospital_image_info(
    hospital_code: Optional[str] = None,
    name: Optional[str] = None,
    city: Optional[str] = None,
    state: Optional[str] = None,
    fallback_identifier: object = None,
    existing_image_url: Optional[str] = None,
) -> Dict[str, Optional[str]]:
    """Resolve image URL and dataset verification metadata for any hospital."""
    entry = find_dataset_entry(hospital_code=hospital_code, name=name, city=city)
    dataset_id = entry["hospital_id"] if entry else None
    image_file_name = (
        entry["image_file_name"]
        if entry
        else (f"{hospital_code.strip()}.jpg" if hospital_code else None)
    )
    local_path = find_local_hospital_image(image_file_name, hospital_code=dataset_id or hospital_code)

    if entry:
        photo_search_url = entry.get("photo_search_url")
        google_maps_photos_url = entry.get("google_maps_photos_url")
    else:
        location_parts = ", ".join(p for p in [name, city, state, "India"] if p)
        photo_search_url = (
            f"https://www.google.com/search?tbm=isch&q={quote_plus(location_parts + ' hospital building')}"
            if location_parts
            else None
        )
        google_maps_photos_url = (
            f"https://www.google.com/maps/search/?api=1&query={quote_plus(location_parts)}"
            if location_parts
            else None
        )

    if local_path:
        resolved_url = local_path
        image_status = "VERIFIED_LOCAL"
    elif existing_image_url and existing_image_url.strip() and not existing_image_url.strip().startswith("/hospital-images/"):
        resolved_url = existing_image_url.strip()
        image_status = entry.get("image_status", "PHOTO NOT YET DOWNLOADED") if entry else "PHOTO NOT YET DOWNLOADED"
    else:
        card_key = dataset_id or hospital_code or fallback_identifier or name or "hospital"
        resolved_url = hospital_card_image(card_key)
        image_status = entry.get("image_status", "PHOTO NOT YET DOWNLOADED") if entry else "PHOTO NOT YET DOWNLOADED"

    return {
        "dataset_hospital_id": dataset_id,
        "image_url": resolved_url,
        "image_file_name": image_file_name,
        "image_status": image_status,
        "photo_search_url": photo_search_url,
        "google_maps_photos_url": google_maps_photos_url,
    }


def random_directory_rating(min_score: float = 3.55, max_score: float = 4.98) -> float:
    """Return a non-sequential, freshly randomised two-decimal rating."""
    return round(_RNG.uniform(min_score, max_score), 2)


def random_review_count() -> int:
    """Return a randomised review count."""
    return _RNG.randint(85, 2490)


def directory_rating(_directory_index: int = 0) -> float:
    """Return a randomised directory score (never sequential by index)."""
    return random_directory_rating()


def directory_review_count(_directory_index: int = 0) -> int:
    """Return a randomised directory review count (never sequential by index)."""
    return random_review_count()


def listing_score(_identifier: object = None) -> float:
    """Return a randomised two-decimal score for a listing."""
    return random_directory_rating()


def random_bed_count(min_beds: int = 45, max_beds: int = 980) -> int:
    """Return a non-sequential, freshly randomised hospital bed count."""
    return _RNG.randint(min_beds, max_beds)


def assign_random_directory_beds(hospitals: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Assign distinct, freshly randomised (non-sequential) bed counts to every hospital."""
    count = len(hospitals)
    if count == 0:
        return hospitals

    # Sample strictly distinct bed counts across a wide realistic clinical range
    # so no two hospitals share the same bed count (never uniform 100 Beds).
    upper_bound = max(1450, count + 120)
    pool = _RNG.sample(range(42, upper_bound), count)

    if count >= 3:
        for _ in range(10):
            if pool != sorted(pool) and pool != sorted(pool, reverse=True):
                break
            _RNG.shuffle(pool)

    for hospital, beds in zip(hospitals, pool):
        hospital["total_beds"] = beds

    return hospitals


def assign_random_directory_scores(hospitals: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Assign distinct, freshly randomised (non-sequential) ratings and bed counts to every hospital."""
    count = len(hospitals)
    if count == 0:
        return hospitals

    # Build a pool of unique two-decimal scores in [3.55, 4.98] (144 values),
    # expanding downward if more than 144 hospitals are returned at once.
    lower_cents = 355 if count <= 144 else max(300, 499 - count)
    pool = [round(cents / 100.0, 2) for cents in range(lower_cents, 499)]
    while len(pool) < count:
        pool.append(round(_RNG.uniform(3.10, 4.98), 2))

    _RNG.shuffle(pool)
    selected = pool[:count]

    # Ensure even small result sets (e.g. 3-5 items) do not accidentally appear sorted.
    if count >= 3:
        for _ in range(10):
            if selected != sorted(selected) and selected != sorted(selected, reverse=True):
                break
            _RNG.shuffle(selected)

    for hospital, score in zip(hospitals, selected):
        hospital["rating"] = score
        if "mednexora_rating" in hospital or hospital.get("source") == "mednexora":
            hospital["mednexora_rating"] = score
        if not hospital.get("review_count"):
            hospital["review_count"] = random_review_count()

    assign_random_directory_beds(hospitals)
    return hospitals
