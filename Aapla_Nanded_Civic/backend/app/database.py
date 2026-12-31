from functools import lru_cache
import os

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DEV, database_url


class Base(DeclarativeBase):
    pass


def _int_setting(name: str, default: int, minimum: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return value


@lru_cache
def get_engine():
    url = make_url(database_url())
    if not DEV and url.get_backend_name() != "postgresql":
        raise RuntimeError("Production requires PostgreSQL.")
    if url.get_backend_name() == "sqlite":
        engine = create_engine(url, pool_pre_ping=True, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")
        return engine

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=_int_setting("DB_POOL_SIZE", 5, 1),
        max_overflow=_int_setting("DB_MAX_OVERFLOW", 5, 0),
        pool_timeout=_int_setting("DB_POOL_TIMEOUT_SECONDS", 10, 1),
        pool_recycle=_int_setting("DB_POOL_RECYCLE_SECONDS", 1800, 1),
    )


@lru_cache
def get_session_factory():
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db():
    """FastAPI dependency; callers explicitly commit successful writes."""
    with get_session_factory()() as session:
        yield session
