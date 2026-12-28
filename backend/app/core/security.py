"""
Markedline — access tokens, origins and rate limits. See docs/SECURITY.md.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError

from app.core import sessions
from app.core.config import get_settings

logger = logging.getLogger("crimescope.security")

bearer_scheme = HTTPBearer(auto_error=False)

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
    return await _live(decode_token(credentials.credentials))


async def _live(claims: dict[str, Any]) -> dict[str, Any]:
    """An access token counts only while its session exists: signing out, a new password or
    a removed account end it at once."""
    try:
        if await sessions.alive(str(claims.get("sid", ""))):
            return claims
    except (RedisError, OSError) as e:
        raise HTTPException(503, "Sign-in cannot be checked for a moment. Try again shortly") from e
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")


RECENT_S = 600


async def get_recent_user(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """For changes that could take over an account: signed in within the last ten minutes."""
    if user.get("dev") or time.time() - user.get("at", 0) <= RECENT_S:
        return user
    raise HTTPException(403, {"code": "sign_in_again", "message": "Sign in again to confirm this is you"})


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


async def get_recent_admin(
    user: dict[str, Any] = Depends(get_admin_user), _: dict[str, Any] = Depends(get_recent_user)
) -> dict[str, Any]:
    return user


async def validate_ws_token(token: str) -> dict[str, Any]:
    """Validate JWT for WebSocket connections (no Depends available)."""
    settings = get_settings()
    if not settings.auth_enabled:
        return {"sub": "local-user", "username": "dev", "dev": True}
    return await _live(decode_token(token))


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
            pipe = sessions.client().pipeline()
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
