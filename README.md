# Nobeth Analytics CRM (Version 1.0)

**Official Lead Management and Student Admissions CRM for Nobeth Analytics.**

Nobeth Analytics CRM centralizes prospective student enquiries, counselling notes, manual call outcomes, follow-up reminders, confirmed admissions, and verified LMS student handoff in one lightweight, single-server Python application.

---

## 1. Product Purpose: CRM vs. LMS

Nobeth Analytics keeps admissions management and student learning cleanly separated:

| System | Responsibilities | Users |
| --- | --- | --- |
| **Nobeth Analytics CRM** | Website enquiry intake, lead pipeline (`New` -> `Contacted` -> `Interested` -> `Enrolled` / `Lost`), manual call logging, counselling notes, follow-up reminders, admission confirmation, and LMS handoff preparation/sync. | Nobeth Analytics staff / administrator only (students never log in to CRM). |
| **Nobeth LMS** | Student portal, mentor portal, course videos, study materials, quizzes, assignments, attendance, and certificates. | Mentors & enrolled students. |

---

## 2. Core Features (Version 1)

- **Dashboard (`/dashboard`)**: Dynamic local-time greeting (`Asia/Kolkata`), live KPI summary cards (`Total Leads`, `Follow-ups Due`, `Enrolled`, `Conversion Rate`), searchable/filterable paginated `Recent Leads` table, and interactive `Selected Lead Profile` panel with Notes, Activity timeline, Call, Add Note, and Set Follow-up actions.
- **Leads (`/leads` and `/leads/{id}`)**: Manual lead creation, multi-filter search (name, normalized phone, email, status, course, source, date range, follow-up state, archive state), duplicate detection on shared phone/email with staff resolution (`Keep as Separate Lead` or `Associate with Existing Lead`), editable fields, status transitions (`Lost` requires a reason; reopening preserves history), archive/restore without deleting historical data, and complete chronological activity history.
- **Manual Call Logging**: Clickable `tel:` link opens the device phone handler when available, paired with manual call result logging (`Answered`, `No Answer`, `Busy`, `Call Back Requested`, `Wrong Number`, `Not Interested`, `Other`), notes, idempotency protection against double clicks, and optional follow-up scheduling. Calls are never falsely marked as connected automatically.
- **Follow-ups (`/follow-ups`)**: Bucketed into **Overdue**, **Due Today**, **Upcoming**, **Completed**, and **Cancelled**, computed dynamically from UTC timestamps converted to `Asia/Kolkata`. Includes completion, rescheduling, reason-tracked cancellation, and automatic closure when a lead converts to `Enrolled` or `Lost`.
- **Admissions (`/admissions`)**: Transactional conversion from lead to confirmed admission (`ADM-YYYY-XXXX`), database-level uniqueness preventing duplicate admissions per lead, and full Nobeth LMS handoff tracking.
- **LMS Integration & Handoff**:
  - **Manual Handoff (Default, `LMS_INTEGRATION_ENABLED=false`)**: Exports verified student & course payloads as CSV or JSON (`POST /api/admissions/{id}/lms-export`), allows staff to create the account in Nobeth LMS, and records confirmed `lms_student_id` (`POST /api/admissions/{id}/lms-manual-confirmation`).
  - **Verified LMS API Sync (`LMS_INTEGRATION_ENABLED=true`)**: Connects to the verified Nobeth LMS FastAPI endpoints (`POST /api/v1/auth/login`, `GET /api/v1/mentor/courses`, `GET/POST /api/v1/mentor/students`, `POST /api/v1/mentor/students/{id}/enroll`) with timeout, error handling, duplicate student check, and exact sync status logging.
- **Public Website Enquiry Form (`/enquiry`)**: Standalone public page with active courses only, non-preselected explicit consent checkbox with timestamped consent storage, honeypot spam protection, IP-hashed rate limiting, request size limits, idempotency key deduplication, strict optional CORS allowlist (`ALLOWED_PUBLIC_ORIGINS`), and privacy-safe confirmation response.
- **Reports (`/reports`)**: Real SQLite queries across `All Time`, `This Month`, `Last 30 Days`, and `Custom Date Range`, displaying cohort conversion rate, pipeline status counts, course-wise breakdown, and lead-source breakdown.
- **Settings (`/settings`)**: Staff profile, password update (invalidating prior sessions), course catalog management (seeded with the 6 verified Nobeth LMS courses; activate/deactivate without breaking historical records), storage/timezone visibility, and verified SQLite online backup generation/download.

---

## 3. Architecture & Technology Stack

- **Single Application Server**: One FastAPI process (`uvicorn app.main:app --workers 1`) serving both Jinja2 HTML/CSS/Vanilla JS pages and JSON APIs.
- **Database**: Local SQLite (`data/nobeth_crm.db` by default) via SQLAlchemy 2.x + Alembic migrations, configured with `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and `WAL` journal mode.
- **Security**: Argon2id password hashing (`argon2-cffi`), signed HttpOnly session cookies (`itsdangerous`), double-submit session-bound CSRF validation (`X-CSRF-Token`), DB-backed login rate limiting, Content Security Policy (`script-src 'self'`), request size limits, and XSS-safe DOM rendering.
- **Python Version**: Python 3.11+.

---

## 4. Local Setup & Running on Windows

### Option A: One-Click Startup (`run.bat`)
Double-click `run.bat` (or run `.\run.bat` in Command Prompt / PowerShell). It automatically:
1. Creates or reuses `.venv`.
2. Installs dependencies from `requirements.txt` if missing.
3. Creates `.env` from `.env.example` (if `.env` does not exist) with a generated random `SESSION_SECRET_KEY` without ever overwriting an existing `.env`.
4. Creates `data/` and `data/backups/`, runs `alembic upgrade head`, and seeds the 6 official Nobeth LMS courses.
5. Prompts to create the primary staff administrator account if none exists yet.
6. Checks that the configured port (`127.0.0.1:8000`) is free without terminating unrelated processes.
7. Starts FastAPI in the foreground and opens `http://127.0.0.1:8000` in your default browser. Press `Ctrl+C` to stop cleanly.

### Option B: Manual CLI Setup
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Edit .env and set a random SESSION_SECRET_KEY
alembic upgrade head
python -m app.cli seed-courses
python -m app.cli create-admin
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Local URL: `http://127.0.0.1:8000`
Public Enquiry URL: `http://127.0.0.1:8000/enquiry`

### Option C: Isolated Demo Mode (Pre-populated Review Dataset)
To review the CRM with 20 interconnected fictional leads, 20 follow-ups, 5 admissions, and realistic notes/calls/reports **without touching your real `data/nobeth_crm.db` database**:

Double-click `run_demo.bat`, or run in PowerShell:
```powershell
.\.venv\Scripts\python.exe -m app.cli seed-demo
$env:DEMO_MODE="true"
$env:DATABASE_PATH="data/demo/nobeth_crm_demo.db"
$env:BACKUP_DIR="data/demo/backups"
.\.venv\Scripts\python.exe -m app.launcher
```
- **Demo Database**: `data/demo/nobeth_crm_demo.db`
- **Reset Demo Database**: `.\.venv\Scripts\python.exe -m app.cli seed-demo --reset`
- Outgoing `tel:` call links are disabled in demo mode while manual call logging remains active. `DEMO_MODE=true` is blocked when `APP_ENV=production`.

---

## 5. Administrative CLI Commands

```bash
# Provision primary staff administrator (never hardcoded)
python -m app.cli create-admin

# Reset staff password (invalidates all active sessions)
python -m app.cli reset-password

# Create a verified online SQLite backup inside data/backups/
python -m app.cli db-backup

# Verify and restore a SQLite backup (stop the web server first; creates a safety backup automatically)
python -m app.cli db-restore --file data/backups/<backup-file>.db
```

---

## 6. Daily Staff Workflows

1. **Add a Course**: Open **Settings** -> **+ Add Course** (or edit/activate/deactivate existing courses).
2. **Add a Lead**: Click **+ Add Lead** in the top bar (or receive enquiries automatically from `/enquiry`).
3. **Log a Call**: Open a lead -> click **Call** -> optionally launch device phone dialer via `tel:` -> select actual call outcome, add notes, and optionally schedule the next follow-up -> **Save Call Log**.
4. **Add / Edit Notes**: Open **Notes** tab -> **Add Note** -> use **Edit** on a note if corrections are needed (previous content is preserved in edit history).
5. **Follow-ups**: Click **Set Follow-up** on any active lead or manage all overdue/due-today/upcoming tasks in **Follow-ups**.
6. **Convert to Admission**: Open an eligible lead -> **Convert to Admission** -> confirm course, admission date, and student email -> **Confirm Admission**.
7. **LMS Handoff**: Open **Admissions** -> **Export CSV** / **Export JSON** -> create the student account in Nobeth LMS -> click **Confirm Transfer** and enter the LMS Student ID (or click **Sync LMS** if live API integration is enabled).

---

## 7. Production Deployment & Persistent Storage

### Startup Command
```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
```

### Production Persistent Storage Rules
- **Single Worker Only**: Always run with `--workers 1` and 1 replica because SQLite is embedded on local storage.
- **Persistent Disk Required**: Do **not** deploy SQLite onto an ephemeral container filesystem (such as Render free tier without a mounted persistent disk) for real student data, or data will be lost on restart/redeploy.
- Mount a persistent volume (e.g. `/var/data` as configured in `render.yaml`) and set:
  - `APP_ENV=production`
  - `DEBUG=false`
  - `DEMO_MODE=false`
  - `COOKIE_SECURE=true`
  - `DATA_DIR=/var/data`
  - `DATABASE_PATH=/var/data/nobeth_crm.db`
  - `BACKUP_DIR=/var/data/backups`
  - `SESSION_SECRET_KEY=<at-least-32-char-random-secret>`
- Run behind HTTPS so `Secure` cookies are enforced (`use_secure_cookies` defaults to `True` in production).
- **Important**: Automated backups are **not** triggered by a background scheduler inside Version 1; use **Settings -> Create Verified Backup** or schedule `python -m app.cli db-backup` externally and download/copy backups off-server regularly.

### Render Mentor Review Mode (Free Web Service)
To share a live preview URL on Render Free Tier (no persistent disk) populated with the 20-record isolated demo dataset (`demo.admin@example.com` / `DemoAdmin2026`):
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- Health Check Path: `/api/health`
- Environment Variables: `APP_ENV=staging`, `DEMO_MODE=true`, `COOKIE_SECURE=true`, `DATA_DIR=data/demo`, `DATABASE_PATH=data/demo/nobeth_crm_demo.db`, `BACKUP_DIR=data/demo/backups`, `TIMEZONE=Asia/Kolkata`, `SESSION_SECRET_KEY=<32+ char random secret>`

---

## 8. Embedding / Integrating with the External Nobeth Website

If your public website runs on another domain (for example `https://nobethanalytics.com`):
1. Set `ALLOWED_PUBLIC_ORIGINS=https://nobethanalytics.com` in `.env`.
2. Send `POST https://<crm-domain>/api/public/enquiries` with JSON body (`full_name`, `phone`, `email`, `course_id`, `message`, `consent_given: true`, `idempotency_key`) or link directly to `https://<crm-domain>/enquiry`.
3. Fetch active courses from `GET https://<crm-domain>/api/public/courses`.

---

## 9. Testing

Run the automated test suite against an isolated temporary SQLite test database:
```bash
.\.venv\Scripts\python.exe -m pytest tests -v
```

---

## 10. Troubleshooting

- **Port 8000 already in use**: Close the existing process using port 8000 or set `PORT=8001` in `.env` before running `run.bat`.
- **Cannot sign in after fresh install**: Run `python -m app.cli create-admin` to create the initial staff account.
- **Database locked error**: Ensure only a single Uvicorn process (`--workers 1`) is running against the SQLite file.
- **Production startup error about `SESSION_SECRET_KEY`**: Set a random secret of at least 32 characters in production environment variables.

---

## 11. Known Limitations & Potential Version 2 Additions

- **Single-node SQLite concurrency**: Designed for a small Nobeth admissions team on one server process (`--workers 1`).
- **In-app follow-up reminders**: Reminders appear inside the CRM dashboard and Follow-ups queue; SMS, email, and WhatsApp reminders are intentionally excluded from Version 1.
- **Future Version 2 ideas (not in v1)**: Automated WhatsApp/SMS/email reminders, optional Twilio/telephony integration, multi-counselor assignment, and scheduled off-site encrypted cloud backups.

