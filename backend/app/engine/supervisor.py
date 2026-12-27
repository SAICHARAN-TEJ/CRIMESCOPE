"""
CrimeScope — runs one case through its stages.

  ingest → triage → extract → understand → connect → challenge → verify → report

Files are read by the media workers. Everything else waits on the AI and databases
and runs here. A stage that fails or is cut short says so: the case then ends as
"partial" or "failed", never as "completed".
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.logger import get_logger
from app.core.redis_client import get_redis
from app.db import repositories
from app.db.dlq import WriteFailed
from app.engine.agents.consensus import ConsensusEntityExtractor
from app.engine.agents.graph import GraphAgent
from app.engine.agents.persona import PersonaAgent, get_default_personas
from app.engine.agents.report import ReportAgent
from app.engine.agents.verify import Corpus, VerifyAgent, check
from app.schemas.events import (
    ActivityData,
    ActivityLevel,
    AgentResult,
    EventType,
    JobStatus,
    PipelineResult,
    StageState,
    StageUpdateData,
    WSEvent,
)

logger = get_logger("crimescope.engine.supervisor")

READ_TIMEOUT = 1500  # seconds for one file, including its wait in the queue
AGENT_TIMEOUT = 900
POLL_INTERVAL = 1.0
_LATER_STAGES = (
    ("understand", "Understand"), ("connect", "Connect"), ("challenge", "Challenge"),
    ("verify", "Verify"), ("report", "Report"),
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class _StageTracker:
    """Emits honest STAGE_UPDATE/ACTIVITY pairs for the observable pipeline.

    One instance per Supervisor.run() call. Tracks first-ACTIVE timestamps so
    `started_at` is recorded exactly once per stage, and emits a terminal
    transition only when the stage has actually been started (a terminal for
    an un-started stage would be a lie about work that never ran).
    """

    def __init__(self, job_id: str, attempt: int | None) -> None:
        self._job_id = job_id
        self._attempt = attempt
        self._started_at: dict[str, str] = {}
        self.latest: dict[str, dict[str, Any]] = {}  # saved with the case

    async def _publish(self, event: WSEvent) -> None:
        try:
            redis = get_redis()
            await redis.publish_event(self._job_id, event.model_dump())
        except Exception as e:  # Best-effort — never fail the pipeline over UI
            logger.warning(f"[Stages] Failed to publish {event.event}: {e}")

    async def transition(
        self,
        stage: str,
        label: str,
        state: StageState,
        detail: str = "",
        agents: list[str] | None = None,
        item_count: int | None = None,
        activity_text: str | None = None,
        activity_level: str = "info",
    ) -> None:
        """Emit one STAGE_UPDATE (+ optional ACTIVITY twin)."""
        terminal_states = {
            StageState.COMPLETED,
            StageState.FAILED,
            StageState.CANCELLED,
            StageState.SKIPPED,
        }
        now = _now_iso()
        if state in (StageState.ACTIVE, StageState.WAITING) and stage not in self._started_at:
            self._started_at[stage] = now

        # Include the original start timestamp on every subsequent update so
        # a replayed terminal event is self-describing.  A skipped stage that
        # never ran intentionally has no started_at value.
        started_at = self._started_at.get(stage)
        completed_at = now if state in terminal_states else None

        data = StageUpdateData(
            stage=stage,
            state=state,
            label=label,
            detail=detail[:255],
            agents=agents or [],
            item_count=item_count,
            started_at=started_at,
            completed_at=completed_at,
        ).model_dump(mode="json")
        self.latest[stage] = data
        await self._publish(WSEvent(
            event=EventType.STAGE_UPDATE,
            job_id=self._job_id,
            data=_with_job_attempt(data, self._attempt),
        ))
        if activity_text:
            await self.activity(stage, activity_text, level=activity_level)

    async def activity(
        self, stage: str, text: str, actor: str = "pipeline", level: str = "info"
    ) -> None:
        """Emit one semantic ACTIVITY line (bounded by schema to ≤120 chars)."""
        try:
            activity_level = ActivityLevel(level)
        except ValueError:
            activity_level = ActivityLevel.INFO
        await self._publish(WSEvent(
            event=EventType.ACTIVITY,
            job_id=self._job_id,
            data=_with_job_attempt(ActivityData(
                actor=actor,
                stage=stage,
                text=text[:120],
                level=activity_level,
            ).model_dump(), self._attempt),
        ))


def _with_job_attempt(data: dict[str, Any], attempt: int | None) -> dict[str, Any]:
    """Attach the §11 job attempt to event metadata when present (L5a).

    Published under "job_attempt" — agent events already use "attempt" for
    the agent-internal retry count.
    """
    if attempt is not None:
        return {**data, "job_attempt": attempt}
    return data


def _kind(file_meta: dict[str, Any]) -> str:
    """Declared type, for progress messages only. The worker checks the content."""
    declared = str(file_meta.get("content_type", ""))
    if declared.startswith("video/"):
        return "video"
    return "photo" if declared.startswith("image/") else "document"


def _plural(count: int, noun: str) -> str:
    irregular = {"entity": "entities"}
    return f"{count} {noun if count == 1 else irregular.get(noun, noun + 's')}"


class Supervisor:
    def __init__(self) -> None:
        self.consensus_agent = ConsensusEntityExtractor()
        self.graph_agent = GraphAgent()
        self.verify_agent = VerifyAgent()
        self.report_agent = ReportAgent()

    async def run(
        self, job_id: str, files: list[dict[str, Any]], question: str = "", attempt: int = 0
    ) -> PipelineResult:
        """Run the whole case and return what it found. Does not touch the case row."""
        start = time.time()
        warnings: list[str] = []
        failed = False
        later: dict[str, AgentResult] = {}
        base = {"question": question, "attempt": attempt}
        stages = _StageTracker(job_id, attempt)
        await get_redis().publish_event(job_id, WSEvent(
            event=EventType.JOB_STARTED, job_id=job_id,
            data=_with_job_attempt({"file_count": len(files), "question": question}, attempt),
        ).model_dump())

        # ── Ingest and triage ─────────────────────────────────────────
        total = _plural(len(files), "file")
        await stages.transition(
            "ingest", "Ingest", StageState.ACTIVE, detail=f"{total} received", item_count=len(files)
        )
        await stages.transition(
            "ingest", "Ingest", StageState.COMPLETED, detail=f"{total} received",
            item_count=len(files), activity_text=f"{total} received",
        )
        await stages.transition("triage", "Triage", StageState.ACTIVE, detail="Sorting files")
        kinds = [_kind(f) for f in files]
        sorted_kinds = ", ".join(_plural(kinds.count(k), k) for k in sorted(set(kinds)))
        await stages.transition(
            "triage", "Triage", StageState.COMPLETED, detail=sorted_kinds, item_count=len(files)
        )

        # ── Extract ───────────────────────────────────────────────────
        await stages.transition(
            "extract", "Extract", StageState.ACTIVE, detail="Reading files",
            agents=sorted({"video" if k == "video" else "document" for k in kinds}),
            item_count=len(files),
        )
        read = await self._read_files(job_id, files, attempt)
        evidence, chunks = [], []
        for item in read:
            chunks.extend(item.get("chunks") or [])
            evidence.append({k: v for k, v in item.items() if k != "chunks"})
            if item.get("error"):
                warnings.append(f"{item['filename']}: {item['error']}")
            elif item.get("incomplete"):
                warnings.extend(f"{item['filename']}: {n}" for n in item.get("notes", []))
        chunks, cut = self._within_limit(chunks)
        if cut:
            warnings.append(cut)
        unread = sum(1 for item in read if item.get("error"))
        if chunks:
            try:
                await repositories.evidence.replace(job_id, chunks)
            except WriteFailed:
                warnings.append("The evidence text was not saved, so follow-up questions may fail")
        await stages.transition(
            "extract", "Extract", StageState.COMPLETED if not unread else StageState.FAILED,
            detail=(
                f"{_plural(len(chunks), 'section')} of text"
                if not unread else f"{unread} of {total} could not be read"
            ),
            item_count=len(files) - unread,
            activity_text=f"{len(files) - unread} of {total} read",
            activity_level="warn" if unread else "success",
        )

        async def stop(detail: str, after: int) -> PipelineResult:
            """End early: the remaining stages have nothing to work with."""
            for stage, label in _LATER_STAGES[after:]:
                await stages.transition(stage, label, StageState.SKIPPED, detail=detail)
            return PipelineResult(
                job_id=job_id, status=JobStatus.FAILED, evidence=evidence,
                warnings=list(dict.fromkeys(warnings)), stages=list(stages.latest.values()),
                total_processing_time_ms=(time.time() - start) * 1000,
            )

        if not chunks:
            return await stop("Nothing to read", 0)

        # ── Understand ────────────────────────────────────────────────
        await stages.transition(
            "understand", "Understand", StageState.ACTIVE,
            detail="Independent readers are finding people, places and events",
            agents=["consensus", "entity"], item_count=len(chunks),
        )
        found = await self._run_with_timeout(
            "consensus", self.consensus_agent, job_id, {**base, "text_chunks": chunks}
        )
        entities, relationships = found.entities, found.relationships
        warnings += found.warnings
        # Labelled now so the saved graph says how well each item is supported.
        corpus = Corpus(chunks)
        check(entities, corpus)
        check(relationships, corpus)
        summary = f"{_plural(len(entities), 'entity')}, {_plural(len(relationships), 'link')}"
        await self._finish(stages, "understand", "Understand", found, summary, len(entities))
        if not found.success:
            # The same problem would repeat in every later step, and cost more.
            warnings.insert(0, found.error or "The evidence could not be analysed")
            return await stop("The evidence could not be analysed", 1)

        case = {
            **base, "text_chunks": chunks, "entities": entities, "relationships": relationships,
        }

        # ── Connect ───────────────────────────────────────────────────
        if entities:
            await stages.transition(
                "connect", "Connect", StageState.ACTIVE, detail="Building the case graph",
                agents=["graph"], item_count=len(entities),
            )
            saved = await self._run_with_timeout("graph", self.graph_agent, job_id, case)
            later["Saving the connections"] = saved
            warnings += saved.warnings
            failed |= not saved.success
            await self._finish(stages, "connect", "Connect", saved, f"{summary} saved", len(entities))
        else:
            await stages.transition(
                "connect", "Connect", StageState.SKIPPED, detail="No entities to connect"
            )

        # ── Challenge ─────────────────────────────────────────────────
        has_ai = bool(get_settings().openrouter_api_key)
        perspectives: list[dict[str, Any]] = []
        if has_ai:
            experts = get_default_personas()[: get_settings().max_personas]
            await stages.transition(
                "challenge", "Challenge", StageState.ACTIVE,
                detail=f"{_plural(len(experts), 'expert')} reviewing the case",
                agents=["persona"], item_count=len(experts),
            )
            views = await self._run_personas(job_id, case, experts)
            perspectives = [i for v in views if v.success for i in v.insights]
            missing = len(experts) - len(perspectives)
            if missing:
                reason = next((v.error for v in views if not v.success), "")
                warnings.append(f"{missing} of {len(experts)} expert reviews failed: {reason}")
            await stages.transition(
                "challenge", "Challenge",
                StageState.COMPLETED if perspectives else StageState.FAILED,
                detail=f"{len(perspectives)} of {len(experts)} expert reviews written",
                item_count=len(perspectives),
                activity_text=f"{_plural(len(perspectives), 'expert review')} written",
                activity_level="warn" if missing else "success",
            )
        else:
            await stages.transition(
                "challenge", "Challenge", StageState.SKIPPED, detail="Needs an AI key"
            )

        # ── Verify ────────────────────────────────────────────────────
        await stages.transition(
            "verify", "Verify", StageState.ACTIVE,
            detail="Looking up every quote and comparing statements", agents=["verify"],
        )
        verified = await self._run_with_timeout("verify", self.verify_agent, job_id, case)
        later["Checking the quotes"] = verified
        contradictions = verified.insights
        warnings += verified.warnings
        failed |= not verified.success
        await self._finish(
            stages, "verify", "Verify", verified, "; ".join(verified.facts), len(contradictions)
        )

        # ── Report ────────────────────────────────────────────────────
        report = None
        if has_ai:
            await stages.transition(
                "report", "Report", StageState.ACTIVE, detail="Writing the case report",
                agents=["report"],
            )
            written = await self._run_with_timeout(
                "report", self.report_agent, job_id, {**case, "contradictions": contradictions}
            )
            later["Writing the report"] = written
            warnings += written.warnings
            failed |= not written.success
            report = written.insights[0] if written.success and written.insights else None
            await self._finish(stages, "report", "Report", written, "Case report written", None)
        else:
            await stages.transition(
                "report", "Report", StageState.SKIPPED, detail="Needs an AI key"
            )

        for name, result in later.items():
            if not result.success:
                warnings.append(f"{name} failed: {result.error}")
        if not entities and not report:
            status = JobStatus.FAILED
        elif failed or warnings:
            status = JobStatus.PARTIAL
        else:
            status = JobStatus.COMPLETED
        return PipelineResult(
            job_id=job_id,
            status=status,
            evidence=evidence,
            entities=entities,
            relationships=relationships,
            perspectives=perspectives,
            contradictions=contradictions,
            report=report,
            warnings=list(dict.fromkeys(warnings)),
            stages=list(stages.latest.values()),
            total_entities=len(entities),
            total_relationships=len(relationships),
            total_processing_time_ms=(time.time() - start) * 1000,
        )

    @staticmethod
    async def _finish(
        stages: _StageTracker, stage: str, label: str, result: AgentResult, detail: str,
        count: int | None,
    ) -> None:
        await stages.transition(
            stage, label, StageState.COMPLETED if result.success else StageState.FAILED,
            detail=detail if result.success else (result.error or f"{label} failed"),
            item_count=count,
            activity_text=detail if result.success else f"{label} failed",
            activity_level="success" if result.success else "error",
        )

    @staticmethod
    def _within_limit(chunks: list[str]) -> tuple[list[str], str]:
        limit, used = get_settings().max_evidence_chars, 0
        for i, chunk in enumerate(chunks):
            used += len(chunk)
            if used > limit:
                return chunks[:i], (
                    f"The case is very large: only the first {i} of {len(chunks)} "
                    "evidence sections were analysed"
                )
        return chunks, ""

    async def _read_files(
        self, job_id: str, files: list[dict[str, Any]], attempt: int
    ) -> list[dict[str, Any]]:
        """Send every file to the media workers and wait for all of them."""
        from app.engine.tasks import process_evidence

        async def read(file_meta: dict[str, Any]) -> dict[str, Any]:
            name = str(file_meta.get("filename", "file"))
            try:
                task = await asyncio.to_thread(process_evidence.delay, job_id, file_meta, attempt)
                deadline = time.monotonic() + READ_TIMEOUT
                while time.monotonic() < deadline:
                    if await asyncio.to_thread(task.ready):
                        result = task.result
                        if isinstance(result, dict):
                            await asyncio.to_thread(task.forget)
                            return result
                        break
                    await asyncio.sleep(POLL_INTERVAL)
                else:
                    await asyncio.to_thread(task.revoke, terminate=True)
                    return {"filename": name, "error": "Reading the file took too long"}
            except Exception as e:
                logger.exception("File task failed: %s", type(e).__name__)
            return {"filename": name, "error": "The file could not be processed"}

        return await asyncio.gather(*(read(f) for f in files))

    async def _run_with_timeout(
        self, name: str, agent: Any, job_id: str, payload: dict[str, Any]
    ) -> AgentResult:
        """Agents report their own failures. This only covers one that never returns."""
        try:
            return await asyncio.wait_for(agent.run(job_id, payload), timeout=AGENT_TIMEOUT)
        except TimeoutError:
            logger.warning(f"Agent {name} timed out after {AGENT_TIMEOUT}s")
            message = "This step took too long"
            await get_redis().publish_event(job_id, WSEvent(
                event=EventType.AGENT_ERROR, job_id=job_id, agent=agent.agent_type,
                data=_with_job_attempt(
                    {"error": message, "recoverable": True}, payload.get("attempt")
                ),
            ).model_dump())
            return AgentResult(agent=agent.agent_type, success=False, error=message)

    async def _run_personas(
        self, job_id: str, case: dict[str, Any], experts: list[Any]
    ) -> list[AgentResult]:
        return await asyncio.gather(
            *(
                self._run_with_timeout(e.name, PersonaAgent(persona=e), job_id, case)
                for e in experts
            )
        )
