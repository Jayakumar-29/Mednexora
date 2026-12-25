from typing import Optional
from pydantic import BaseModel


class LocationUpdateRequest(BaseModel):
    latitude: float
    longitude: float
    address: Optional[str] = None
    city: Optional[str] = None
    accuracy: Optional[float] = None
    timestamp: Optional[float] = None


class LocationResponse(BaseModel):
    success: bool
    message: str
    latitude: float
    longitude: float
    location_name: str
