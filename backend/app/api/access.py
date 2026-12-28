"""Markedline — who may open a case, and what is written to the activity log."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from redis.exceptions import RedisError

from app.core.licence import SHARING, get_licence
from app.core.redis_client import get_redis
from app.core.security import client_ip
from app.db import repositories
from app.db.models import Job

_SAME_VISIT_S = 600


async def can_open(job: Job, username: str) -> bool:
    if job.user_id == username:
        return True
    return SHARING in get_licence().features and username in await repositories.shares.people(job.id)


async def log(
    request: Request, user: dict[str, Any], action: str, target: str = "", detail: str = ""
) -> None:
    await repositories.activity.record(user["sub"], action, target, detail, client_ip(request))


async def log_visit(request: Request, user: dict[str, Any], action: str, target: str) -> None:
    """Pages load the same case several times. One line per person every ten minutes is enough."""
    key = f"crimescope:visit:{action}:{user['sub']}:{target}"
    try:
        if not await get_redis().client.set(key, 1, nx=True, ex=_SAME_VISIT_S):
            return
    except (RedisError, OSError, AttributeError):
        pass  # better one line too many than one missing
    await log(request, user, action, target)
