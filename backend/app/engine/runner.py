"""
CrimeScope — runs a queued case or what-if question and saves the outcome.

A case can be delivered twice (worker lost, broker timeout). A lock that expires
when its worker dies lets exactly one run at a time, and shows which cases are alive.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid

from app.core.logger import get_logger
from app.core.redis_client import get_redis
from app.db import repositories
from app.db.dlq import WriteFailed
from app.engine.supervisor import Supervisor
from app.graph.driver import GraphUnavailable, get_neo4j
from app.schemas.events import EventType, JobStatus, WSEvent

logger = get_logger("crimescope.runner")

LOCK_TTL_S = 60
CASE_TIMEOUT_S = 3300
MAX_STARTS = 3
STALLED_AFTER_S = 120

_RELEASE = """if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) end"""


def _lock_key(job_id: str) -> str:
    return f"crimescope:running:{job_id}"


async def _save(job_id: str, status: JobStatus, attempt: int, **fields) -> None:
    """Save first, announce second, so a viewer who reacts finds the result."""
    try:
        saved = await repositories.jobs.update_status(
            job_id, status.value, attempt=attempt, **fields
        )
    except WriteFailed:
        # Queued to be written again. Running the case a second time would cost more.
        logger.warning("Result not saved yet, the write will be repeated")
        return
    if saved is None:
        return  # deleted, or a newer attempt owns the case
    await get_redis().publish_event(job_id, WSEvent(
        event=EventType.PIPELINE_COMPLETE, job_id=job_id,
        data={"status": status.value, "job_attempt": attempt},
    ).model_dump())


async def run_case(job_id: str, attempt: int) -> None:
    redis = get_redis().client
    token = uuid.uuid4().hex
    if not await redis.set(_lock_key(job_id), token, nx=True, ex=LOCK_TTL_S):
        return  # another worker is on it

    async def keep_alive() -> None:
        while True:
            await asyncio.sleep(LOCK_TTL_S / 3)
            with contextlib.suppress(Exception):
                await redis.expire(_lock_key(job_id), LOCK_TTL_S)

    beat = asyncio.create_task(keep_alive())
    try:
        job = await repositories.jobs.load(job_id)
        if (
            job is None
            or job.attempt != attempt
            or job.status not in repositories.jobs.ACTIVE
        ):
            return
        starts_key = f"crimescope:starts:{job_id}:{attempt}"
        starts = await redis.incr(starts_key)
        await redis.expire(starts_key, 86400)
        if starts > MAX_STARTS:
            # Something in this case keeps killing its worker.
            await _save(
                job_id, JobStatus.FAILED, attempt,
                error_message="The case stopped unexpectedly several times",
            )
            return

        await repositories.jobs.update_status(job_id, JobStatus.PROCESSING.value, attempt=attempt)
        with contextlib.suppress(GraphUnavailable):
            await get_neo4j().delete_case(job_id)  # leftovers of an earlier attempt
        try:
            result = await asyncio.wait_for(
                Supervisor().run(job_id, job.source_files, job.question or "", attempt),
                timeout=CASE_TIMEOUT_S,
            )
        except Exception as e:
            logger.exception("Case failed: %s", type(e).__name__)
            message = (
                "The case took too long" if isinstance(e, TimeoutError)
                else "The analysis stopped because of an internal error"
            )
            await _save(job_id, JobStatus.FAILED, attempt, error_message=message)
            return
        await _save(
            job_id, result.status, attempt,
            result_summary=result.model_dump(mode="json"),
            error_message=(
                "; ".join(result.warnings) if result.status is JobStatus.FAILED else None
            ),
        )
    finally:
        beat.cancel()
        with contextlib.suppress(Exception):
            await redis.eval(_RELEASE, 1, _lock_key(job_id), token)


async def requeue_stalled() -> int:
    """Put cases back in the queue whose worker disappeared."""
    from app.engine.tasks import run_analysis

    redis = get_redis().client
    count = 0
    for job_id, attempt in await repositories.jobs.stalled(STALLED_AFTER_S):
        if await redis.exists(_lock_key(job_id)):
            continue
        # Several API processes look at the same time. One of them acts.
        if await redis.set(f"crimescope:requeue:{job_id}", "1", nx=True, ex=STALLED_AFTER_S):
            await asyncio.to_thread(run_analysis.delay, job_id, attempt)
            count += 1
    if count:
        logger.warning("Requeued %s stalled cases", count)
    return count


async def run_what_if(scenario_id: str) -> None:
    from app.engine.agents.scenario import ScenarioAgent

    scenario = await repositories.scenarios.get(scenario_id)
    if scenario is None:
        return
    status, outcome = "failed", {"error": "The question could not be answered"}
    try:
        job = await repositories.jobs.load(scenario.job_id)
        result = await ScenarioAgent().run(scenario.job_id, {
            "scenario_id": scenario_id,
            "hypothesis": scenario.hypothesis.get("hypothesis", ""),
            "entities": (job.result_summary or {}).get("entities", []) if job else [],
            "text_chunks": await repositories.evidence.chunks(scenario.job_id),
        })
        if result.success and result.insights:
            status = "completed"
            outcome = {**result.insights[0], "warnings": result.warnings}
        elif result.error:
            outcome = {"error": result.error}
    except Exception as e:
        logger.exception("What-if question failed: %s", type(e).__name__)
    await repositories.scenarios.update_result(scenario_id, status, diff_result=outcome)
