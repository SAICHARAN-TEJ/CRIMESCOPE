"""
CrimeScope — cases API.

Every case belongs to one person, who can share it with colleagues. Any other case
answers 404, the same as a case that does not exist.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from redis.exceptions import RedisError
from sqlalchemy import text

from app.api.access import can_open, log, log_visit
from app.api.dependencies import ai_rate_limit, inject_correlation_id, rate_limit
from app.core.config import get_settings
from app.core.licence import EXPORT, SHARING, get_licence, require_feature
from app.core.logger import get_logger
from app.core.redis_client import get_redis
from app.core.security import get_current_user, sanitize_input
from app.db import repositories
from app.db.dlq import WriteFailed
from app.db.models import Job
from app.db.session import engine
from app.engine import llm
from app.engine.agents.persona import get_default_personas, materialize_graph_personas
from app.engine.agents.report import ReportAgent
from app.engine.export import report_docx
from app.engine.text import body, source_of
from app.graph.driver import GraphUnavailable, get_neo4j
from app.schemas.events import (
    AnalysisStartRequest,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    JobResponse,
    JobStatus,
    PersonaMaterialized,
    PersonaMaterializeResponse,
    PresignedURLResponse,
    ScenarioRequest,
    ShareRequest,
    UploadInitRequest,
)
from app.storage.minio_client import UPLOAD_EXPIRY_S, StorageError, get_minio

router = APIRouter(dependencies=[Depends(inject_correlation_id)])
logger = get_logger("crimescope.api")

CurrentUser = Depends(get_current_user)


async def _own_job(job_id: str, user: dict[str, Any]) -> Job:
    """For changing, sharing or deleting a case."""
    job = await _open_job(job_id, user)
    if job.user_id != user["sub"]:
        raise HTTPException(403, "Only the owner of the case can do this")
    return job


async def _open_job(job_id: str, user: dict[str, Any]) -> Job:
    """For reading and questioning: one's own cases, and those a colleague shared."""
    job = await repositories.jobs.load(job_id)
    if job is None or not await can_open(job, user["sub"]):
        raise HTTPException(404, "Case not found")
    return job


def _finished(job: Job) -> dict[str, Any]:
    """The result of a case that can be questioned."""
    if job.status in repositories.jobs.ACTIVE:
        raise HTTPException(409, "The case is still being analysed")
    return job.result_summary or {}


async def _graph(job_id: str) -> dict[str, Any]:
    try:
        return await get_neo4j().get_subgraph(job_id)
    except GraphUnavailable as e:
        raise HTTPException(503, "The case graph is unavailable for a moment") from e


# ── Upload ────────────────────────────────────────────────────────────────


@router.post(
    "/upload/presign", response_model=PresignedURLResponse, tags=["Cases"],
    dependencies=[Depends(rate_limit)],
)
async def presign_upload(req: UploadInitRequest, user: dict[str, Any] = CurrentUser):
    """A one-time form for uploading one file straight to storage."""
    max_mb = get_settings().max_download_mb
    if req.file_size > max_mb * 1024 * 1024:
        raise HTTPException(413, f"Files can be at most {max_mb} MB")
    # The name is kept with the case. The storage path never contains user text.
    object_key = f"uploads/{user['sub']}/{uuid4().hex}"
    try:
        form = await asyncio.to_thread(
            get_minio().upload_form, object_key, req.content_type, req.file_size
        )
        await get_redis().client.set(f"crimescope:upload:{object_key}", user["sub"], ex=86400)
    except (StorageError, RedisError, OSError, AttributeError) as e:
        raise HTTPException(503, "Uploads are unavailable for a moment") from e
    return PresignedURLResponse(object_key=object_key, expires_in=UPLOAD_EXPIRY_S, **form)


# ── Cases ─────────────────────────────────────────────────────────────────


async def _queue(job_id: str, attempt: int) -> None:
    from app.engine.tasks import run_analysis

    try:
        await asyncio.to_thread(run_analysis.delay, job_id, attempt)
    except Exception as e:
        logger.exception("Case could not be queued: %s", type(e).__name__)
        await repositories.jobs.update_status(
            job_id, JobStatus.FAILED.value, attempt=attempt,
            error_message="The case could not be queued",
        )
        raise HTTPException(503, "The analysis queue is unavailable. Try again shortly") from e


async def _check_quota(user_id: str) -> None:
    s = get_settings()
    active, today = await repositories.jobs.usage(user_id)
    if active >= s.max_active_cases:
        raise HTTPException(429, f"You can run {s.max_active_cases} cases at a time")
    if today >= s.max_cases_per_day:
        raise HTTPException(429, f"You can start {s.max_cases_per_day} cases a day")


@router.post(
    "/analysis/start", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED,
    tags=["Cases"], dependencies=[Depends(ai_rate_limit)],
)
async def start_analysis(
    req: AnalysisStartRequest, request: Request, user: dict[str, Any] = CurrentUser
):
    """Start a case from files uploaded with /upload/presign."""
    user_id, s = user["sub"], get_settings()
    keys = [f.object_key for f in req.files]
    if len(keys) > s.max_files_per_case:
        raise HTTPException(422, f"A case can have at most {s.max_files_per_case} files")
    if len(set(keys)) != len(keys):
        raise HTTPException(422, "The same file was added twice")
    if any(not k.startswith(f"uploads/{user_id}/") for k in keys):
        raise HTTPException(403, "This file does not belong to you")
    await _check_quota(user_id)

    try:
        redis = get_redis().client
        owners = await redis.mget([f"crimescope:upload:{k}" for k in keys])
        if any(owner != user_id for owner in owners):
            raise HTTPException(403, "This upload is unknown or was already used")
        sizes = await asyncio.gather(*(asyncio.to_thread(get_minio().size, k) for k in keys))
        for file, size in zip(req.files, sizes, strict=True):
            if size is None:
                raise HTTPException(409, f"{file.filename} was not uploaded completely")
        # Each upload starts one case. DEL counts, so of two equal requests one wins.
        if await redis.delete(*(f"crimescope:upload:{k}" for k in keys)) != len(keys):
            raise HTTPException(409, "This case was already started")
    except (RedisError, OSError, AttributeError, StorageError) as e:
        raise HTTPException(503, "Evidence storage is unavailable for a moment") from e

    job_id = uuid4().hex
    files = [
        {**f.model_dump(), "file_size": size} for f, size in zip(req.files, sizes, strict=True)
    ]
    await repositories.jobs.create(job_id, user_id, files, question=req.question.strip())
    await log(request, user, "case_started", job_id, f"{len(files)} files")
    await _queue(job_id, 0)
    return JobResponse(job_id=job_id, status=JobStatus.QUEUED, ws_url=f"/ws/analysis/{job_id}")


@router.get("/analysis", tags=["Cases"], dependencies=[Depends(rate_limit)])
async def list_cases(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10_000),
    user: dict[str, Any] = CurrentUser,
):
    """Your cases, newest first."""
    return {"cases": await repositories.jobs.list_for_user(
        user["sub"], limit, offset, shared=SHARING in get_licence().features
    )}


@router.get("/analysis/{job_id}", tags=["Cases"], dependencies=[Depends(rate_limit)])
async def get_case(job_id: str, request: Request, user: dict[str, Any] = CurrentUser):
    job = await _open_job(job_id, user)
    await log_visit(request, user, "case_opened", job_id)
    mine = job.user_id == user["sub"]
    return {
        "job_id": job.id,
        "owner": job.user_id,
        "mine": mine,
        "shared_with": await repositories.shares.people(job_id) if mine else [],
        "status": job.status,
        "question": job.question or "",
        "files": [
            {k: f.get(k) for k in ("filename", "content_type", "file_size")}
            for f in job.source_files or []
        ],
        "result": job.result_summary,
        "error": job.error_message,
        "conversation": await repositories.conversations.latest(job_id),
    }


@router.get("/analysis/{job_id}/evidence", tags=["Cases"], dependencies=[Depends(rate_limit)])
async def get_evidence_text(job_id: str, request: Request, user: dict[str, Any] = CurrentUser):
    """The text that was read from the evidence, so every quote can be shown in place."""
    await _open_job(job_id, user)
    await log_visit(request, user, "evidence_read", job_id)
    return {
        "sections": [
            {"source": source_of(c), "text": body(c)}
            for c in await repositories.evidence.chunks(job_id)
        ]
    }


@router.post(
    "/analysis/{job_id}/retry", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED,
    tags=["Cases"], dependencies=[Depends(ai_rate_limit)],
)
async def retry_analysis(job_id: str, request: Request, user: dict[str, Any] = CurrentUser):
    """Run a failed or incomplete case again."""
    await _own_job(job_id, user)
    await _check_quota(user["sub"])
    job, conflict = await repositories.jobs.retry(job_id, user_id=user["sub"])
    if job is None:
        raise HTTPException(404, "Case not found")
    if conflict:
        raise HTTPException(409, "Only failed or incomplete cases can run again")
    await log(request, user, "case_run_again", job_id)
    try:
        await get_redis().clear_events(job_id)
    except (RedisError, OSError):
        logger.warning("Old progress events were not cleared")
    await _queue(job_id, job.attempt)
    return JobResponse(job_id=job_id, status=JobStatus.QUEUED, ws_url=f"/ws/analysis/{job_id}")


@router.delete(
    "/analysis/{job_id}", status_code=204, tags=["Cases"], dependencies=[Depends(rate_limit)]
)
async def delete_case(job_id: str, request: Request, user: dict[str, Any] = CurrentUser):
    """Delete a case with its files, graph, text and conversations."""
    job = await _own_job(job_id, user)
    if job.status in repositories.jobs.ACTIVE:
        raise HTTPException(409, "The case is still being analysed")
    # The case row goes last. If anything fails, the case stays visible to try again.
    try:
        keys = [f["object_key"] for f in job.source_files or []]
        await asyncio.to_thread(get_minio().delete, keys)
        await get_neo4j().delete_case(job_id)
        await get_redis().clear_events(job_id)
    except (StorageError, GraphUnavailable, RedisError, OSError) as e:
        raise HTTPException(503, "The case could not be deleted completely. Try again") from e
    await repositories.jobs.remove(job_id)
    await log(request, user, "case_deleted", job_id)
    return Response(status_code=204)


# ── Sharing and export ────────────────────────────────────────────────────


@router.post(
    "/analysis/{job_id}/share", status_code=204, tags=["Cases"], dependencies=[Depends(rate_limit)]
)
async def share_case(
    job_id: str, req: ShareRequest, request: Request, user: dict[str, Any] = CurrentUser
):
    """Let a colleague read and question a case. Only the owner can delete it."""
    require_feature(SHARING)
    await _own_job(job_id, user)
    username = req.username.strip()
    if username == user["sub"]:
        raise HTTPException(422, "This is your own case")
    if await repositories.users.get_by_username(username) is None:
        raise HTTPException(404, "There is no such person")
    await repositories.shares.add(job_id, username)
    await log(request, user, "case_shared", job_id, username)


@router.delete(
    "/analysis/{job_id}/share/{username}", status_code=204, tags=["Cases"],
    dependencies=[Depends(rate_limit)],
)
async def stop_sharing(
    job_id: str, username: str, request: Request, user: dict[str, Any] = CurrentUser
):
    """Works in every plan: taking access away is never held back."""
    await _own_job(job_id, user)
    await repositories.shares.remove(job_id, username)
    await log(request, user, "case_unshared", job_id, username)


@router.get("/analysis/{job_id}/report.docx", tags=["Cases"], dependencies=[Depends(rate_limit)])
async def download_report(job_id: str, request: Request, user: dict[str, Any] = CurrentUser):
    require_feature(EXPORT)
    job = await _open_job(job_id, user)
    data = await asyncio.to_thread(
        report_docx, job_id, job.question or "", _finished(job), user["sub"]
    )
    await log(request, user, "report_exported", job_id)
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="case-{job_id[:8]}.docx"'},
    )


@router.get("/graph/{job_id}", tags=["Cases"], dependencies=[Depends(rate_limit)])
async def get_graph(job_id: str, user: dict[str, Any] = CurrentUser):
    await _open_job(job_id, user)
    return await _graph(job_id)


# ── Experts, people and questions ─────────────────────────────────────────


@router.get("/personas", tags=["Questions"], dependencies=[Depends(rate_limit)])
async def list_personas():
    """The experts who review each case."""
    return {
        "personas": [
            {"name": p.name, "role": p.role, "expertise_tags": p.expertise_tags}
            for p in get_default_personas()
        ]
    }


@router.post(
    "/analysis/{job_id}/personas", response_model=PersonaMaterializeResponse,
    tags=["Questions"], dependencies=[Depends(rate_limit)],
)
async def people_in_case(job_id: str, user: dict[str, Any] = CurrentUser):
    """People in the case graph whose record can be questioned."""
    await _open_job(job_id, user)
    graph = await _graph(job_id)
    people = materialize_graph_personas(graph, max_personas=20)
    return PersonaMaterializeResponse(
        job_id=job_id,
        personas=[
            PersonaMaterialized(
                persona_id=p.node_id, name=p.person_name, role=p.role_hint,
                evidence_refs=p._evidence_refs(), grounded_nodes=len(p._evidence_refs()),
                statements=[
                    str(p.node_props[k]) for k in ("description", "quote") if p.node_props.get(k)
                ],
            )
            for p in people
        ],
        count=len(people),
        total_person_nodes=sum(1 for n in graph["nodes"] if n.get("type") == "Person"),
    )


@router.post(
    "/chat", response_model=ChatResponse, tags=["Questions"], dependencies=[Depends(ai_rate_limit)]
)
async def send_chat(req: ChatRequest, request: Request, user: dict[str, Any] = CurrentUser):
    """Ask about a case, or question one person's record."""
    result = _finished(await _open_job(req.job_id, user))
    message = sanitize_input(req.message)
    if not message:
        raise HTTPException(422, "Type a question first")
    await log(request, user, "question_asked", req.job_id)

    if req.persona_id:
        people = materialize_graph_personas(await _graph(req.job_id), max_personas=500)
        agent = next((p for p in people if p.node_id == req.persona_id), None)
        if agent is None:
            raise HTTPException(404, "This person is not in the case")

    conversation_id = req.conversation_id or f"conv-{uuid4().hex}"
    try:
        await repositories.conversations.ensure(conversation_id, req.job_id, req.persona_id)
    except ValueError as e:
        raise HTTPException(404, "Conversation not found") from e
    history = await repositories.conversations.history(conversation_id)

    if req.persona_id:
        answer = await agent.run(req.job_id, {"message": message, "history": history[-10:]})
        reply = answer.entities[0]["message"] if answer.success else ""
        sources = agent._evidence_refs()
    else:
        answer = await ReportAgent().run(req.job_id, {
            "message": message,
            "conversation_history": history,
            "entities": result.get("entities", []),
            "relationships": result.get("relationships", []),
            "contradictions": result.get("contradictions", []),
            "text_chunks": await repositories.evidence.chunks(req.job_id),
        })
        reply = answer.insights[0]["message"] if answer.success else ""
        sources = []
    if not reply:
        raise HTTPException(503, answer.error or "No answer was produced")

    for role, content in (("user", message), ("assistant", reply)):
        try:
            await repositories.conversations.add_message(conversation_id, role, content)
        except WriteFailed:
            logger.warning("Message not saved yet, the write will be repeated")
    return ChatResponse(
        conversation_id=conversation_id, message=reply, sources=sources, persona_id=req.persona_id
    )


@router.post(
    "/scenario", status_code=status.HTTP_202_ACCEPTED, tags=["Questions"],
    dependencies=[Depends(ai_rate_limit)],
)
async def ask_what_if(req: ScenarioRequest, request: Request, user: dict[str, Any] = CurrentUser):
    """Test a hypothesis. Read the outcome from GET /scenario/{id}."""
    from app.engine.tasks import run_scenario

    if not get_settings().scenario_enabled:
        raise HTTPException(403, "What-if questions are turned off")
    if not get_settings().openrouter_api_key:
        raise HTTPException(503, str(llm.LLMUnavailable("No AI key is configured")))
    _finished(await _open_job(req.job_id, user))
    hypothesis = sanitize_input(req.hypothesis)
    if not hypothesis:
        raise HTTPException(422, "Type a hypothesis first")
    await log(request, user, "what_if_asked", req.job_id)
    scenario_id = f"scenario-{uuid4().hex}"
    await repositories.scenarios.create(
        scenario_id, req.job_id, {"hypothesis": hypothesis}, status="pending"
    )
    try:
        await asyncio.to_thread(run_scenario.delay, scenario_id)
    except Exception as e:
        logger.exception("What-if could not be queued: %s", type(e).__name__)
        raise HTTPException(503, "The analysis queue is unavailable. Try again shortly") from e
    return {"scenario_id": scenario_id, "hypothesis": hypothesis, "status": "pending"}


@router.get("/scenario/{scenario_id}", tags=["Questions"], dependencies=[Depends(rate_limit)])
async def get_scenario(scenario_id: str, user: dict[str, Any] = CurrentUser):
    scenario = await repositories.scenarios.get(scenario_id)
    if scenario is None:
        raise HTTPException(404, "Question not found")
    await _open_job(scenario.job_id, user)
    return {
        "scenario_id": scenario.id,
        "job_id": scenario.job_id,
        "hypothesis": scenario.hypothesis.get("hypothesis", ""),
        "status": scenario.status,
        "result": scenario.diff_result,
    }


# ── Health ────────────────────────────────────────────────────────────────

_HEALTH_CACHE_S = 5
_health: tuple[float, dict[str, str]] = (0.0, {})


async def _database_health() -> str:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return "ok"
    except Exception as e:
        logger.warning("Database health check failed: %s", type(e).__name__)
        return "error"


@router.get("/healthz", response_model=HealthResponse, tags=["Health"])
async def health_check(response: Response):
    """Open to all, so it is cached and names no addresses or errors."""
    global _health
    if time.monotonic() - _health[0] > _HEALTH_CACHE_S:
        redis, neo4j, storage, database = await asyncio.gather(
            get_redis().health(), get_neo4j().health(),
            asyncio.to_thread(get_minio().health), _database_health(),
        )
        _health = (time.monotonic(), {
            "redis": redis["status"], "neo4j": neo4j["status"],
            "storage": storage["status"], "database": database,
        })
    services = _health[1]
    healthy = all(v == "ok" for v in services.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="healthy" if healthy else "degraded", services=services)
