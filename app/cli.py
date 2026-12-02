"""Administrative CLI commands for Nobeth Analytics CRM."""

import argparse
from getpass import getpass
from pathlib import Path
import sys

from app.config import get_settings
from app.database.database import SessionLocal
from app.database.demo_seed import DEFAULT_DEMO_DB_PATH, seed_demo_database, seed_primary_if_empty
from app.database.seed import seed_official_courses
from app.exceptions import CRMException
from app.main import run_database_migrations
from app.services.auth_service import create_admin_user, has_any_admin, reset_admin_password
from app.services.backup_service import (
    create_sqlite_backup,
    restore_sqlite_backup,
    verify_backup_integrity,
)


def cmd_create_admin(args: argparse.Namespace) -> int:
    run_database_migrations()
    settings = get_settings()
    email = args.email or input(
        f"Admin Email{f' [{settings.initial_admin_email}]' if settings.initial_admin_email else ''}: "
    ).strip()
    if not email and settings.initial_admin_email:
        email = settings.initial_admin_email

    full_name = args.name or input("Admin Full Name [Nobeth Admin]: ").strip() or "Nobeth Admin"
    password = args.password
    if not password:
        password = getpass("Admin Password (min 8 chars, include letter & number): ")
        confirm = getpass("Confirm Password: ")
        if password != confirm:
            print("Error: Passwords do not match.", file=sys.stderr)
            return 1

    db = SessionLocal()
    try:
        user = create_admin_user(db, email=email, full_name=full_name, password=password)
        print(f"[OK] Admin account created: {user.email} (ID: {user.id})")
        return 0
    except (CRMException, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


def cmd_reset_password(args: argparse.Namespace) -> int:
    run_database_migrations()
    email = args.email or input("Staff Email: ").strip()
    password = args.password
    if not password:
        password = getpass("New Password (min 8 chars, include letter & number): ")
        confirm = getpass("Confirm New Password: ")
        if password != confirm:
            print("Error: Passwords do not match.", file=sys.stderr)
            return 1

    db = SessionLocal()
    try:
        user = reset_admin_password(db, email=email, new_password=password)
        print(f"[OK] Password updated and active sessions invalidated for {user.email}.")
        return 0
    except (CRMException, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


def cmd_seed_courses(_args: argparse.Namespace) -> int:
    run_database_migrations()
    db = SessionLocal()
    try:
        count = seed_official_courses(db)
        print(f"[OK] Official Nobeth LMS courses check complete (inserted: {count}).")
        return 0
    finally:
        db.close()


def cmd_has_admin(_args: argparse.Namespace) -> int:
    run_database_migrations()
    db = SessionLocal()
    try:
        exists = has_any_admin(db)
        print("YES" if exists else "NO")
        return 0 if exists else 2
    finally:
        db.close()


def cmd_db_backup(_args: argparse.Namespace) -> int:
    run_database_migrations()
    try:
        path = create_sqlite_backup()
        print(f"[OK] Verified backup created: {path}")
        return 0
    except (CRMException, Exception) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


def cmd_db_restore(args: argparse.Namespace) -> int:
    backup_path = Path(args.file).resolve()
    try:
        info = verify_backup_integrity(backup_path)
        print(f"[CHECK] Backup valid ({info['size_bytes']} bytes, {info['tables_verified']} core tables).")
        if not args.yes:
            answer = input("This will replace the current database (after creating a safety backup). Type RESTORE to continue: ")
            if answer.strip() != "RESTORE":
                print("Cancelled.")
                return 1
        target = restore_sqlite_backup(backup_path, create_safety_backup=True)
        print(f"[OK] Database restored to: {target}")
        return 0
    except (CRMException, Exception) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


def cmd_seed_demo(args: argparse.Namespace) -> int:
    target = Path(args.db_path).resolve() if args.db_path else DEFAULT_DEMO_DB_PATH
    try:
        res = seed_demo_database(demo_db_path=target, reset=args.reset)
        if res["seeded"]:
            print(f"[OK] {res['message']}")
            print(f"     Demo DB   : {res['db_path']}")
            print(
                f"     Counts    : {res['leads']} leads | {res['courses']} courses | "
                f"{res['follow_ups']} follow-ups | {res['admissions']} admissions | {res['activities']} activities"
            )
            print(f"     Demo Login: {res['demo_admin_email']} / {res['demo_admin_password']}")
        else:
            print(f"[SKIP] {res['message']} ({res['db_path']})")
        return 0
    except (CRMException, ValueError, Exception) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


def cmd_seed_sample_if_empty(_args: argparse.Namespace) -> int:
    try:
        res = seed_primary_if_empty()
        if res["seeded"]:
            print(f"[OK] {res['message']}")
            print(f"     DB        : {res['db_path']}")
            print(f"     Backup    : {res['backup_path']}")
            print(f"     Admin     : {res['admin_email']} (unchanged)")
            print(
                f"     Counts    : {res['leads']} leads | {res['courses']} courses | "
                f"{res['follow_ups']} follow-ups | {res['admissions']} admissions | {res['activities']} activities"
            )
        else:
            print(f"[SKIP] {res['message']} ({res['db_path']})")
        return 0
    except (CRMException, ValueError, Exception) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Nobeth Analytics CRM CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("create-admin", help="Provision a staff administrator account")
    p_create.add_argument("--email", help="Administrator email address")
    p_create.add_argument("--name", help="Administrator full name")
    p_create.add_argument("--password", help="Administrator password (prefer interactive prompt)")
    p_create.set_defaults(func=cmd_create_admin)

    p_reset = sub.add_parser("reset-password", help="Reset a staff account password")
    p_reset.add_argument("--email", help="Staff email address")
    p_reset.add_argument("--password", help="New password (prefer interactive prompt)")
    p_reset.set_defaults(func=cmd_reset_password)

    p_seed = sub.add_parser("seed-courses", help="Seed verified official Nobeth LMS courses if empty")
    p_seed.set_defaults(func=cmd_seed_courses)

    p_has = sub.add_parser("has-admin", help="Exit 0 if an active admin exists, 2 otherwise")
    p_has.set_defaults(func=cmd_has_admin)

    p_bak = sub.add_parser("db-backup", help="Create and verify a safe SQLite backup")
    p_bak.set_defaults(func=cmd_db_backup)

    p_res = sub.add_parser("db-restore", help="Verify and restore a SQLite backup")
    p_res.add_argument("--file", required=True, help="Path to .db backup file")
    p_res.add_argument("--yes", action="store_true", help="Skip interactive confirmation")
    p_res.set_defaults(func=cmd_db_restore)

    p_demo = sub.add_parser("seed-demo", help="Seed an isolated demo SQLite database (never touches nobeth_crm.db)")
    p_demo.add_argument("--reset", action="store_true", help="Reset ONLY the isolated demo database before seeding")
    p_demo.add_argument("--db-path", help="Custom isolated demo SQLite path (default: data/demo/nobeth_crm_demo.db)")
    p_demo.set_defaults(func=cmd_seed_demo)

    p_sample = sub.add_parser("seed-sample-if-empty", help="Safely populate interconnected sample records ONLY if the active DB has 0 leads/admissions")
    p_sample.set_defaults(func=cmd_seed_sample_if_empty)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

