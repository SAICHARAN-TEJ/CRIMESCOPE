"""Markedline — writes the agreed entities and relationships to Neo4j."""

from __future__ import annotations

from typing import Any

from app.core.logger import get_logger
from app.core.redis_client import get_redis
from app.engine.agents.base import BaseAgent
from app.graph.driver import get_neo4j
from app.schemas.events import (
    AgentResult,
    AgentType,
    EventType,
    GraphEdgeEvent,
    GraphNodeEvent,
    WSEvent,
)

logger = get_logger("crimescope.agent.graph")

_SHOWN = ("confidence", "quote", "source", "verification", "votes")


def _properties(item: dict[str, Any]) -> dict[str, Any]:
    """Stored properties always say where the item came from."""
    extra = item.get("properties")
    return {
        **(extra if isinstance(extra, dict) else {}),
        **{k: item[k] for k in _SHOWN if item.get(k) is not None},
    }


class GraphAgent(BaseAgent):
    """Writes are merges, so running a case twice never duplicates anything."""

    agent_type = AgentType.GRAPH
    agent_name = "graph_agent"

    async def _execute(self, job_id: str, payload: dict[str, Any]) -> AgentResult:
        entities, relationships = payload.get("entities", []), payload.get("relationships", [])
        neo4j, redis = get_neo4j(), get_redis()
        labels = {e["id"]: e["type"] for e in entities}

        for label in sorted(set(labels.values())):
            await neo4j.batch_merge_nodes(
                job_id,
                label,
                [
                    {"id": e["id"], "name": e["name"], **_properties(e)}
                    for e in entities
                    if e["type"] == label
                ],
            )
        for e in entities:
            await redis.publish_event(job_id, WSEvent(
                event=EventType.GRAPH_NODE_ADD, job_id=job_id, agent=self.agent_type,
                data=GraphNodeEvent(
                    id=e["id"], label=e["name"], type=e["type"].lower(), properties=_properties(e)
                ).model_dump(),
            ).model_dump())

        written = 0
        for r in relationships:
            source, target = r["source_id"], r["target_id"]
            if not await neo4j.merge_relationship(
                job_id, labels.get(source, "Other"), source,
                labels.get(target, "Other"), target, r["type"], _properties(r),
            ):
                logger.warning("Relationship skipped: an end is missing from the case graph")
                continue
            written += 1
            await redis.publish_event(job_id, WSEvent(
                event=EventType.GRAPH_EDGE_ADD, job_id=job_id, agent=self.agent_type,
                data=GraphEdgeEvent(
                    source=source, target=target, label=r["type"], properties=_properties(r)
                ).model_dump(),
            ).model_dump())

        missing = len(relationships) - written
        return AgentResult(
            agent=self.agent_type,
            success=True,
            facts=[f"{len(entities)} entities and {written} relationships saved"],
            warnings=[f"{missing} relationships could not be saved"] if missing else [],
        )
