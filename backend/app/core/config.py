import os
from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "MedNexora"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api"
    
    # Security
    SECRET_KEY: str = "mednexora_super_secret_jwt_key_development_change_in_production_2025"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    
    # Database
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/mednexora_db"
    FALLBACK_SQLITE_URL: str = "sqlite:///./mednexora_dev.db"
    ALLOW_SQLITE_FALLBACK: bool = True
    
    # OTP Configuration
    OTP_EXPIRE_MINUTES: int = 10
    OTP_REQUEST_COOLDOWN_SECONDS: int = 60
    OTP_MAX_REQUESTS_PER_HOUR: int = 5
    SMS_PROVIDER: str = "mock"  # Options: mock, twilio
    SMS_DEFAULT_COUNTRY_CODE: str = "+91"
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""
    DEVELOPMENT_SHOW_OTP: bool = False  # Never enable this outside local development.

    # OpenStreetMap public services. These endpoints require no API key or billing.
    # Configure a real contact address in production so requests identify this app.
    OPENSTREETMAP_NOMINATIM_URL: str = "https://nominatim.openstreetmap.org/search"
    # Comma-separated endpoints. The second service is used only if the first
    # public Overpass instance is temporarily unavailable.
    OPENSTREETMAP_OVERPASS_URLS: str = (
        "https://overpass-api.de/api/interpreter,"
        "https://overpass.kumi.systems/api/interpreter"
    )
    OPENSTREETMAP_USER_AGENT: str = "MedNexora/1.0 (hospital finder)"
    # Keep the patient screen responsive when a public directory is slow.
    # Cached data and verified MedNexora partners remain available as fallback.
    OPENSTREETMAP_REQUEST_TIMEOUT_SECONDS: int = 8
    OPENSTREETMAP_SEARCH_RADIUS_METERS: int = 10000
    OPENSTREETMAP_MAX_RESULTS: int = 20

    # Google Places (New) is the preferred production discovery provider.  The
    # application continues to operate without this key by using the clearly
    # labelled public OpenStreetMap directory; no key is ever returned to the
    # browser or logged.
    GOOGLE_MAPS_API_KEY: str = ""
    GOOGLE_PLACES_SEARCH_RADIUS_METERS: int = 10000
    GOOGLE_PLACES_MAX_RESULTS: int = 20
    
    # LLM / GenAI Provider Configuration (OpenAI, Groq, Gemini)
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"

    # Online Appointment Payment Gateway (Razorpay)
    # Never simulate online payment confirmation; live verification requires these keys.
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    PAYMENT_SERVICE_CHARGE_INR: float = 0.0
    PAYMENT_TAX_PERCENT: float = 0.0
    
    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()
