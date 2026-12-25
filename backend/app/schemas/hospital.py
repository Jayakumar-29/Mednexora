from datetime import datetime
from typing import List, Literal, Optional, Union, Dict, Any
from pydantic import BaseModel, Field


class HospitalImageOut(BaseModel):
    id: int
    image_url: str
    image_type: str
    caption: Optional[str] = None
    display_order: int = 0
    source: str = "MedNexora"

    class Config:
        from_attributes = True


class TreatmentOut(BaseModel):
    id: int
    department_id: int
    hospital_id: int
    treatment_name: str
    description: Optional[str] = None
    treatment_category: str = "Consultation"
    emergency_supported: bool = False
    appointment_required: bool = True
    available: bool = True
    estimated_cost: Optional[str] = None

    class Config:
        from_attributes = True


class DepartmentOut(BaseModel):
    id: int
    hospital_id: Optional[int] = None
    name: str
    description: Optional[str] = None
    available: bool = True
    emergency_available: bool = False
    treatments: List[TreatmentOut] = []

    class Config:
        from_attributes = True


class HospitalOut(BaseModel):
    id: Union[int, str]
    source: str = "mednexora"
    place_id: Optional[str] = None
    hospital_code: Optional[str] = None
    name: str
    hospital_type: str = "Multispeciality Hospital"
    ownership_category: Optional[str] = None
    specializations_text: Optional[str] = None
    description: Optional[str] = None
    address: str
    area: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    state: str = "Tamil Nadu"
    country: str = "India"
    postal_code: Optional[str] = None
    latitude: float
    longitude: float
    phone: Optional[str] = None
    emergency_phone: Optional[str] = None
    website: Optional[str] = None
    google_maps_url: Optional[str] = None
    
    # Operational
    is_open: bool = True
    working_hours: str = "24 Hours Open"
    emergency_available: Optional[bool] = True
    is_24x7: bool = True
    pharmacy_available: bool = True
    laboratory_available: bool = True
    ambulance_available: bool = True
    icu_available: bool = True
    blood_bank_available: bool = True
    diagnostic_facilities: bool = True
    parking_available: bool = True
    accessibility_facilities: bool = True
    total_beds: Optional[int] = 150

    # Separated Ratings
    external_rating: Optional[float] = 4.5
    external_rating_count: int = 1200
    mednexora_rating: Optional[float] = 4.7
    mednexora_rating_count: int = 250
    rating: Optional[float] = 4.6

    # Verification
    verified_by_mednexora: bool = True
    verification_status: str = "VERIFIED"
    verification_note: Optional[str] = None
    mednexora_status: Optional[str] = None
    approved_for_listing: bool = True
    active: bool = True
    appointment_enabled: bool = False
    verified_at: Optional[datetime] = None

    image_url: Optional[str] = None
    image_file_name: Optional[str] = None
    image_status: Optional[str] = None
    photo_search_url: Optional[str] = None
    google_maps_photos_url: Optional[str] = None
    dataset_hospital_id: Optional[str] = None
    review_count: Optional[int] = None
    map_uri: Optional[str] = None
    website_uri: Optional[str] = None
    photo_attributions: List[str] = []
    images: List[HospitalImageOut] = []
    departments: List[DepartmentOut] = []
    distance_km: Optional[float] = None
    travel_time_minutes: Optional[int] = None
    location_precision: Optional[str] = None
    matched_health_issue: Optional[str] = None
    matched_treatment: Optional[str] = None
    matched_department: Optional[str] = None

    class Config:
        from_attributes = True


class HospitalDetailOut(HospitalOut):
    doctor_count: int = 0
    doctors: List[Dict[str, Any]] = []
    facilities: List[str] = []
    treatments: List[TreatmentOut] = []


class HospitalSearchRequest(BaseModel):
    query: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    city: Optional[str] = None


class HospitalSearchResponse(BaseModel):
    query: str
    issue_no: Optional[int] = None
    detected_specialty: Optional[str] = None
    category: Optional[str] = None
    urgency: Optional[str] = None
    confidence: Optional[float] = None
    latency_ms: Optional[float] = None
    matched_condition: Optional[str] = None
    possible_causes: Optional[str] = None
    general_management: Optional[str] = None
    initial_care: Optional[str] = None
    usual_treatment: Optional[str] = None
    when_to_seek_care: Optional[str] = None
    safety_note: Optional[str] = None
    explanation: Optional[str] = None
    suggested_treatments: List[str] = []
    related_issues: List[Dict[str, Any]] = []
    is_emergency: bool = False
    needs_follow_up: bool = False
    follow_up_question: Optional[str] = None
    crisis_alert: bool = False
    crisis_helpline: Optional[str] = None
    navigation_disclaimer: str
    total_results: int
    hospitals: List[HospitalOut]


class HospitalCreateRequest(BaseModel):
    hospital_code: Optional[str] = None
    name: str = Field(..., min_length=2, max_length=200)
    hospital_type: str = "Multispeciality Hospital"
    ownership_category: Optional[str] = "Private"
    specializations_text: Optional[str] = "To be verified"
    description: Optional[str] = None
    address: str = "To be verified"
    area: Optional[str] = None
    city: str = "Coimbatore"
    district: Optional[str] = None
    state: str = "Tamil Nadu"
    postal_code: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone: str = "To be verified"
    emergency_phone: Optional[str] = None
    website: Optional[str] = "To be verified"
    working_hours: str = "To be verified"
    emergency_available: bool = False
    is_24x7: bool = False
    total_beds: int = 100
    image_url: Optional[str] = None
    external_place_id: Optional[str] = Field(None, max_length=150)
    approved_for_listing: bool = True
    verification_status: str = "PRELIMINARY"
    verification_note: Optional[str] = None


class HospitalUpdateRequest(BaseModel):
    hospital_code: Optional[str] = None
    name: Optional[str] = None
    hospital_type: Optional[str] = None
    ownership_category: Optional[str] = None
    specializations_text: Optional[str] = None
    description: Optional[str] = None
    address: Optional[str] = None
    area: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    postal_code: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone: Optional[str] = None
    emergency_phone: Optional[str] = None
    website: Optional[str] = None
    working_hours: Optional[str] = None
    is_open: Optional[bool] = None
    emergency_available: Optional[bool] = None
    is_24x7: Optional[bool] = None
    total_beds: Optional[int] = None
    approved_for_listing: Optional[bool] = None
    verification_status: Optional[str] = None
    verification_note: Optional[str] = None


class GeocodeRequest(BaseModel):
    address: str = Field(min_length=2, max_length=300)


class GeocodeResponse(BaseModel):
    address: str
    latitude: float
    longitude: float
