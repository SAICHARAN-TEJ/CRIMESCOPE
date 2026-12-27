"""CrimeScope — shared request dependencies."""

from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import Depends, Request

from app.core.config import get_settings
from app.core.logger import reset_correlation_id, set_correlation_id
from app.core.security import get_current_user, rate_limiter

_CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


async def rate_limit(user: dict[str, Any] = Depends(get_current_user)) -> None:
    await rate_limiter.hit(f"user:{user['sub']}", get_settings().rate_limit_per_minute, 60)


async def ai_rate_limit(user: dict[str, Any] = Depends(get_current_user)) -> None:
    """For requests that cost AI credits."""
    await rate_limiter.hit(f"ai:{user['sub']}", get_settings().ai_rate_limit_per_minute, 60)


async def inject_correlation_id(request: Request) -> AsyncIterator[str]:
    """Put a request id on every log line written while the request is handled."""
    raw = request.headers.get("X-Correlation-ID", "")
    cid = raw if _CORRELATION_ID_RE.fullmatch(raw) else uuid.uuid4().hex
    token = set_correlation_id(cid)
    try:
        yield cid
    finally:
        reset_correlation_id(token)
