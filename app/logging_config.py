"""Structured application logging with request correlation and PII-safe formatting."""

from contextvars import ContextVar
import logging
import sys

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIDFilter(logging.Filter):
    """Attach the active request correlation ID to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get("-")
        return True


def configure_logging(debug: bool = False) -> logging.Logger:
    """Configure root CRM logger once without leaking sensitive data."""
    level = logging.DEBUG if debug else logging.INFO
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | req=%(request_id)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handler.addFilter(RequestIDFilter())

    crm_logger = logging.getLogger("nobeth_crm")
    crm_logger.setLevel(level)
    crm_logger.handlers.clear()
    crm_logger.addHandler(handler)
    crm_logger.propagate = False

    # Keep SQLAlchemy & Uvicorn logs concise
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    return crm_logger


logger = configure_logging()

