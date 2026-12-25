"""No-key hospital discovery using OpenStreetMap's public services."""

import json
import logging
import math
import threading
import time
from collections import OrderedDict
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.core.config import settings
from app.services.hospital_assets import listing_score, resolve_hospital_image_info

logger = logging.getLogger(__name__)


class OpenStreetMapError(Exception):
    """Raised when an OpenStreetMap service cannot return a usable result."""


class OpenStreetMapService:
    """Nominatim geocoding plus Overpass hospital discovery with fair-use safeguards."""

    _nominatim_lock = threading.Lock()
    _last_nominatim_request_at = 0.0
    _nearby_cache: OrderedDict = OrderedDict()
    _geocode_cache: OrderedDict = OrderedDict()
    _cache_lock = threading.Lock()
    _CACHE_MAX_ENTRIES = 100
    _CACHE_TTL_SECONDS = 60
    _GEOCODE_CACHE_TTL_SECONDS = 60 * 60 * 24

    @staticmethod
    def _headers() -> dict[str, str]:
        return {"Accept": "application/json", "User-Agent": settings.OPENSTREETMAP_USER_AGENT}

    @classmethod
    def _read_json(cls, request: Request) -> dict[str, Any] | list[Any]:
        try:
            with urlopen(request, timeout=settings.OPENSTREETMAP_REQUEST_TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise OpenStreetMapError(f"OpenStreetMap request failed ({exc.code}). Please try again shortly.") from exc
        except (URLError, TimeoutError) as exc:
            raise OpenStreetMapError("OpenStreetMap could not be reached. Please try again.") from exc
        except (ValueError, UnicodeDecodeError) as exc:
            raise OpenStreetMapError("OpenStreetMap returned an unreadable response.") from exc

    @staticmethod
    def _overpass_endpoints() -> tuple[str, ...]:
        endpoints = tuple(
            endpoint.strip().rstrip("/")
            for endpoint in settings.OPENSTREETMAP_OVERPASS_URLS.split(",")
            if endpoint.strip()
        )
        if not endpoints:
            raise OpenStreetMapError("No OpenStreetMap hospital directory endpoint is configured.")
        return endpoints

    @classmethod
    def _query_overpass(cls, query: str) -> dict[str, Any]:
        failures: list[str] = []
        for endpoint in cls._overpass_endpoints():
            request = Request(
                endpoint,
                data=urlencode({"data": query}).encode("utf-8"),
                method="POST",
                headers={**cls._headers(), "Content-Type": "application/x-www-form-urlencoded"},
            )
            try:
                data = cls._read_json(request)
                if isinstance(data, dict):
                    return data
                failures.append(f"{endpoint}: invalid response")
            except OpenStreetMapError as exc:
                failures.append(f"{endpoint}: {exc}")

        logger.warning("All OpenStreetMap hospital directory endpoints failed: %s", " | ".join(failures))
        raise OpenStreetMapError("Live OpenStreetMap hospital data is temporarily unavailable.")

    @staticmethod
    def _distance_km(lat: float, lon: float, place_lat: float, place_lon: float) -> float:
        earth_radius_km = 6371.0
        d_lat = math.radians(place_lat - lat)
        d_lon = math.radians(place_lon - lon)
        a = (
            math.sin(d_lat / 2) ** 2
            + math.cos(math.radians(lat))
            * math.cos(math.radians(place_lat))
            * math.sin(d_lon / 2) ** 2
        )
        return round(earth_radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)

    @staticmethod
    def _address(tags: dict[str, str]) -> str:
        parts = [
            tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:suburb"),
            tags.get("addr:city"), tags.get("addr:state"), tags.get("addr:postcode"),
        ]
        return tags.get("addr:full") or ", ".join(part for part in parts if part) or "Address not published"

    @classmethod
    def _cached_nearby(cls, key: tuple[float, float, int, int]) -> Optional[list[dict[str, Any]]]:
        with cls._cache_lock:
            entry = cls._nearby_cache.get(key)
            if entry and time.monotonic() - entry[0] < cls._CACHE_TTL_SECONDS:
                cls._nearby_cache.move_to_end(key)
                return entry[1]
            if entry:
                del cls._nearby_cache[key]
        return None

    @classmethod
    def _store_nearby(cls, key: tuple[float, float, int, int], hospitals: list[dict[str, Any]]) -> None:
        with cls._cache_lock:
            cls._nearby_cache[key] = (time.monotonic(), hospitals)
            cls._nearby_cache.move_to_end(key)
            while len(cls._nearby_cache) > cls._CACHE_MAX_ENTRIES:
                cls._nearby_cache.popitem(last=False)

    @classmethod
    def nearby_hospitals(
        cls, lat: float, lon: float, radius_meters: Optional[int] = None, limit: Optional[int] = None
    ) -> list[dict[str, Any]]:
        radius = min(max(radius_meters or settings.OPENSTREETMAP_SEARCH_RADIUS_METERS, 1), 50000)
        result_limit = min(max(limit or settings.OPENSTREETMAP_MAX_RESULTS, 1), 20)
        cache_key = (round(lat, 3), round(lon, 3), radius, result_limit)
        cached = cls._cached_nearby(cache_key)
        if cached is not None:
            return cached

        query = (
            "[out:json][timeout:20];"
            f"(nwr[\"amenity\"=\"hospital\"](around:{radius},{lat},{lon});"
            f"nwr[\"healthcare\"=\"hospital\"](around:{radius},{lat},{lon}););"
            f"out center tags {result_limit};"
        )
        data = cls._query_overpass(query)

        hospitals: list[dict[str, Any]] = []
        seen: set[str] = set()
        for element in data.get("elements", []):
            tags = element.get("tags") or {}
            center = element.get("center") or {}
            place_lat = element.get("lat", center.get("lat"))
            place_lon = element.get("lon", center.get("lon"))
            if place_lat is None or place_lon is None:
                continue
            place_id = f"{element.get('type', 'node')}/{element.get('id')}"
            if place_id in seen:
                continue
            seen.add(place_id)
            hospital_name = tags.get("name") or tags.get("operator") or "Unnamed hospital"
            image_info = resolve_hospital_image_info(
                name=hospital_name,
                city=tags.get("addr:city"),
                state=tags.get("addr:state"),
                fallback_identifier=place_id,
                existing_image_url=tags.get("image"),
            )
            hospitals.append(
                {
                    "id": place_id,
                    "source": "openstreetmap",
                    "place_id": place_id,
                    "name": hospital_name,
                    "address": cls._address(tags),
                    "latitude": place_lat,
                    "longitude": place_lon,
                    "phone": tags.get("contact:phone") or tags.get("phone"),
                    "rating": listing_score(place_id),
                    "review_count": 0,
                    # Google Maps URLs open a real map/search on all supported devices
                    # without requiring a Maps API key. Public-place fields still come
                    # from OpenStreetMap and are never presented as MedNexora-verified.
                    "map_uri": f"https://www.google.com/maps/search/?api=1&query={place_lat},{place_lon}",
                    "website_uri": tags.get("contact:website") or tags.get("website"),
                    "business_status": None,
                    "open_now": None,
                    "opening_hours": [tags["opening_hours"]] if tags.get("opening_hours") else [],
                    "primary_type": tags.get("healthcare") or tags.get("amenity") or "hospital",
                    "types": [value for value in (tags.get("amenity"), tags.get("healthcare")) if value],
                    "image_url": image_info["image_url"],
                    "image_file_name": image_info["image_file_name"],
                    "image_status": image_info["image_status"],
                    "photo_search_url": image_info["photo_search_url"],
                    "google_maps_photos_url": image_info["google_maps_photos_url"],
                    "dataset_hospital_id": image_info["dataset_hospital_id"],
                    "photo_attributions": [],
                    "distance_km": cls._distance_km(lat, lon, place_lat, place_lon),
                    "emergency_available": None,
                    "total_beds": None,
                    "departments": [],
                    "location_precision": "live",
                }
            )
        hospitals.sort(key=lambda hospital: hospital["distance_km"])
        hospitals = hospitals[:result_limit]
        cls._store_nearby(cache_key, hospitals)
        return hospitals

    @classmethod
    def geocode(cls, address: str) -> dict[str, Any]:
        cache_key = " ".join(address.lower().split())
        with cls._cache_lock:
            cached = cls._geocode_cache.get(cache_key)
            if cached and time.monotonic() - cached[0] < cls._GEOCODE_CACHE_TTL_SECONDS:
                cls._geocode_cache.move_to_end(cache_key)
                return cached[1]
            if cached:
                del cls._geocode_cache[cache_key]
        with cls._nominatim_lock:
            remaining_delay = 1 - (time.monotonic() - cls._last_nominatim_request_at)
            if remaining_delay > 0:
                time.sleep(remaining_delay)
            query = urlencode({"q": address, "format": "jsonv2", "limit": 1})
            request = Request(f"{settings.OPENSTREETMAP_NOMINATIM_URL}?{query}", headers=cls._headers())
            data = cls._read_json(request)
            cls._last_nominatim_request_at = time.monotonic()

        if not isinstance(data, list) or not data:
            raise OpenStreetMapError("Location could not be found. Try a more specific address or city.")
        result = data[0]
        try:
            result = {
                "address": result.get("display_name", address),
                "latitude": float(result["lat"]),
                "longitude": float(result["lon"]),
            }
            with cls._cache_lock:
                cls._geocode_cache[cache_key] = (time.monotonic(), result)
                cls._geocode_cache.move_to_end(cache_key)
                while len(cls._geocode_cache) > cls._CACHE_MAX_ENTRIES:
                    cls._geocode_cache.popitem(last=False)
            return result
        except (KeyError, TypeError, ValueError) as exc:
            raise OpenStreetMapError("OpenStreetMap returned an invalid location response.") from exc
