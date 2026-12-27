"""
CrimeScope — several independent readers vote on what the evidence contains.

An entity is kept when enough different readers found it. Each reader has one vote
per entity. Names must match exactly after normalising case, spacing and titles:
near-identical names can be two people, and near-identical plates two cars.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable
from typing import Any

from app.core.config import get_settings
from app.engine.agents.base import BaseAgent
from app.engine.agents.entity import EntityAgent
from app.schemas.events import AgentResult, AgentType


def vote(sets: list[list[dict]], key: Callable[[dict], Any], needed: int) -> list[dict]:
    """Items found by at least `needed` readers. Confidence is the share that agreed."""
    found: dict[Any, dict[int, dict]] = {}
    for reader, items in enumerate(sets):
        for item in items:
            seen = found.setdefault(key(item), {})
            if reader not in seen or item["confidence"] > seen[reader]["confidence"]:
                seen[reader] = item
    kept = []
    for by_reader in found.values():
        if len(by_reader) >= needed:
            best = max(by_reader.values(), key=lambda i: i["confidence"])
            kept.append({
                **best,
                "confidence": round(len(by_reader) / len(sets), 2),
                "votes": f"{len(by_reader)} of {len(sets)}",
            })
    return kept


class ConsensusEntityExtractor(BaseAgent):
    agent_type = AgentType.CONSENSUS
    agent_name = "consensus_extractor"
    max_retries = 1  # each reader already retries

    async def _execute(self, job_id: str, payload: dict[str, Any]) -> AgentResult:
        settings = get_settings()
        if not payload.get("text_chunks"):
            return AgentResult(
                agent=self.agent_type, success=True, facts=["No text chunks to read"]
            )

        # Pattern matching gives every reader the same answer, so one is enough.
        readers = max(1, settings.consensus_agent_count) if settings.openrouter_api_key else 1
        results = await asyncio.gather(
            *(EntityAgent().run(job_id, {**payload, "_consensus_index": i}) for i in range(readers))
        )
        good = [r for r in results if r.success]
        if not good:
            return AgentResult(agent=self.agent_type, success=False, error=results[0].error)

        warnings = sorted({w for r in good for w in r.warnings})
        if len(good) < readers:
            warnings.append(f"Only {len(good)} of {readers} independent readers finished")
        needed = max(1, math.ceil(len(good) * settings.consensus_threshold))
        if len(good) > 1:
            needed = max(2, needed)
        entities = vote([r.entities for r in good], lambda e: e["id"], needed)
        kept = {e["id"] for e in entities}
        relationships = [
            r
            for r in vote(
                [r.relationships for r in good],
                lambda r: (r["source_id"], r["target_id"], r["type"]),
                needed,
            )
            if r["source_id"] in kept and r["target_id"] in kept
        ]
        return AgentResult(
            agent=self.agent_type,
            success=True,
            entities=entities,
            relationships=relationships,
            facts=[
                (f"{len(entities)} entities and {len(relationships)} relationships agreed by "
                f"at least {needed} of {len(good)} readers")
            ],
            warnings=warnings,
        )
