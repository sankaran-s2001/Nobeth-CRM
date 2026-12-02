"""FastAPI single-server application factory, lifecycle, security middleware, and routing."""

from contextlib import asynccontextmanager
from pathlib import Path
import time
from urllib.parse import urlparse
import uuid

from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.api import (
    admissions,
    auth,
    courses,
    dashboard,
    followups,
    health,
    leads,
    pages,
    public,
    reports,
    settings as settings_api,
)
from app.config import PROJECT_ROOT, get_settings
from app.database.database import Base, SessionLocal, get_engine, reset_engine
from app.database.seed import seed_official_courses
from app.exceptions import CRMException
from app.logging_config import configure_logging, logger, request_id_ctx
from app.schemas.common import ErrorResponse, FieldError

STATIC_DIR = Path(__file__).resolve().parent / "static"


def run_database_migrations() -> None:
    """Run Alembic migrations (or create_all for in-memory test DBs) and seed official courses."""
    settings = get_settings()
    if settings.database_path == ":memory:":
        engine = get_engine()
        Base.metadata.create_all(bind=engine)
    else:
        settings.resolved_data_dir.mkdir(parents=True, exist_ok=True)
        settings.resolved_backup_dir.mkdir(parents=True, exist_ok=True)
        alembic_cfg = AlembicConfig(str(PROJECT_ROOT / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
        alembic_cfg.set_main_option("sqlalchemy.url", settings.sqlalchemy_database_url)
        command.upgrade(alembic_cfg, "head")

    db = SessionLocal()
    try:
        seeded = seed_official_courses(db)
        if seeded:
            logger.info(f"Seeded {seeded} official Nobeth Analytics LMS courses.")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and graceful shutdown lifecycle."""
    settings = get_settings()
    configure_logging(debug=settings.debug)
    logger.info(f"Starting {settings.app_name} v{__version__} [{settings.app_env}]")
    run_database_migrations()
    if settings.demo_mode and not settings.is_production and settings.database_path != ":memory:":
        from app.database.demo_seed import ensure_demo_data_seeded_in_current_db

        if ensure_demo_data_seeded_in_current_db():
            logger.info("Auto-seeded isolated Demo Mode dataset on startup.")
    yield
    logger.info(f"Shutting down {settings.app_name}")
    reset_engine()


def create_app() -> FastAPI:
    """Build configured single-server FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_context_and_security_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()

        try:
            # 1. Enforce max request body size before reading payload
            max_bytes = settings.max_request_body_bytes
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    if int(content_length) > max_bytes:
                        return JSONResponse(
                            status_code=413,
                            content=ErrorResponse(
                                error_code="PAYLOAD_TOO_LARGE",
                                message=f"Request exceeds maximum allowed size of {settings.max_request_body_mb} MB.",
                                request_id=req_id,
                            ).model_dump(),
                        )
                except ValueError:
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content=ErrorResponse(
                            error_code="INVALID_CONTENT_LENGTH",
                            message="Invalid Content-Length header.",
                            request_id=req_id,
                        ).model_dump(),
                    )

            if request.method in ("POST", "PUT", "PATCH") and not content_length:
                body = await request.body()
                if len(body) > max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content=ErrorResponse(
                            error_code="PAYLOAD_TOO_LARGE",
                            message=f"Request exceeds maximum allowed size of {settings.max_request_body_mb} MB.",
                            request_id=req_id,
                        ).model_dump(),
                    )

            # 2. Strict CORS check for public enquiry endpoints only
            path = request.url.path
            origin_header = request.headers.get("origin")
            if path.startswith("/api/public"):
                req_host = (request.headers.get("host") or "").lower()
                if origin_header:
                    clean_origin = origin_header.strip().rstrip("/")
                    parsed_origin = urlparse(clean_origin)
                    origin_netloc = parsed_origin.netloc.lower()
                    is_same_origin = bool(req_host and origin_netloc == req_host)
                    is_explicitly_allowed = clean_origin in settings.parsed_public_origins

                    if not is_same_origin and not is_explicitly_allowed:
                        return JSONResponse(
                            status_code=status.HTTP_403_FORBIDDEN,
                            content=ErrorResponse(
                                error_code="ORIGIN_NOT_ALLOWED",
                                message="Cross-origin requests from this origin are not permitted.",
                                request_id=req_id,
                            ).model_dump(),
                        )

                    if request.method == "OPTIONS":
                        preflight_resp = JSONResponse(status_code=204, content=None)
                        if is_explicitly_allowed:
                            preflight_resp.headers["Access-Control-Allow-Origin"] = clean_origin
                            preflight_resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
                            preflight_resp.headers["Access-Control-Allow-Headers"] = (
                                "Content-Type, X-Idempotency-Key"
                            )
                            preflight_resp.headers["Vary"] = "Origin"
                        return preflight_resp

            response = await call_next(request)

            if (
                path.startswith("/api/public")
                and origin_header
                and origin_header.strip().rstrip("/") in settings.parsed_public_origins
            ):
                response.headers["Access-Control-Allow-Origin"] = origin_header.strip().rstrip("/")
                response.headers["Vary"] = "Origin"

            # 3. Baseline security headers & CSP
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; "
                "font-src 'self' data:; "
                "connect-src 'self'; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self'"
            )
            if path.startswith("/api/") and not path.startswith("/api/public"):
                response.headers["Cache-Control"] = "no-store"

            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            if not path.startswith("/static/"):
                logger.info(
                    f"method={request.method} path={path} status={response.status_code} duration_ms={duration_ms}"
                )
            return response
        finally:
            request_id_ctx.reset(token)

    @app.exception_handler(CRMException)
    async def crm_exception_handler(request: Request, exc: CRMException):
        req_id = request_id_ctx.get("-")
        logger.warning(f"op_error code={exc.error_code} status={exc.status_code} path={request.url.path}")
        payload = ErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
            errors=exc.errors,
            request_id=req_id,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        req_id = request_id_ctx.get("-")
        field_errors = []
        for err in exc.errors():
            loc_parts = [str(x) for x in err.get("loc", []) if x != "body"]
            field = ".".join(loc_parts) if loc_parts else "request"
            msg = err.get("msg", "Invalid value")
            if msg.startswith("Value error, "):
                msg = msg[len("Value error, "):]
            field_errors.append(FieldError(field=field, message=msg))

        first_msg = field_errors[0].message if field_errors else "Please check the submitted fields."
        payload = ErrorResponse(
            error_code="VALIDATION_ERROR",
            message=first_msg,
            errors=field_errors,
            request_id=req_id,
        )
        return JSONResponse(status_code=422, content=payload.model_dump())

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
        req_id = request_id_ctx.get("-")
        logger.error(f"db_error path={request.url.path} type={type(exc).__name__}")
        payload = ErrorResponse(
            error_code="DATABASE_ERROR",
            message="A database error occurred while saving your request. Please try again.",
            request_id=req_id,
        )
        return JSONResponse(status_code=503, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        req_id = request_id_ctx.get("-")
        logger.error(f"unhandled_error path={request.url.path} type={type(exc).__name__}", exc_info=True)
        payload = ErrorResponse(
            error_code="INTERNAL_SERVER_ERROR",
            message="An unexpected server error occurred. Please try again.",
            request_id=req_id,
        )
        return JSONResponse(status_code=500, content=payload.model_dump())

    # Static assets (only app/static; private data directory is NEVER mounted)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # API & Page Routers
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(courses.router)
    app.include_router(leads.router)
    app.include_router(followups.router)
    app.include_router(admissions.router)
    app.include_router(reports.router)
    app.include_router(settings_api.router)
    app.include_router(public.router)
    app.include_router(pages.router)

    return app


app = create_app()
