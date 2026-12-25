"""Google Places (New) integration for live hospital discovery.

Only public place facts are normalized here.  MedNexora operational data such
as doctors, departments and booking eligibility is joined by the API layer.
"""

import json
import logging
import math
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.core.config import settings
from app.services.hospital_assets import resolve_hospital_image_info

logger = logging.getLogger(__name__)


class GooglePlacesError(Exception):
    """Raised when the Google Places service cannot produce a safe result."""


class GooglePlacesService:
    _BASE_URL = "https://places.googleapis.com/v1"
    _GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
    _NEARBY_FIELDS = (
        "places.id,places.displayName,places.formattedAddress,places.location,"
        "places.primaryType,places.types,places.businessStatus,places.rating,"
        "places.userRatingCount,places.currentOpeningHours,places.nationalPhoneNumber,"
        "places.websiteUri,places.googleMapsUri,places.addressComponents"
    )
    _AUTOCOMPLETE_FIELDS = "suggestions.placePrediction.placeId,suggestions.placePrediction.text"

    @classmethod
    def configured(cls) -> bool:
        return bool(settings.GOOGLE_MAPS_API_KEY.strip())

    @classmethod
    def _read_json(cls, request: Request) -> dict[str, Any]:
        try:
            with urlopen(request, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
                if isinstance(data, dict):
                    return data
                raise GooglePlacesError("Google Maps returned an invalid response.")
        except HTTPError as exc:
            logger.warning("PLACES_API_ERROR status=%s", exc.code)
            raise GooglePlacesError("Live hospital discovery is unavailable. Check Maps API configuration or try again.") from exc
        except (URLError, TimeoutError, ValueError, UnicodeDecodeError) as exc:
            logger.warning("PLACES_API_ERROR %s", type(exc).__name__)
            raise GooglePlacesError("Live hospital discovery is temporarily unavailable. Please try again.") from exc

    @staticmethod
    def _distance_km(lat: float, lon: float, place_lat: float, place_lon: float) -> float:
        d_lat = math.radians(place_lat - lat)
        d_lon = math.radians(place_lon - lon)
        a = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(lat)) * math.cos(math.radians(place_lat)) * math.sin(d_lon / 2) ** 2
        return round(6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)

    @classmethod
    def _post(cls, path: str, payload: dict[str, Any], field_mask: str) -> dict[str, Any]:
        if not cls.configured():
            raise GooglePlacesError("Google Maps API is not configured. Live Google hospital discovery is disabled.")
        request = Request(
            f"{cls._BASE_URL}{path}",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": settings.GOOGLE_MAPS_API_KEY,
                "X-Goog-FieldMask": field_mask,
            },
        )
        return cls._read_json(request)

    @classmethod
    def nearby_hospitals(cls, lat: float, lon: float, radius_meters: int, limit: int = 20) -> list[dict[str, Any]]:
        radius = min(max(radius_meters, 1), 50000)
        result_limit = min(max(limit, 1), 20)
        logger.info("PLACES_REQUEST provider=google lat=%.5f lon=%.5f radius=%d", lat, lon, radius)
        data = cls._post(
            "/places:searchNearby",
            {
                "includedTypes": ["hospital"],
                "maxResultCount": result_limit,
                "rankPreference": "DISTANCE",
                "locationRestriction": {"circle": {"center": {"latitude": lat, "longitude": lon}, "radius": float(radius)}},
            },
            cls._NEARBY_FIELDS,
        )
        results = [cls._normalize(place, lat, lon) for place in data.get("places", [])]
        logger.info("PLACES_RESPONSE_COUNT provider=google count=%d", len(results))
        return sorted(results, key=lambda item: item["distance_km"])

    @classmethod
    def _normalize(cls, place: dict[str, Any], origin_lat: float, origin_lon: float) -> dict[str, Any]:
        location = place.get("location") or {}
        place_lat, place_lon = location.get("latitude"), location.get("longitude")
        if place_lat is None or place_lon is None:
            raise GooglePlacesError("Google Maps returned a hospital without a location.")
        display_name = place.get("displayName") or {}
        hospital_name = display_name.get("text") or "Unnamed hospital"
        hours = (place.get("currentOpeningHours") or {}).get("weekdayDescriptions") or []
        image_info = resolve_hospital_image_info(
            name=hospital_name,
            fallback_identifier=place.get("id"),
        )
        return {
            "id": f"google:{place.get('id')}", "source": "google_places", "place_id": place.get("id"),
            "name": hospital_name, "address": place.get("formattedAddress") or "Address not available",
            "latitude": float(place_lat), "longitude": float(place_lon), "phone": place.get("nationalPhoneNumber"),
            "rating": place.get("rating"), "review_count": place.get("userRatingCount"),
            "map_uri": place.get("googleMapsUri"), "website_uri": place.get("websiteUri"),
            "business_status": place.get("businessStatus"), "open_now": (place.get("currentOpeningHours") or {}).get("openNow"),
            "opening_hours": hours, "primary_type": place.get("primaryType"), "types": place.get("types") or [],
            "image_url": image_info["image_url"],
            "image_file_name": image_info["image_file_name"],
            "image_status": image_info["image_status"],
            "photo_search_url": image_info["photo_search_url"],
            "google_maps_photos_url": image_info["google_maps_photos_url"],
            "dataset_hospital_id": image_info["dataset_hospital_id"],
            "photo_attributions": [], "distance_km": cls._distance_km(origin_lat, origin_lon, float(place_lat), float(place_lon)),
            "emergency_available": None, "total_beds": None, "departments": [],
            "location_precision": "live",
        }

    @classmethod
    def geocode(cls, address: str) -> dict[str, Any]:
        if not cls.configured():
            raise GooglePlacesError("Google Maps API is not configured.")
        query = urlencode({"address": address, "key": settings.GOOGLE_MAPS_API_KEY})
        data = cls._read_json(Request(f"{cls._GEOCODE_URL}?{query}"))
        result = (data.get("results") or [None])[0]
        location = (result or {}).get("geometry", {}).get("location")
        if data.get("status") != "OK" or not location:
            raise GooglePlacesError("Location could not be found. Try a more specific address or city.")
        return {"address": result.get("formatted_address", address), "latitude": float(location["lat"]), "longitude": float(location["lng"])}

    @classmethod
    def autocomplete(cls, input_text: str) -> list[dict[str, str]]:
        if not input_text.strip():
            return []
        data = cls._post("/places:autocomplete", {"input": input_text, "includedRegionCodes": ["IN"]}, cls._AUTOCOMPLETE_FIELDS)
        results = []
        for suggestion in data.get("suggestions", []):
            prediction = suggestion.get("placePrediction") or {}
            text = (prediction.get("text") or {}).get("text")
            place_id = prediction.get("placeId")
            if text and place_id:
                results.append({"place_id": place_id, "text": text})
        return results
