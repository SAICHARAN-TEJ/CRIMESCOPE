"""
Markedline — Observable Investigation event acceptance tests (contract §2-4).

Covers the three new event types added by docs/OBSERVABLE_CONTRACT.md:
  2-A  payload model validation (StageUpdateData / ActivityData /
       DecompUpdateData), including the 120-char ActivityData bound
  2-C  worker decomposition payload shapes via the tasks emission helpers

The stage walk itself is covered by test_analysis.py.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.engine.tasks import (
    _evidence_id,
    _publish_activity,
    _publish_decomp,
)
from app.schemas.events import (
    ActivityData,
    AgentWaitingData,
    DecompUpdateData,
    EventType,
    StageState,
    StageUpdateData,
)

# ── 2-A: payload models ───────────────────────────────────────────────────

def test_stage_update_data_happy_path():
    d = StageUpdateData(stage="extract", state=StageState.ACTIVE, label="Extract")
    assert d.model_dump()["state"] == "ACTIVE"
    assert d.agents == []  # default_factory, never a shared mutable


def test_stage_update_data_plain_string_state():
    """Lax validation: plain JSON strings must coerce into the enum."""
    d = StageUpdateData(stage="verify", state="SKIPPED", label="Verify")  # type: ignore[arg-type]
    assert d.state is StageState.SKIPPED


def test_stage_update_data_rejects_unknown_state():
    with pytest.raises(ValidationError):
        StageUpdateData(
            stage="x", state="PENDING", label="X"  # type: ignore[arg-type]  # not a StageState
        )


def test_activity_data_enforces_120_char_bound():
    with pytest.raises(ValidationError):
        ActivityData(actor="video", stage="extract", text="x" * 121)
    ok = ActivityData(actor="video", stage="extract", text="x" * 120)
    assert len(ok.text) == 120


def test_activity_data_rejects_empty_actor():
    with pytest.raises(ValidationError):
        ActivityData(actor="", stage="extract", text="line")


def test_decomp_update_data_shape():
    d = DecompUpdateData(
        evidence_id="ev-a", filename="a.mp4", step="frames",
        state="active", detail="decoding",
        progress={"current": 3, "total": 10},
    )
    dumped = d.model_dump()
    assert dumped["progress"] == {"current": 3, "total": 10}
    assert dumped["state"] == "active"


def test_decomp_update_data_progress_optional():
    d = DecompUpdateData(evidence_id="ev-a", filename="a.mp4", step="metadata", state="done")
    assert d.progress is None


def test_event_type_enum_has_new_members():
    assert EventType.STAGE_UPDATE.value == "STAGE_UPDATE"
    assert EventType.ACTIVITY.value == "ACTIVITY"
    assert EventType.DECOMP_UPDATE.value == "DECOMP_UPDATE"
    assert EventType.AGENT_WAITING.value == "AGENT_WAITING"


def test_agent_waiting_data_shape():
    d = AgentWaitingData(
        agent="entity",
        reason="waiting for extraction results",
        upstream=[{"agent": "video", "status": "running"}],
        expected_next="Entity Resolution",
    )
    assert d.agent == "entity"
    assert d.upstream[0]["status"] == "running"


def test_stage_state_members():
    expected = {"QUEUED", "ACTIVE", "WAITING", "BLOCKED", "COMPLETED",
                "FAILED", "CANCELLED", "SKIPPED"}
    assert {s.name for s in StageState} == expected


# ── 2-C: worker emission helpers ─────────────────────────────────────────


@pytest.fixture()
def worker_events(monkeypatch, redis):
    """Reads back every event the worker helpers stored for job-1."""
    from app.engine import tasks

    monkeypatch.setattr(tasks, "_get_sync_redis", lambda: redis)
    return lambda: [json.loads(f["e"]) for _, f in redis.xrange("crimescope:events:job-1")]


def test_evidence_id_is_stable_and_sanitized():
    assert _evidence_id("Witness Report.pdf") == "ev-witness_report.pdf"
    assert _evidence_id("a b.mp4") == _evidence_id("a b.mp4")


def test_publish_activity_emits_contract_shape(worker_events):
    _publish_activity("job-1", "extract", "Decoded scene 143", actor="video")
    assert len(worker_events()) == 1
    ev = worker_events()[0]
    assert ev["event"] == "ACTIVITY"
    assert ev["job_id"] == "job-1"
    assert ev["data"]["actor"] == "video"
    assert ev["data"]["stage"] == "extract"
    assert ev["data"]["text"] == "Decoded scene 143"
    assert ev["data"]["level"] == "info"


def test_publish_activity_truncates_overlong_text(worker_events):
    _publish_activity("job-1", "extract", "y" * 500)
    assert len(worker_events()[0]["data"]["text"]) == 120  # helper truncates before schema


def test_publish_decomp_emits_contract_shape(worker_events):
    _publish_decomp(
        "job-1", "ev-doc", "witness_report.pdf", "text", "active",
        detail="page 11 / 18", progress={"current": 11, "total": 18},
    )
    ev = worker_events()[0]
    assert ev["event"] == "DECOMP_UPDATE"
    data = ev["data"]
    assert data["evidence_id"] == "ev-doc"
    assert data["step"] == "text"
    assert data["state"] == "active"
    assert data["progress"] == {"current": 11, "total": 18}


def test_publish_decomp_rejects_bad_payload_via_schema(worker_events):
    """Empty step must fail schema validation and surface the error."""
    with pytest.raises(ValidationError):
        _publish_decomp("job-1", "ev-doc", "a.pdf", "", "active")
