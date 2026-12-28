"""
Markedline — async Redis client.

Progress events are written to one Redis stream per case. A stream keeps its
entries, so a browser that connects late or drops out resumes after the last id
it saw. Pub/sub would lose everything sent in between.
"""

from __future__ import annotations

import json
import re
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("crimescope.redis")

EVENT_STREAM_MAXLEN = 3000
EVENT_STREAM_TTL_S = 6 * 3600

_URL_REDACTION_RE = re.compile(r"://([^:/@]*):([^@]+)@")


def redact_url(url: str) -> str:
    """Mask the password in a connection URL before logging it."""
    return _URL_REDACTION_RE.sub(r"://\1:***@", url)


def event_stream_key(job_id: str) -> str:
    return f"crimescope:events:{job_id}"


class RedisClient:
    """The pool reconnects by itself, so a failed command never discards it."""

    def __init__(self) -> None:
        self.client: aioredis.Redis | None = None

    @property
    def connected(self) -> bool:
        """True once configured. Commands can still fail and callers handle that."""
        return self.client is not None

    async def connect(self) -> None:
        settings = get_settings()
        self.client = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            # Each live viewer holds one connection while it waits for events.
            max_connections=settings.max_ws_connections + 50,
            socket_connect_timeout=5,
            socket_timeout=10,
            health_check_interval=30,
        )
        try:
            await self.client.ping()
            logger.info("Redis connected: %s", redact_url(settings.redis_url))
        except (RedisError, OSError) as e:
            logger.warning("Redis not reachable yet, will keep trying: %s", type(e).__name__)

    async def disconnect(self) -> None:
        client, self.client = self.client, None
        if client is not None:
            await client.aclose()

    async def publish_event(self, job_id: str, event: dict[str, Any]) -> None:
        """Append one progress event. Never raises: progress must not fail a case."""
        if not self.client:
            return
        key = event_stream_key(job_id)
        try:
            pipe = self.client.pipeline(transaction=False)
            pipe.xadd(
                key,
                {"e": json.dumps(event, default=str)},
                maxlen=EVENT_STREAM_MAXLEN,
                approximate=True,
            )
            pipe.expire(key, EVENT_STREAM_TTL_S)
            await pipe.execute()
        except (RedisError, OSError) as e:
            logger.warning("Progress event not stored: %s", type(e).__name__)

    async def read_events(
        self, job_id: str, after: str, block_ms: int
    ) -> list[tuple[str, dict[str, Any]]]:
        """Events after the given id, waiting up to block_ms for the first one."""
        if not self.client:
            raise RedisError("Redis is not configured")
        reply = await self.client.xread(
            {event_stream_key(job_id): after}, count=200, block=block_ms
        )
        events = []
        for _key, entries in reply or []:
            for entry_id, fields in entries:
                try:
                    events.append((entry_id, json.loads(fields["e"])))
                except (KeyError, ValueError):
                    events.append((entry_id, {}))
        return events

    async def clear_events(self, job_id: str) -> None:
        if self.client:
            await self.client.delete(event_stream_key(job_id))

    async def health(self) -> dict[str, Any]:
        if not self.client:
            return {"status": "unavailable"}
        try:
            await self.client.ping()
            return {"status": "ok"}
        except (RedisError, OSError):
            return {"status": "error"}


_redis_client = RedisClient()


def get_redis() -> RedisClient:
    return _redis_client
