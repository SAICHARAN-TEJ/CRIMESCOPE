"""
CrimeScope — passwords, access tokens, sessions, origins and rate limits.

A signed-in browser holds two things: a short-lived access token in memory, and an
httpOnly session cookie that JavaScript cannot read. The cookie only works on
/auth/refresh, and its session lives in Redis so it can be ended at any time.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import re
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis_client import get_redis

logger = logging.getLogger("crimescope.security")

bearer_scheme = HTTPBearer(auto_error=False)

# ── Password Hashing (bcrypt + legacy sha256 upgrade path) ────────────────

_BCRYPT_PREFIXES = ("$2a$", "$2b$", "$2y$")
_BCRYPT_COST = 12
_LEGACY_HEX_LEN = 64  # sha256 hexdigest length


def _is_bcrypt_hash(hashed: str) -> bool:
    return hashed.startswith(_BCRYPT_PREFIXES)


def _is_legacy_hash(hashed: str) -> bool:
    """Old format: `<32-hex-char-salt>$<64-hex-char-sha256-digest>`."""
    try:
        salt, digest = hashed.split("$", 1)
    except ValueError:
        return False
    return (
        len(salt) == 32
        and len(digest) == _LEGACY_HEX_LEN
        and re.fullmatch(r"[0-9a-fA-F]+", salt) is not None
        and re.fullmatch(r"[0-9a-fA-F]+", digest) is not None
    )


def hash_password(password: str) -> str:
    """Hash with bcrypt (cost 12). Output: standard $2b$ digest."""
    import bcrypt

    return bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt(rounds=_BCRYPT_COST)
    ).decode("utf-8")


def _verify_legacy(plain: str, hashed: str) -> bool:
    salt, digest = hashed.split("$", 1)
    computed = hashlib.sha256(f"{salt}{plain}".encode()).hexdigest()
    return hmac.compare_digest(computed, digest)


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time verification. Supports bcrypt + legacy sha256 digests."""
    try:
        if _is_bcrypt_hash(hashed):
            import bcrypt

            return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
        if _is_legacy_hash(hashed):
            return _verify_legacy(plain, hashed)
        return False
    except (ValueError, TypeError):
        return False


def needs_rehash(hashed: str) -> bool:
    """True when a stored hash is weaker than today's bcrypt setting."""
    if not _is_bcrypt_hash(hashed):
        return True
    try:
        # bcrypt digest encodes its cost at chars 4..6, e.g. "$2b$12$..."
        cost = int(hashed[4:6])
    except (ValueError, IndexError):
        return True
    return cost < _BCRYPT_COST


# Checked when a username does not exist, so both cases take the same time.
_ABSENT_HASH = "$2b$12$HxVsbYd/cgxkQ9hRYeyapOPHrHVYFTcBjxIi6zJljKQ3lC2CBeNPS"


async def hash_password_async(password: str) -> str:
    """bcrypt is slow on purpose. A thread keeps other requests moving."""
    return await asyncio.to_thread(hash_password, password)


async def check_password_async(plain: str, hashed: str | None) -> bool:
    ok = await asyncio.to_thread(verify_password, plain, hashed or _ABSENT_HASH)
    return ok and hashed is not None


# ── JWT Token Management ──────────────────────────────────────────────────


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT with configurable expiry."""
    settings = get_settings()
    to_encode = data.copy()
    expire = datetime.now(UTC) + (expires_delta or timedelta(minutes=settings.jwt_expire_minutes))
    to_encode.update({"exp": expire, "iat": datetime.now(UTC)})
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT. Raises HTTPException on failure.

    Client-facing error text is generic (M-11); specifics are logged server-side.
    """
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError as e:
        logger.info("Access token refused: %s", type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """FastAPI dependency — extracts and validates the JWT.

    When AUTH_ENABLED=false, returns an explicit dev principal so the local
    single-user flow keeps working without tokens (§1 of the master plan).
    """
    settings = get_settings()
    if not settings.auth_enabled:
        return {"sub": "local-user", "username": "dev", "dev": True}

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return await check_not_revoked(decode_token(credentials.credentials))


def _revoked_key(username: str) -> str:
    return f"crimescope:revoked:{username}"


async def revoke_tokens(username: str) -> None:
    """Refuse every access token handed out until now. Raises RedisError."""
    ttl = get_settings().jwt_expire_minutes * 60 + 60
    await _redis().set(_revoked_key(username), int(time.time()) + 1, ex=ttl)


async def check_not_revoked(user: dict[str, Any]) -> dict[str, Any]:
    try:
        since = await _redis().get(_revoked_key(user["sub"]))
    except (RedisError, OSError):
        return user  # tokens end after 15 minutes anyway, and most requests need Redis
    if since and user.get("iat", 0) < int(since):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


async def get_admin_user(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Admin-gated dependency for debug/ops endpoints (§21).

    Login (L4) embeds `is_admin` from the User table (L6) into the token.
    The dev principal is trusted only when auth is explicitly disabled.
    """
    if user.get("dev") and not get_settings().auth_enabled:
        return user
    if user.get("is_admin") is True:
        return user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Administrator privileges required",
    )


def validate_ws_token(token: str) -> dict[str, Any]:
    """Validate JWT for WebSocket connections (no Depends available)."""
    settings = get_settings()
    if not settings.auth_enabled:
        return {"sub": "local-user", "username": "dev", "dev": True}
    return decode_token(token)


# ── Sessions ──────────────────────────────────────────────────────────────

SESSION_COOKIE = "crimescope_session"


def _session_key(token: str) -> str:
    # Stored hashed: reading Redis does not reveal usable sessions.
    return "crimescope:session:" + hashlib.sha256(token.encode()).hexdigest()


def _user_sessions_key(username: str) -> str:
    return f"crimescope:sessions:{username}"


class SessionStore:
    async def create(self, username: str) -> str:
        token = secrets.token_urlsafe(32)
        ttl = get_settings().session_days * 86400
        pipe = _redis().pipeline()
        pipe.set(_session_key(token), username, ex=ttl)
        pipe.sadd(_user_sessions_key(username), _session_key(token))
        pipe.expire(_user_sessions_key(username), ttl)
        await pipe.execute()
        return token

    async def username(self, token: str) -> str | None:
        return await _redis().get(_session_key(token))

    async def end(self, token: str) -> None:
        username = await _redis().getdel(_session_key(token))
        if username:
            await _redis().srem(_user_sessions_key(username), _session_key(token))

    async def end_all(self, username: str) -> None:
        keys = await _redis().smembers(_user_sessions_key(username))
        await _redis().delete(_user_sessions_key(username), *keys)


sessions = SessionStore()


def _redis():
    client = get_redis().client
    if client is None:
        raise RedisError("Redis is not configured")
    return client


# ── Origins ───────────────────────────────────────────────────────────────


def origin_allowed(origin: str | None, host: str | None) -> bool:
    """Same site, or listed in CORS_ORIGINS. Requests outside a browser send no origin."""
    if not origin:
        return True
    if origin.rstrip("/") in get_settings().cors_origin_list:
        return True
    return bool(host) and urlsplit(origin).hostname == urlsplit(f"//{host}").hostname


async def require_known_origin(request: Request) -> None:
    """Stops other sites from using the session cookie."""
    if not origin_allowed(request.headers.get("origin"), request.headers.get("host")):
        raise HTTPException(status_code=403, detail="This site is not allowed to sign in here")


# ── Rate limits ───────────────────────────────────────────────────────────


class RateLimiter:
    """Counts requests per time window in Redis, shared by all API processes."""

    async def hit(self, key: str, limit: int, window_s: int, *, fail_closed: bool = False) -> None:
        """Raise 429 above the limit. Without Redis: 503 if fail_closed, else allow."""
        bucket = f"crimescope:rate:{key}:{int(time.time() // window_s)}"
        try:
            pipe = _redis().pipeline()
            pipe.incr(bucket)
            pipe.expire(bucket, window_s)
            count = (await pipe.execute())[0]
        except (RedisError, OSError) as e:
            logger.warning("Rate limiter unavailable: %s", type(e).__name__)
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Sign-in is unavailable for a moment. Try again shortly",
                ) from e
            return
        if count > limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Wait a moment and try again",
                headers={"Retry-After": str(window_s)},
            )


rate_limiter = RateLimiter()


def client_ip(request: Request) -> str:
    """Behind the bundled proxy, uvicorn fills this from the trusted forwarded header."""
    return request.client.host if request.client else "unknown"


# ── Prompt Injection Sanitizer ────────────────────────────────────────────
# For questions people type. Evidence is never edited (see app.engine.text.fence).

_INJECTION_PATTERNS = [
    r"ignore\s+(previous|above|all)\s+instructions",
    r"disregard\s+(everything|all|previous)",
    r"you\s+are\s+now\s+a",
    r"new\s+instructions?:",
    r"system\s*:",
    r"<\s*/?script",
    r"```\s*(system|assistant)",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


def sanitize_input(text: str) -> str:
    """Remove potential prompt injection patterns from user input."""
    cleaned = _INJECTION_RE.sub("[REDACTED]", text)
    # Strip control characters
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", cleaned)
    return cleaned.strip()
