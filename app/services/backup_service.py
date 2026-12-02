"""Safe online SQLite database backup, verification, and isolated restore service."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Dict, List, Optional

from app.config import get_settings
from app.database.database import reset_engine
from app.exceptions import ValidationError
from app.logging_config import logger
from app.utils.datetime_utils import format_local_datetime

EXPECTED_CORE_TABLES = {"users", "courses", "leads", "activities", "follow_ups", "admissions"}


def create_sqlite_backup(
    *,
    source_db_path: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
    prefix: str = "nobeth_crm_backup",
) -> Path:
    """Create a consistent SQLite backup using sqlite3.Connection.backup()."""
    settings = get_settings()
    src_path = source_db_path or settings.resolved_database_path
    if str(src_path) == ":memory:" or not src_path.exists():
        raise ValidationError("Live SQLite database file does not exist for backup.")

    dest_dir = backup_dir or settings.resolved_backup_dir
    dest_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest_path = dest_dir / f"{prefix}_{stamp}.db"
    counter = 1
    while dest_path.exists():
        dest_path = dest_dir / f"{prefix}_{stamp}_{counter}.db"
        counter += 1

    src_conn = sqlite3.connect(str(src_path), timeout=15)
    dst_conn = sqlite3.connect(str(dest_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    verify_backup_integrity(dest_path)
    logger.info(f"Created verified SQLite backup: {dest_path.name}")
    return dest_path


def verify_backup_integrity(backup_path: Path) -> Dict[str, object]:
    """Run SQLite PRAGMA integrity_check and confirm core CRM tables exist."""
    if not backup_path.exists() or not backup_path.is_file():
        raise ValidationError(f"Backup file not found: {backup_path}")

    conn = sqlite3.connect(str(backup_path))
    try:
        integrity = conn.execute("PRAGMA integrity_check;").fetchone()
        if not integrity or integrity[0] != "ok":
            raise ValidationError("SQLite integrity check failed for backup file.")

        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        missing = EXPECTED_CORE_TABLES - tables
        if missing:
            raise ValidationError(
                f"Backup file is missing required CRM tables: {', '.join(sorted(missing))}"
            )
    finally:
        conn.close()

    return {"ok": True, "size_bytes": backup_path.stat().st_size, "tables_verified": len(EXPECTED_CORE_TABLES)}


def restore_sqlite_backup(
    backup_path: Path,
    *,
    target_db_path: Optional[Path] = None,
    create_safety_backup: bool = True,
) -> Path:
    """
    Restore a verified SQLite backup onto target_db_path safely.
    Creates a pre-restore safety backup if target already exists.
    """
    verify_backup_integrity(backup_path)
    settings = get_settings()
    target = target_db_path or settings.resolved_database_path

    if create_safety_backup and target.exists():
        create_sqlite_backup(
            source_db_path=target,
            backup_dir=backup_path.parent,
            prefix="pre_restore_safety",
        )

    # Dispose active SQLAlchemy engine if restoring the live configured DB
    if target.resolve() == settings.resolved_database_path.resolve():
        reset_engine()

    target.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(str(backup_path))
    dst_conn = sqlite3.connect(str(target), timeout=15)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    verify_backup_integrity(target)
    logger.info(f"Restored SQLite database from backup {backup_path.name}")
    return target


def list_backups() -> List[Dict[str, object]]:
    """List available backup files in the private backup directory."""
    settings = get_settings()
    bdir = settings.resolved_backup_dir
    if not bdir.exists():
        return []

    items: List[Dict[str, object]] = []
    for p in sorted(bdir.glob("*.db"), key=lambda x: x.stat().st_mtime, reverse=True):
        mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
        items.append(
            {
                "filename": p.name,
                "size_bytes": p.stat().st_size,
                "created_at_display": format_local_datetime(mtime, settings.timezone) or "",
            }
        )
    return items

