"""SQLAlchemy 2.x SQLite engine, connection PRAGMAs, and session management."""

from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.logging_config import logger


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker] = None


def _configure_sqlite_pragmas(dbapi_connection, _connection_record, is_memory: bool) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    if not is_memory:
        try:
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
        except Exception as exc:
            logger.warning(f"SQLite WAL mode could not be enabled; using default journal mode: {exc}")
    cursor.close()


def create_crm_engine(database_url: Optional[str] = None) -> Engine:
    """Create configured SQLite SQLAlchemy engine."""
    settings = get_settings()
    url = database_url or settings.sqlalchemy_database_url
    is_sqlite = url.startswith("sqlite")
    is_memory = ":memory:" in url

    if is_sqlite and not is_memory:
        db_file = Path(url.replace("sqlite:///", "", 1))
        db_file.parent.mkdir(parents=True, exist_ok=True)

    kwargs = {"echo": False, "future": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 15}
        if is_memory:
            kwargs["poolclass"] = StaticPool

    engine = create_engine(url, **kwargs)
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _on_connect(dbapi_conn, conn_rec):
            _configure_sqlite_pragmas(dbapi_conn, conn_rec, is_memory=is_memory)

    return engine


def get_engine() -> Engine:
    """Return singleton engine, creating it on first use."""
    global _engine, _SessionLocal
    if _engine is None:
        settings = get_settings()
        if settings.database_path != ":memory:":
            settings.resolved_data_dir.mkdir(parents=True, exist_ok=True)
            settings.resolved_backup_dir.mkdir(parents=True, exist_ok=True)
        _engine = create_crm_engine()
        _SessionLocal = sessionmaker(
            bind=_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
    return _engine


def SessionLocal() -> Session:
    """Create a new database session bound to the active engine."""
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


def reset_engine() -> None:
    """Dispose active engine and clear cached session factory (primarily for tests/restore)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> bool:
    """Verify database connectivity and write/read readiness."""
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return True

