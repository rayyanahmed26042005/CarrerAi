import logging
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlparse
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T")


class Base(DeclarativeBase):
    pass


def _build_engine() -> tuple[Engine, str | None]:
    """Builds the SQLAlchemy engine safely without leaking credentials in logs or errors."""
    settings = get_settings()
    raw_url = settings.normalized_database_url

    if settings.is_psql_command:
        err = (
            "DATABASE_URL contains a `psql` CLI command instead of a SQLAlchemy PostgreSQL URI. "
            "Replace it with: postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres?sslmode=require"
        )
        logger.warning(err)
        fallback = f"sqlite:///{(Path(__file__).resolve().parents[2] / 'data' / 'careerpilot.db').as_posix()}"
        return _create_sqlite_engine(fallback), err

    if raw_url.startswith("sqlite:///"):
        return _create_sqlite_engine(raw_url), None

    try:
        connect_args: dict[str, Any] = {}
        # Disable server-side prepared statements when behind Supabase PgBouncer transaction pooler (port 6543)
        if ":6543" in raw_url:
            connect_args["prepare_threshold"] = None
        eng = create_engine(
            raw_url,
            connect_args=connect_args,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_recycle=1800,
        )
        return eng, None
    except Exception as exc:
        err = f"Invalid DATABASE_URL configuration: {type(exc).__name__}"
        logger.error(err)
        fallback = f"sqlite:///{(Path(__file__).resolve().parents[2] / 'data' / 'careerpilot.db').as_posix()}"
        return _create_sqlite_engine(fallback), err


def _create_sqlite_engine(url: str) -> Engine:
    db_file = Path(url.replace("sqlite:///", "", 1))
    if not db_file.is_absolute():
        db_file = Path.cwd() / db_file
    db_file.parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(
        url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )

    @event.listens_for(eng, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return eng


engine, DB_CONFIG_ERROR = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def transactional_session() -> Generator[Session, None, None]:
    """Shared transaction manager with automatic commit/rollback for LangGraph agents & workers."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def with_db_retry(fn: Callable[[], T], max_attempts: int = 3, delay_seconds: float = 0.5) -> T:
    """Retries transient OperationalError database calls with linear backoff."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except OperationalError as exc:
            last_exc = exc
            if attempt == max_attempts:
                break
            time.sleep(delay_seconds * attempt)
    assert last_exc is not None
    raise last_exc


def check_database_health() -> dict[str, Any]:
    """Performs a live SELECT 1 health check and reports dialect/host/latency without credentials."""
    settings = get_settings()
    if DB_CONFIG_ERROR:
        return {
            "connected": False,
            "configured_dialect": "postgresql" if "postgres" in settings.database_url.lower() else "unknown",
            "active_fallback": engine.dialect.name,
            "config_error": DB_CONFIG_ERROR,
        }

    host = engine.url.host if engine.dialect.name != "sqlite" else "local_sqlite"
    t0 = time.monotonic()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            latency_ms = round((time.monotonic() - t0) * 1000, 2)
        return {
            "connected": True,
            "dialect": engine.dialect.name,
            "is_supabase_postgres": engine.dialect.name == "postgresql" and bool(host and "supabase" in host),
            "host": host,
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        return {
            "connected": False,
            "dialect": engine.dialect.name,
            "host": host,
            "error": str(exc),
        }


def init_db() -> None:
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
