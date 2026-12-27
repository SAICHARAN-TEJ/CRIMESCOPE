"""
CrimeScope — Job repository (§12).

Contract (v4.4):
  create(job_id, user_id, source_files, question=None) -> Job
      Raises WriteFailed, so the request fails visibly.
  get(job_id, user_id=None) -> Job | None
      None on missing or DB-down (degraded read → upstream 404); scoped
      to user_id when provided (L4 ownership checks).
  update_status(job_id, status, result_summary=None, error_message=None,
                attempt=None) -> Job | None
      §11 fencing: when attempt is provided, the write only lands if the
      row still holds that attempt — stale pipeline writers lose and get
      None (not an error). Status validated against JOB_STATUSES (L-2).
      Raises WriteFailed on DB error after DLQ enqueue.
  retry(job_id, user_id=None) -> tuple[Job | None, bool]
      H-18 backing store: atomic conditional requeue — only a failed
      or partial job transitions to 'queued' with attempt+1. Returns (job, False) on
      acceptance, (job, True) when the job exists but cannot be retried
      (upstream 409), (None, False) when missing/invisible (upstream 404).
      Raises WriteFailed on DB error — interactive requests never
      silently background-retry.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update

from app.db.dlq import WriteFailed, queue_failed_write, register_replayer
from app.db.models import JOB_STATUSES, CaseShare, Job
from app.db.session import SessionLocal

logger = logging.getLogger("crimescope.db.jobs")

KIND = "job"
ACTIVE = ("queued", "processing")
RETRYABLE = ("failed", "partial")


async def create(
    job_id: str, user_id: str, source_files: list[dict], question: str | None = None
) -> Job:
    """Create a job row. Raises WriteFailed. The write is not queued for later: a
    case that appears long after its request failed would never be run."""
    async with SessionLocal() as session:
        job = Job(
            id=job_id,
            user_id=user_id,
            status="queued",
            attempt=0,
            source_files=source_files,
            question=question,
            result_summary=None,
        )
        session.add(job)
        try:
            await session.commit()
            return job
        except Exception as e:
            await session.rollback()
            logger.warning(f"Job {job_id} create failed: {e}")
            raise WriteFailed(f"job create failed: {job_id}") from e


async def get(job_id: str, user_id: str | None = None) -> Job | None:
    """Fetch a job; None when missing, owned by another principal, or the
    DB is down (degraded read → upstream 404, never a crash)."""
    try:
        async with SessionLocal() as session:
            job = await session.get(Job, job_id)
            if job is None:
                return None
            if user_id is not None and job.user_id != user_id:
                return None
            return job
    except Exception as e:
        logger.warning(f"Job {job_id} read failed (degraded): {e}")
        return None


async def load(job_id: str) -> Job | None:
    """Like get, but raises WriteFailed when the database is down. Workers need to
    tell "gone" from "cannot tell right now"."""
    try:
        async with SessionLocal() as session:
            return await session.get(Job, job_id)
    except Exception as e:
        raise WriteFailed(f"job read failed: {job_id}") from e


async def list_for_user(
    user_id: str, limit: int, offset: int, *, shared: bool = False
) -> list[dict]:
    """Newest first, without the large result column. With shared: colleagues' cases too."""
    visible = Job.user_id == user_id
    if shared:
        visible |= Job.id.in_(select(CaseShare.job_id).where(CaseShare.username == user_id))
    try:
        async with SessionLocal() as session:
            rows = await session.execute(
                select(Job.id, Job.user_id, Job.status, Job.question, Job.source_files, Job.created_at)
                .where(visible)
                .order_by(Job.created_at.desc(), Job.id)
                .limit(limit)
                .offset(offset)
            )
            return [
                {
                    "job_id": r.id,
                    "owner": r.user_id,
                    "status": r.status,
                    "question": r.question or "",
                    "files": [f.get("filename", "") for f in r.source_files or []],
                    "created_at": _utc(r.created_at),
                }
                for r in rows
            ]
    except Exception as e:
        raise WriteFailed("job list failed") from e


async def usage(user_id: str) -> tuple[int, int]:
    """(unfinished cases, cases started in the last 24 hours)."""
    since = datetime.now(UTC) - timedelta(days=1)
    try:
        async with SessionLocal() as session:
            active = await session.scalar(
                select(func.count()).where(Job.user_id == user_id, Job.status.in_(ACTIVE))
            )
            today = await session.scalar(
                select(func.count()).where(Job.user_id == user_id, Job.created_at >= since)
            )
            return active or 0, today or 0
    except Exception as e:
        raise WriteFailed("job usage read failed") from e


async def stalled(older_than_s: int) -> list[tuple[str, int]]:
    """Cases marked as running that have not been touched for a while."""
    before = datetime.now(UTC) - timedelta(seconds=older_than_s)
    async with SessionLocal() as session:
        rows = await session.execute(
            select(Job.id, Job.attempt)
            .where(Job.status == "processing", Job.updated_at < before)
            .limit(100)
        )
        return [(r.id, r.attempt) for r in rows]


async def remove(job_id: str) -> None:
    """Delete a case. Conversations, scenarios and evidence text go with it."""
    async with SessionLocal() as session:
        try:
            await session.execute(delete(Job).where(Job.id == job_id))
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise WriteFailed(f"job delete failed: {job_id}") from e


def _utc(value: datetime) -> str:
    # SQLite drops the time zone. Everything stored is UTC.
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).isoformat()


async def update_status(
    job_id: str,
    status: str,
    result_summary: dict | None = None,
    error_message: str | None = None,
    attempt: int | None = None,
) -> Job | None:
    """Update job status/result. §11: attempt != None fences the write —
    rowcount 0 → stale or missing → None. Raises WriteFailed on DB error
    (after best-effort DLQ enqueue)."""
    if status not in JOB_STATUSES:
        raise ValueError(f"invalid job status: {status!r}")
    async with SessionLocal() as session:
        try:
            stmt = (
                update(Job)
                .where(Job.id == job_id)
                .values(
                    status=status,
                    result_summary=result_summary,
                    error_message=error_message,
                    updated_at=func.now(),
                )
            )
            if attempt is not None:
                stmt = stmt.where(Job.attempt == attempt)
            res = await session.execute(stmt)
            if res.rowcount == 0:
                return None  # missing, or stale attempt (§11 fence) — not an error
            await session.commit()
            return await session.get(Job, job_id)
        except Exception as e:
            await session.rollback()
            logger.warning(f"Job {job_id} status update failed: {e}")
            await queue_failed_write(
                KIND,
                {
                    "action": "update_status",
                    "job_id": job_id,
                    "status": status,
                    "result_summary": result_summary,
                    "error_message": error_message,
                    "attempt": attempt,
                },
            )
            raise WriteFailed(f"job status update failed: {job_id}") from e


async def retry(job_id: str, user_id: str | None = None) -> tuple[Job | None, bool]:
    """Atomically move a failed or partial job back to queued with attempt+1 (§11/H-18).

    Returns:
      (job, False)   — retry accepted; job.status == 'queued', attempt incremented
      (job, True)    — job exists but is not retryable → conflict (upstream 409)
      (None, False)  — job missing or invisible to user_id (upstream 404)
    """
    async with SessionLocal() as session:
        try:
            job = await session.get(Job, job_id)
            if job is None:
                return None, False
            if user_id is not None and job.user_id != user_id:
                return None, False
            res = await session.execute(
                update(Job)
                .where(Job.id == job_id, Job.status.in_(RETRYABLE))
                .values(status="queued", attempt=Job.attempt + 1, updated_at=func.now())
            )
            if res.rowcount == 0:
                return job, True  # exists, but not retryable
            await session.commit()
            await session.refresh(job)
            return job, False
        except Exception as e:
            await session.rollback()
            logger.warning(f"Job {job_id} retry failed: {e}")
            raise WriteFailed(f"job retry failed: {job_id}") from e


async def _replay(payload: dict) -> None:
    action = payload.get("action")
    if action == "update_status":
        result = await update_status(
            payload["job_id"],
            payload["status"],
            payload.get("result_summary"),
            payload.get("error_message"),
            payload.get("attempt"),
        )
        if result is None:
            return  # stale (fence correctly lost) or missing — resolved
    else:
        raise ValueError(f"Unknown job DLQ action: {action}")


register_replayer(KIND, _replay)
