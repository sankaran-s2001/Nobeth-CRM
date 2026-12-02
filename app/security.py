"""Application security primitives: Argon2id passwords, signed sessions, CSRF, and rate limiting."""

from collections import defaultdict, deque
import hashlib
import hmac
import secrets
from threading import Lock
import time
from typing import Deque, Dict, Optional, Tuple

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHash, VerificationError, VerifyMismatchError
from fastapi import Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import get_settings

SESSION_COOKIE_NAME = "nobeth_crm_session"
CSRF_COOKIE_NAME = "nobeth_crm_csrf"
CSRF_HEADER_NAME = "x-csrf-token"

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHash, VerificationError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if stored Argon2id hash parameters should be upgraded."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHash:
        return True


def validate_password_strength(password: str) -> None:
    """Enforce baseline staff password policy."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must be 128 characters or fewer.")
    has_letter = any(ch.isalpha() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    if not (has_letter and has_digit):
        raise ValueError("Password must include at least one letter and one number.")


def _get_serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.session_secret_key, salt="nobeth-crm-session-v1")


def generate_csrf_token() -> str:
    """Create a cryptographically random CSRF token."""
    return secrets.token_urlsafe(32)


def create_session_token(user_id: int, token_version: int, csrf_token: str) -> str:
    """Sign an authenticated session payload."""
    payload = {
        "uid": int(user_id),
        "tv": int(token_version),
        "csrf": csrf_token,
        "nonce": secrets.token_hex(8),
    }
    return _get_serializer().dumps(payload)


def decode_session_token(token: str, max_age: Optional[int] = None) -> Optional[dict]:
    """Verify and decode a signed session token; return None if invalid or expired."""
    if not token:
        return None
    settings = get_settings()
    ttl = max_age if max_age is not None else settings.session_max_age_seconds
    try:
        data = _get_serializer().loads(token, max_age=ttl)
        if not isinstance(data, dict) or "uid" not in data or "tv" not in data or "csrf" not in data:
            return None
        return data
    except (BadSignature, SignatureExpired, ValueError):
        return None


def set_session_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    """Attach HttpOnly session cookie and readable CSRF token cookie."""
    settings = get_settings()
    secure = settings.use_secure_cookies
    max_age = settings.session_max_age_seconds

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    """Clear authentication and CSRF cookies on logout or expiry."""
    settings = get_settings()
    secure = settings.use_secure_cookies
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax", secure=secure)
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/", samesite="lax", secure=secure)


def verify_csrf_tokens(session_csrf: str, header_csrf: Optional[str], cookie_csrf: Optional[str]) -> bool:
    """Constant-time validation comparing session-bound CSRF token with request header and cookie."""
    if not session_csrf or not header_csrf or not cookie_csrf:
        return False
    return hmac.compare_digest(session_csrf, header_csrf) and hmac.compare_digest(
        session_csrf, cookie_csrf
    )


def get_client_ip(request: Request) -> str:
    """Extract client IP safely without blindly trusting arbitrary forwarded headers."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def hash_ip(ip_address: str) -> str:
    """Return a non-reversible HMAC-SHA256 digest of an IP address for rate-limiting/audit logs."""
    settings = get_settings()
    digest = hmac.new(
        settings.session_secret_key.encode("utf-8"),
        (ip_address or "unknown").encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return digest[:32]


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for single-process FastAPI."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
        """
        Check whether `key` is within rate limit and record the request if allowed.
        Returns (allowed, retry_after_seconds).
        """
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, int(q[0] + window_seconds - now) + 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets (used by isolated tests)."""
        with self._lock:
            self._buckets.clear()


public_rate_limiter = SlidingWindowRateLimiter()

