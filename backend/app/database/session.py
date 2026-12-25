import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

logger = logging.getLogger(__name__)

Base = declarative_base()

# Attempt to connect to PostgreSQL. If unavailable and fallback is enabled, use SQLite for zero-setup local dev.
engine = None

if settings.DATABASE_URL and settings.DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False}
    )
    logger.info("Using SQLite database for local development: %s", settings.DATABASE_URL)
else:
    try:
        test_engine = create_engine(
            settings.DATABASE_URL,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3} if "psycopg2" in settings.DATABASE_URL else {}
        )
        with test_engine.connect() as conn:
            pass
        engine = test_engine
        logger.info(f"Connected to PostgreSQL database: {settings.DATABASE_URL.split('@')[-1]}")
    except Exception as e:
        if settings.ALLOW_SQLITE_FALLBACK:
            logger.warning(
                f"Could not connect to PostgreSQL ({e}). "
                f"Falling back to SQLite database at {settings.FALLBACK_SQLITE_URL} for local development."
            )
            engine = create_engine(
                settings.FALLBACK_SQLITE_URL,
                connect_args={"check_same_thread": False}
            )
        else:
            raise e

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """Dependency that provides a database session and ensures cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
