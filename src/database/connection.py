"""Database connection management for Crease Capital."""

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

# Load environment variables from .env file
env_path = Path(__file__).parent.parent.parent.parent / ".env"
if env_path.exists():
    load_dotenv(env_path)


def get_database_url() -> str:
    """
    Construct database URL from environment variables.

    Returns:
        PostgreSQL connection string
    """
    db = os.getenv("POSTGRES_DB", "crease_capital")
    user = os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD", "postgres")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")

    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


def create_db_engine(database_url: str = None, echo: bool = False):
    """
    Create SQLAlchemy engine with retry logic.

    Args:
        database_url: Optional database URL (uses env vars if not provided)
        echo: Whether to echo SQL statements (for debugging)

    Returns:
        SQLAlchemy engine instance
    """
    if database_url is None:
        database_url = get_database_url()

    return create_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,  # Verify connections before use
        pool_recycle=3600,  # Recycle connections after 1 hour
    )


def get_session_factory(engine=None):
    """
    Get a session factory bound to an engine.

    Args:
        engine: Optional SQLAlchemy engine (creates default if not provided)

    Returns:
        Session maker configured with the engine
    """
    if engine is None:
        engine = create_db_engine()

    return sessionmaker(bind=engine)


@contextmanager
def get_db_session(engine=None) -> Generator[Session, None, None]:
    """
    Context manager for database sessions.

    Usage:
        with get_db_session() as session:
            snapshot = session.query(LineSnapshot).first()

    Args:
        engine: Optional SQLAlchemy engine

    Yields:
        SQLAlchemy Session object
    """
    session_factory = get_session_factory(engine)
    session = session_factory()

    try:
        yield session
        session.commit()
    except SQLAlchemyError as e:
        session.rollback()
        raise e
    finally:
        session.close()


def init_database(engine=None):
    """
    Initialize database by creating all tables.

    Args:
        engine: Optional SQLAlchemy engine

    Note:
        Use Alembic migrations for production deployments.
        This function is useful for testing and development.
    """
    from src.database.models import Base

    if engine is None:
        engine = create_db_engine()

    Base.metadata.create_all(bind=engine)
