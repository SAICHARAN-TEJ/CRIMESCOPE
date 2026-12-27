"""CrimeScope — API entry point. Start: uvicorn app.main:app"""

from __future__ import annotations

import asyncio
import contextlib
import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.datastructures import MutableHeaders

from app.api.account import router as account_router
from app.api.auth import router as auth_router
from app.api.router import router as api_router
from app.api.team import router as team_router
from app.api.websocket import router as ws_router
from app.core.config import get_settings, validate_startup_security
from app.core.logger import get_logger, setup_logging
from app.core.redis_client import get_redis
from app.core.security import get_admin_user
from app.db import dlq as db_dlq
from app.db.dlq import WriteFailed
from app.db.session import engine as db_engine
from app.engine.runner import requeue_stalled
from app.graph.driver import get_neo4j
from app.storage.minio_client import get_minio

VERSION = "5.0.0"
MAINTENANCE_INTERVAL_S = 30

logger = get_logger("crimescope.main")
settings = get_settings()


async def _maintenance() -> None:
    """Reconnect the graph if it was down at start, and pick up abandoned cases."""
    while True:
        await asyncio.sleep(MAINTENANCE_INTERVAL_S)
        try:
            await get_neo4j().connect()
            await requeue_stalled()
        except Exception as e:
            logger.warning("Maintenance skipped: %s", type(e).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging("INFO")
    for problem in validate_startup_security(get_settings()):
        logger.warning("Not safe for production: %s", problem)

    await get_redis().connect()
    await get_neo4j().connect()
    await asyncio.to_thread(get_minio().connect)
    db_dlq.start_dlq_worker()
    maintenance = asyncio.create_task(_maintenance())
    logger.info("CrimeScope API %s ready", VERSION)
    yield
    maintenance.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await maintenance
    await db_dlq.stop_dlq_worker()
    await get_redis().disconnect()
    await get_neo4j().disconnect()
    await db_engine.dispose()


app = FastAPI(
    title="CrimeScope API",
    version=VERSION,
    lifespan=lifespan,
    # The interactive docs are a development tool.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)


class SecurityHeaders:
    """Plain ASGI, so it adds nothing to WebSockets or streaming."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if "\x00" in scope["path"] or b"%00" in scope["query_string"]:
            refuse = JSONResponse({"detail": "Not found"}, status_code=404)
            return await refuse(scope, receive, send)

        async def send_with_headers(message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if scope["path"].startswith("/api/"):
                    # Case data must not stay in browser or proxy caches.
                    headers["Cache-Control"] = "no-store"
                    headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                if scope["scheme"] == "https":
                    headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
            await send(message)

        return await self.app(scope, receive, send_with_headers)


app.add_middleware(SecurityHeaders)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"],
)


@app.exception_handler(WriteFailed)
async def database_unavailable(_: Request, exc: WriteFailed) -> JSONResponse:
    logger.warning("Database request failed: %s", exc)
    return JSONResponse({"detail": "The database is unavailable for a moment"}, status_code=503)


@app.exception_handler(RedisError)
async def store_unavailable(_: Request, exc: RedisError) -> JSONResponse:
    logger.warning("Redis request failed: %s", type(exc).__name__)
    return JSONResponse({"detail": "Sign-in is unavailable for a moment. Try again shortly"}, status_code=503)


app.include_router(auth_router, prefix="/api/v1")
app.include_router(account_router, prefix="/api/v1")
app.include_router(team_router, prefix="/api/v1")
app.include_router(api_router, prefix="/api/v1")
app.include_router(ws_router)


@app.get("/api/v1/admin/failures", include_in_schema=False)
async def recent_failures(
    limit: int = Query(default=50, ge=1, le=200), _: dict[str, Any] = Depends(get_admin_user)
):
    """Agents that failed for good, newest first. Administrators only."""
    try:
        raw = await get_redis().client.lrange("crimescope:failed_jobs", 0, limit - 1)
    except (RedisError, OSError, AttributeError) as e:
        raise HTTPException(503, "Redis is unavailable for a moment") from e
    return {"items": [json.loads(item) for item in raw]}
