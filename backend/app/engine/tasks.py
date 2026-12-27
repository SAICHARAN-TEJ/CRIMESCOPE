"""
CrimeScope — background tasks.

  run_analysis / run_scenario  "pipeline" queue: waiting on the AI and databases
  process_evidence             "media" queue: heavy work on untrusted files
"""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import redis

from app.core.config import get_settings
from app.core.logger import get_logger
from app.core.redis_client import EVENT_STREAM_MAXLEN, EVENT_STREAM_TTL_S, event_stream_key
from app.engine.extract import UnsupportedEvidence, extract
from celery_config import app

logger = get_logger("crimescope.tasks")

_redis: redis.Redis | None = None


def _get_sync_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.Redis.from_url(
            get_settings().redis_url, decode_responses=True, socket_timeout=5
        )
    return _redis


def _publish_event(job_id: str, event: dict[str, Any]) -> None:
    """Append one progress event. Progress must never fail the work itself."""
    key = event_stream_key(job_id)
    try:
        r = _get_sync_redis()
        r.xadd(key, {"e": json.dumps(event)}, maxlen=EVENT_STREAM_MAXLEN, approximate=True)
        r.expire(key, EVENT_STREAM_TTL_S)
    except redis.RedisError as e:
        logger.warning("Progress event not stored: %s", type(e).__name__)


def _with_job_attempt(data: dict[str, Any], attempt: int | None) -> dict[str, Any]:
    return data if attempt is None else {**data, "job_attempt": attempt}


def _publish_activity(
    job_id: str, stage: str, text: str, actor: str = "pipeline", level: str = "info"
) -> None:
    from app.schemas.events import ActivityData

    data = ActivityData(actor=actor, stage=stage, text=text[:120], level=level)
    _publish_event(job_id, {"event": "ACTIVITY", "job_id": job_id, "data": data.model_dump()})


def _publish_decomp(
    job_id: str,
    evidence_id: str,
    filename: str,
    step: str,
    state: str,
    detail: str = "",
    progress: dict[str, Any] | None = None,
) -> None:
    from app.schemas.events import DecompUpdateData

    data = DecompUpdateData(
        evidence_id=evidence_id, filename=filename, step=step, state=state,
        detail=detail[:255], progress=progress,
    )
    _publish_event(job_id, {"event": "DECOMP_UPDATE", "job_id": job_id, "data": data.model_dump()})


# ── Names ─────────────────────────────────────────────────────────────────

_DISPLAY_SAFE_RE = re.compile(r"[^\w. ()-]")


def _display_name(filename: str | None) -> str:
    """Bounded file name without path separators, for display only."""
    name = Path((filename or "unknown").replace("\x00", "").replace("\\", "/")).name
    return (_DISPLAY_SAFE_RE.sub("_", name).strip() or "unknown")[:120]


def _evidence_id(filename: str | None) -> str:
    return f"ev-{_display_name(filename).replace(' ', '_').lower()}"


# ── Evidence ──────────────────────────────────────────────────────────────


@app.task(
    bind=True,
    name="app.engine.tasks.process_evidence",
    max_retries=2,
    default_retry_delay=5,
    time_limit=1500,
    soft_time_limit=1440,
)
def process_evidence(
    self, job_id: str, file_meta: dict[str, Any], attempt: int | None = None
) -> dict[str, Any]:
    """Download one file, read it and return its text. A file that cannot be read
    is an answer ("error"), not a crash."""
    from app.storage.minio_client import MinIOClient, StorageError

    name = _display_name(file_meta.get("filename"))
    evidence_id = _evidence_id(file_meta.get("filename"))
    actor = "video" if str(file_meta.get("content_type", "")).startswith("video/") else "document"

    def step(step_id: str, state: str, detail: str = "", progress: dict | None = None) -> None:
        _publish_decomp(job_id, evidence_id, name, step_id, state, detail, progress)

    def agent(event: str, data: dict[str, Any]) -> None:
        _publish_event(job_id, {
            "event": event, "job_id": job_id, "agent": actor,
            "data": _with_job_attempt(data, attempt),
        })

    agent("AGENT_START", {"filename": name})
    try:
        with tempfile.TemporaryDirectory() as folder:
            # A fixed name: nothing from the uploaded file name reaches the disk.
            path = Path(folder) / "evidence"
            storage = MinIOClient()
            storage.connect(ensure_bucket=False)
            storage.download(file_meta["object_key"], path)
            result = extract(path, name, step)
    except UnsupportedEvidence as e:
        step("verify", "failed", str(e))
        _publish_activity(job_id, "extract", f"{name}: {e}", actor=actor, level="error")
        agent("AGENT_ERROR", {"error": str(e), "recoverable": False})
        return {"filename": name, "error": str(e)}
    except StorageError as e:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e) from e
        step("verify", "failed", "The file could not be downloaded")
        agent("AGENT_ERROR", {"error": "The file could not be downloaded", "recoverable": True})
        return {"filename": name, "error": "The file could not be downloaded"}
    except Exception as e:
        # Includes the time limit. Details go to the log, not to the user.
        logger.exception("Reading evidence failed: %s", type(e).__name__)
        step("verify", "failed", "The file could not be processed")
        agent("AGENT_ERROR", {"error": "The file could not be processed", "recoverable": True})
        return {"filename": name, "error": "The file could not be processed"}

    _publish_activity(job_id, "extract", f"{name} read", actor=actor, level="success")
    agent("AGENT_COMPLETE", {"chunks": len(result.chunks)})
    return {
        "filename": name,
        "kind": result.kind,
        "sha256": result.sha256,
        "chunks": result.chunks,
        "notes": result.notes,
        "incomplete": result.incomplete,
    }


# ── Cases ─────────────────────────────────────────────────────────────────


async def _with_services(work: Callable[[], Awaitable[None]]) -> None:
    """Connections belong to one event loop, so each task opens and closes its own."""
    from app.core.redis_client import get_redis
    from app.db.session import engine
    from app.graph.driver import get_neo4j

    await get_redis().connect()
    await get_neo4j().connect(apply_schema=False)
    try:
        await work()
    finally:
        await get_redis().disconnect()
        await get_neo4j().disconnect()
        await engine.dispose()


@app.task(bind=True, name="app.engine.tasks.run_analysis", max_retries=5, time_limit=3600)
def run_analysis(self, job_id: str, attempt: int) -> None:
    from app.db.dlq import WriteFailed
    from app.engine.runner import run_case

    try:
        asyncio.run(_with_services(lambda: run_case(job_id, attempt)))
    except WriteFailed as e:
        raise self.retry(exc=e, countdown=10 * (self.request.retries + 1)) from e


@app.task(name="app.engine.tasks.run_scenario", time_limit=600)
def run_scenario(scenario_id: str) -> None:
    from app.engine.runner import run_what_if

    asyncio.run(_with_services(lambda: run_what_if(scenario_id)))
