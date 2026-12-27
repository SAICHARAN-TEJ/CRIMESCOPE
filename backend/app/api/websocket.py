"""
CrimeScope — live progress.

  1. The browser connects and sends {"type": "auth", "token": ..., "after": id}.
     The token is never part of the address, so it cannot end up in access logs.
  2. The server sends every event after that id, then new ones as they happen.
  3. When the case ends the server closes with code 1000.

The socket is accepted before it is checked, because a browser only sees the reason
for a refusal on an accepted socket. Nothing is sent until the checks pass.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
from collections import Counter

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

from app.api.access import can_open
from app.core.config import get_settings
from app.core.logger import get_logger
from app.core.redis_client import get_redis
from app.core.security import check_not_revoked, origin_allowed, validate_ws_token
from app.db import repositories
from app.db.dlq import WriteFailed

router = APIRouter()
logger = get_logger("crimescope.websocket")

AUTH_TIMEOUT_S = 10
BLOCK_MS = 4000  # shorter than the Redis socket timeout
STATUS_CHECK_S = 20
MAX_FRAME = 4096
MAX_PENDING_PER_IP = 30
_JOB_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,128}$")
_EVENT_ID_RE = re.compile(r"^\d{1,20}-\d{1,20}$")

# One event loop per process, so plain counters are safe.
_open: Counter[str] = Counter()


async def _authenticate(ws: WebSocket) -> tuple[str, str]:
    """Returns (username, last event id). Raises ValueError when refused."""
    try:
        first = await asyncio.wait_for(ws.receive_json(), AUTH_TIMEOUT_S)
        user = await check_not_revoked(validate_ws_token(str(first["token"])))
    except (TimeoutError, KeyError, TypeError, ValueError, HTTPException) as e:
        raise ValueError("not authenticated") from e
    after = str(first.get("after") or "0")
    return user["sub"], after if _EVENT_ID_RE.match(after) else "0"


async def _finished_status(job_id: str) -> str | None:
    """The final status, "gone" when deleted, or None while running or unknown."""
    try:
        job = await repositories.jobs.load(job_id)
    except WriteFailed:
        return None
    if job is None:
        return "gone"
    return None if job.status in repositories.jobs.ACTIVE else job.status


async def _stream(ws: WebSocket, job_id: str, after: str) -> None:
    redis = get_redis()
    checked = 0.0
    while True:
        try:
            events = await redis.read_events(job_id, after, BLOCK_MS if checked else 50)
        except (RedisError, OSError) as e:
            logger.warning("Progress not readable: %s", type(e).__name__)
            await asyncio.sleep(2)
            events = []
        if events:
            after = events[-1][0]
            await ws.send_json({
                "event": "BATCH_UPDATE",
                "job_id": job_id,
                "id": after,
                "data": {"events": [e for _, e in events]},
            })
            if any(e.get("event") == "PIPELINE_COMPLETE" for _, e in events):
                return
            checked = checked or time.monotonic()
        elif not checked or time.monotonic() - checked > STATUS_CHECK_S:
            # Covers old cases and a lost final event.
            checked = time.monotonic()
            final = await _finished_status(job_id)
            if final:
                await ws.send_json({
                    "event": "PIPELINE_COMPLETE", "job_id": job_id, "data": {"status": final},
                })
                return
            await ws.send_json({"event": "HEARTBEAT", "job_id": job_id, "data": {}})


async def _wait_for_close(ws: WebSocket) -> None:
    while True:
        if len(await ws.receive_text()) > MAX_FRAME:
            return


@router.websocket("/ws/analysis/{job_id}")
async def analysis_websocket(ws: WebSocket, job_id: str):
    if not origin_allowed(ws.headers.get("origin"), ws.headers.get("host")):
        await ws.close(code=1008)
        return
    s = get_settings()
    if _open.total() >= s.max_ws_connections:
        await ws.close(code=1013)
        return
    # Until sign-in a socket counts against its address, so nobody can hold them all.
    owner = f"ip:{ws.client.host if ws.client else 'unknown'}"
    if _open[owner] >= MAX_PENDING_PER_IP:
        await ws.close(code=1013)
        return
    _open[owner] += 1
    try:
        await ws.accept()
        try:
            user, after = await _authenticate(ws)
        except ValueError:
            await ws.close(code=4401, reason="Sign in again")
            return
        if _open[user] >= s.max_ws_per_user:
            await ws.close(code=4029, reason="Too many open windows")
            return
        _open[owner] -= 1
        owner = user
        _open[owner] += 1

        job = await repositories.jobs.load(job_id) if _JOB_ID_RE.match(job_id) else None
        if job is None or not await can_open(job, user):
            await ws.close(code=4404, reason="Case not found")
            return
        await ws.send_json({"event": "CONNECTED", "job_id": job_id, "data": {}})

        tasks = [
            asyncio.create_task(_stream(ws, job_id, after)),
            asyncio.create_task(_wait_for_close(ws)),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in tasks:
                t.cancel()
            results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, Exception) and not isinstance(r, (WebSocketDisconnect, RuntimeError)):
                logger.warning("Live progress ended: %s", type(r).__name__)
        if tasks[0] in done:
            with contextlib.suppress(RuntimeError, WebSocketDisconnect):
                await ws.close(code=1000)
    except (WebSocketDisconnect, RuntimeError):
        pass
    except WriteFailed:
        with contextlib.suppress(RuntimeError):
            await ws.close(code=1011)
    finally:
        _open[owner] -= 1
        if _open[owner] <= 0:
            del _open[owner]
