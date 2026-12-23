"""MySQL connection configuration and session management."""

import logging
from collections.abc import Generator

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.config import PROJECT_ROOT
from backend.app.database.base import Base


logger = logging.getLogger(__name__)


class DatabaseError(RuntimeError):
    """Raised when a database operation cannot be completed."""


class DatabaseSettings(BaseSettings):
    """Database settings loaded from environment variables."""

    database_url: str

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_prefix="",
        extra="ignore",
    )


def create_database_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine with safe test database behavior."""

    engine_options = {"pool_pre_ping": True}
    if database_url.startswith("mysql"):
        engine_options["pool_recycle"] = 1800
    if database_url.startswith("sqlite"):
        engine_options["connect_args"] = {"check_same_thread": False}
        if ":memory:" in database_url:
            engine_options["poolclass"] = StaticPool
    return create_engine(database_url, **engine_options)


settings = DatabaseSettings()
engine = create_database_engine(settings.database_url)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def create_database_tables() -> None:
    """Create ORM tables when they do not already exist."""

    from backend.app.models.prediction import (  # noqa: F401
        FeatureContributionRecord,
        PredictionRecord,
    )

    try:
        Base.metadata.create_all(bind=engine)
    except SQLAlchemyError as exc:
        logger.exception("Database table initialization failed.")
        raise DatabaseError("Database initialization failed.") from exc


def get_db() -> Generator[Session, None, None]:
    """Provide a transaction-scoped SQLAlchemy session."""

    session = SessionLocal()
    try:
        yield session
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        logger.exception("Database transaction failed.")
        raise DatabaseError("Database operation failed.") from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
