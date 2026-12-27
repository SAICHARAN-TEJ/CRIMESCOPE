"""Accounts, ownership, uploads, limits, progress and case runs, through the real app."""

from __future__ import annotations

import asyncio
import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api import router
from app.core import sessions
from app.core.config import Settings, get_settings, validate_startup_security
from app.core.passwords import hash_password
from app.core.security import create_access_token, origin_allowed
from app.db import repositories
from app.engine import runner
from app.graph.driver import Neo4jDriver
from app.main import app
from app.schemas.events import JobStatus, PipelineResult
from app.storage.minio_client import MinIOClient
from tests.conftest import now

PASSWORD = "correct-horse-battery"


@pytest.fixture
def client(monkeypatch, redis, licence):
    licence()
    async def graph(self, job_id):
        return {"nodes": [{"id": "person-1", "label": "Ann Lee", "type": "Person", "props": {"quote": "ran"}}],
                "edges": []}

    async def nothing(self, *_a, **_k):
        return None
    monkeypatch.setattr(Neo4jDriver, "connect", nothing)
    monkeypatch.setattr(Neo4jDriver, "get_subgraph", graph)
    monkeypatch.setattr(Neo4jDriver, "delete_case", nothing)
    monkeypatch.setattr(MinIOClient, "_ensure_bucket", lambda self, bucket: None)
    monkeypatch.setattr(MinIOClient, "health", lambda self: {"status": "ok"})
    monkeypatch.setattr(MinIOClient, "size", lambda self, key: 42)
    monkeypatch.setattr(get_settings(), "allow_signup", True)
    monkeypatch.setattr(get_settings(), "two_step_required", False)
    monkeypatch.setattr(router, "_health", (0.0, {}))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def queued(monkeypatch):
    from app.engine.tasks import run_analysis, run_scenario
    sent = []
    monkeypatch.setattr(run_analysis, "delay", lambda *a: sent.append(a))
    monkeypatch.setattr(run_scenario, "delay", lambda *a: sent.append(a))
    return sent


def person() -> str:
    return "u" + uuid.uuid4().hex[:12]


_HASH = hash_password(PASSWORD)


def register(client, name=None, **more):
    """A person who is signed in. How people really get there is tested in test_accounts.py."""
    name = name or person()
    now(repositories.users.create_user(name, _HASH, **more))
    return name, sign_in(client, name)


def sign_in(client, name, password=PASSWORD):
    r = client.post("/api/v1/auth/token", json={"username": name, "password": password})
    assert r.status_code == 200 and r.json()["next"] == "done", r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def upload(client, headers, size=42):
    r = client.post("/api/v1/upload/presign", headers=headers,
                    json={"filename": "../a.txt", "content_type": "text/plain", "file_size": size})
    assert r.status_code == 200, r.text
    return {"object_key": r.json()["object_key"], "filename": "a.txt", "content_type": "text/plain"}


def start(client, headers, *files):
    return client.post("/api/v1/analysis/start", headers=headers, json={"files": list(files), "question": "Who?"})


async def seed(user, status="completed", **result):
    job_id = uuid.uuid4().hex
    await repositories.jobs.create(job_id, user, [{"filename": "a.txt", "object_key": "k"}], question="Who?")
    await repositories.jobs.update_status(job_id, status, result_summary=result)
    return job_id


# ── Accounts ──────────────────────────────────────────────────────────────


def test_every_route_needs_sign_in(client):
    # Everything under /auth is a step of signing in, except changing the password.
    steps = {"config", "token", "refresh", "logout", "second-step/app", "second-step/recovery",
             "passkey", "passkey/options", "signup", "signup/verify", "signup/finish", "activate",
             "password/forgot", "password/verify", "password/reset"}
    open_paths = {"/api/v1/healthz", *(f"/api/v1/auth/{s}" for s in steps)}
    # Without a body these ask for a session, with a ticket they belong to a first sign-in.
    needs_body = {"/api/v1/account/app/confirm", "/api/v1/account/passkeys"}
    checked = 0
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        for method in methods:
            if path not in open_paths | needs_body:
                r = client.request(method, path.replace("{job_id}", "x").replace("{scenario_id}", "x"), json={})
                assert r.status_code == 401, (method, path, r.status_code)
                checked += 1
    assert checked >= 30


def test_tokens_with_no_expiry_or_wrong_algorithm_are_refused(client):
    import jwt
    secret = get_settings().jwt_secret
    for bad in (jwt.encode({"sub": "admin"}, secret, "HS256"),
                jwt.encode({"sub": "admin", "exp": 9e9}, "", "none"),
                jwt.encode({"sub": "admin", "exp": 9e9}, "x" * 40, "HS256")):
        assert client.get("/api/v1/analysis", headers={"Authorization": f"Bearer {bad}"}).status_code == 401


def test_production_refuses_unsafe_settings():
    unsafe = Settings(_env_file=None, environment="production", auth_enabled=False, jwt_secret="short",
                      database_url="postgresql+asyncpg://crimescope:crimescope@db/crimescope")
    with pytest.raises(RuntimeError) as e:
        validate_startup_security(unsafe)
    for word in ("JWT_SECRET", "DATA_KEY", "AUTH_ENABLED", "ADMIN_PASSWORD", "MINIO", "NEO4J", "DATABASE_URL"):
        assert word in str(e.value)
    safe = Settings(_env_file=None, environment="production", jwt_secret="s" * 40, data_key="d" * 40, admin_password="p" * 12,
                    minio_secret_key="m" * 12, neo4j_password="n" * 12, database_url="postgresql+asyncpg://a:b@c/d")
    assert validate_startup_security(safe) == []


def test_zero_bytes_are_refused_before_they_reach_the_database(client):
    _, headers = register(client)
    zero = "a" + chr(0)
    for path, body in (("/chat", {"job_id": zero, "message": "hi"}), ("/scenario", {"job_id": "x", "hypothesis": zero}),
                       ("/auth/token", {"username": zero, "password": "x"}), ("/analysis/x/share", {"username": zero})):
        assert client.post("/api/v1" + path, headers=headers, json=body).status_code == 422, path
    assert client.get("/api/v1/analysis/a%00b", headers=headers).status_code == 404
    assert client.get("/api/v1/analysis?limit=5%00", headers=headers).status_code == 404


def test_origins():
    assert origin_allowed(None, "x")
    assert origin_allowed("https://app.test", "app.test:443")
    assert origin_allowed("http://localhost:3000", "api.test")
    assert not origin_allowed("https://app.test.evil.com", "app.test")
    assert not origin_allowed("null", "app.test")


def test_answers_are_not_cached_or_framed(client):
    headers = client.get("/api/v1/auth/config").headers
    assert headers["cache-control"] == "no-store"
    assert headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in headers["content-security-policy"]


# ── Uploads and starting ──────────────────────────────────────────────────


async def test_start_queues_one_case_per_upload(client, queued):
    name, headers = register(client)
    file = upload(client, headers)
    assert file["object_key"].startswith(f"uploads/{name}/") and "a.txt" not in file["object_key"]
    r = start(client, headers, file)
    assert r.status_code == 202
    job = await repositories.jobs.load(r.json()["job_id"])
    assert (job.user_id, job.status, job.source_files[0]["file_size"]) == (name, "queued", 42)
    assert queued == [(job.id, 0)]
    assert start(client, headers, file).status_code == 403  # already used


def test_start_refuses_files_of_others_and_unknown_files(client, queued):
    name, headers = register(client)
    _, other = register(client)
    theirs = upload(client, other)
    assert start(client, headers, theirs).status_code == 403
    assert start(client, headers, {**theirs, "object_key": f"uploads/{name}/made-up"}).status_code == 403
    assert start(client, headers).status_code == 422
    assert queued == []


def test_start_checks_the_file_arrived(client, queued, monkeypatch):
    _, headers = register(client)
    file = upload(client, headers)
    monkeypatch.setattr(MinIOClient, "_ensure_bucket", lambda self, bucket: None)
    monkeypatch.setattr(MinIOClient, "health", lambda self: {"status": "ok"})
    monkeypatch.setattr(MinIOClient, "size", lambda self, key: None)
    assert start(client, headers, file).status_code == 409


def test_file_size_and_count_limits(client, queued, monkeypatch):
    _, headers = register(client)
    r = client.post("/api/v1/upload/presign", headers=headers,
                    json={"filename": "a", "file_size": 201 * 1024 * 1024})
    assert r.status_code == 413
    monkeypatch.setattr(get_settings(), "max_files_per_case", 1)
    assert start(client, headers, upload(client, headers), upload(client, headers)).status_code == 422


def test_running_cases_per_person_are_limited(client, queued):
    _, headers = register(client)
    codes = [start(client, headers, upload(client, headers)).status_code for _ in range(4)]
    assert codes == [202, 202, 202, 429]
    _, other = register(client)
    assert start(client, other, upload(client, other)).status_code == 202


async def test_a_dead_queue_fails_visibly(client, monkeypatch):
    from app.engine.tasks import run_analysis

    def down(*_a):
        raise ConnectionError("redis://secret@host")
    monkeypatch.setattr(run_analysis, "delay", down)
    name, headers = register(client)
    r = start(client, headers, upload(client, headers))
    assert r.status_code == 503 and "secret" not in r.text
    cases = await repositories.jobs.list_for_user(name, 10, 0)
    assert cases[0]["status"] == "failed"


# ── Ownership, history, deletion ──────────────────────────────────────────


async def test_cases_are_private(client, queued):
    owner, _ = register(client)
    _, stranger = register(client)
    job_id = await seed(owner)
    await repositories.scenarios.create("s-" + job_id, job_id, {"hypothesis": "h"})
    for method, path, body in [
        ("GET", f"/analysis/{job_id}", None), ("GET", f"/analysis/{job_id}/evidence", None), ("DELETE", f"/analysis/{job_id}", None),
        ("POST", f"/analysis/{job_id}/retry", None), ("GET", f"/graph/{job_id}", None),
        ("POST", f"/analysis/{job_id}/personas", None), ("GET", f"/scenario/s-{job_id}", None),
        ("POST", "/chat", {"job_id": job_id, "message": "hi"}),
    ]:
        r = client.request(method, "/api/v1" + path, headers=stranger, json=body)
        assert r.status_code == 404, (path, r.status_code)
    assert client.get("/api/v1/analysis", headers=stranger).json() == {"cases": []}
    assert await repositories.jobs.load(job_id)


async def test_case_list_and_detail(client):
    name, headers = register(client)
    job_id = await seed(name, report={"summary": "x"})
    listed = client.get("/api/v1/analysis", headers=headers).json()["cases"]
    assert [(c["job_id"], c["files"]) for c in listed] == [(job_id, ["a.txt"])]
    assert listed[0]["created_at"].endswith("+00:00")
    detail = client.get(f"/api/v1/analysis/{job_id}", headers=headers).json()
    assert detail["result"] == {"report": {"summary": "x"}}
    assert "object_key" not in str(detail)


async def test_delete_removes_files_first_and_keeps_the_case_if_that_fails(client, monkeypatch):
    from app.storage.minio_client import StorageError
    name, headers = register(client)
    job_id = await seed(name)

    def fail(self, keys):
        raise StorageError("down")
    monkeypatch.setattr(MinIOClient, "delete", fail)
    assert client.delete(f"/api/v1/analysis/{job_id}", headers=headers).status_code == 503
    assert await repositories.jobs.load(job_id)
    deleted = []
    monkeypatch.setattr(MinIOClient, "delete", lambda self, keys: deleted.extend(keys))
    assert client.delete(f"/api/v1/analysis/{job_id}", headers=headers).status_code == 204
    assert deleted == ["k"] and await repositories.jobs.load(job_id) is None


async def test_retry_only_when_it_makes_sense(client, queued):
    name, headers = register(client)
    done, partial = await seed(name), await seed(name, "partial")
    assert client.post(f"/api/v1/analysis/{done}/retry", headers=headers).status_code == 409
    assert client.post(f"/api/v1/analysis/{partial}/retry", headers=headers).status_code == 202
    assert queued == [(partial, 1)]
    assert client.post(f"/api/v1/analysis/{partial}/retry", headers=headers).status_code == 409


# ── Questions ─────────────────────────────────────────────────────────────


async def test_chat_uses_the_stored_evidence_and_remembers(client, model):
    name, headers = register(client)
    job_id = await seed(name, entities=[{"id": "person-1", "name": "Ann Lee", "type": "Person"}])
    await repositories.evidence.replace(job_id, ["[Source: a.txt]\nAnn Lee ran."])
    assert client.get(f"/api/v1/analysis/{job_id}/evidence", headers=headers).json() == {
        "sections": [{"source": "a.txt", "text": "Ann Lee ran."}]}
    model.reply = lambda s, u: "Ann Lee ran (a.txt)."
    r = client.post("/api/v1/chat", headers=headers, json={"job_id": job_id, "message": "Who ran?"})
    assert r.json()["message"] == "Ann Lee ran (a.txt)."
    assert "Ann Lee ran." in model.calls[0][1]
    detail = client.get(f"/api/v1/analysis/{job_id}", headers=headers).json()
    assert [m["role"] for m in detail["conversation"]["messages"]] == ["user", "assistant"]
    # A conversation cannot be continued from another case.
    other = await seed(name)
    r = client.post("/api/v1/chat", headers=headers, json={
        "job_id": other, "message": "x", "conversation_id": detail["conversation"]["id"]})
    assert r.status_code == 404


async def test_people_can_be_questioned(client, model):
    name, headers = register(client)
    job_id = await seed(name)
    people = client.post(f"/api/v1/analysis/{job_id}/personas", headers=headers).json()
    assert [(p["name"], p["statements"]) for p in people["personas"]] == [("Ann Lee", ["ran"])]
    model.reply = lambda s, u: "I ran."
    body = {"job_id": job_id, "message": "?", "persona_id": "person-1"}
    assert client.post("/api/v1/chat", headers=headers, json=body).json()["message"] == "I ran."
    assert client.post("/api/v1/chat", headers=headers, json={**body, "persona_id": "x"}).status_code == 404


async def test_a_failed_answer_is_an_error_not_an_empty_reply(client, model):
    from app.engine.llm import LLMError
    name, headers = register(client)
    job_id = await seed(name)
    model.reply = lambda s, u: LLMError("The AI account is out of credit")
    r = client.post("/api/v1/chat", headers=headers, json={"job_id": job_id, "message": "x"})
    assert (r.status_code, r.json()["detail"]) == (503, "The AI account is out of credit")


async def test_what_if_round_trip(client, model, queued):
    name, headers = register(client)
    job_id = await seed(name, entities=[])
    r = client.post("/api/v1/scenario", headers=headers, json={"job_id": job_id, "hypothesis": "Two cars?"})
    assert r.status_code == 202
    scenario_id = r.json()["scenario_id"]
    assert queued == [(scenario_id,)]
    model.reply = lambda s, u: {"verdict": "contradicts", "reasoning": "No."}
    await runner.run_what_if(scenario_id)
    got = client.get(f"/api/v1/scenario/{scenario_id}", headers=headers).json()
    assert got["status"] == "completed"
    assert got["result"]["consensus_verdict"] == "contradicts"


# ── Running ───────────────────────────────────────────────────────────────


@pytest.fixture
def pipeline(monkeypatch):
    runs = []

    async def run(self, job_id, files, question="", attempt=0):
        runs.append((job_id, attempt))
        await asyncio.sleep(0.05)
        return PipelineResult(job_id=job_id, status=JobStatus.COMPLETED)

    async def nothing(self, *_a):
        return None
    monkeypatch.setattr(runner.Supervisor, "run", run)
    monkeypatch.setattr(Neo4jDriver, "delete_case", nothing)
    return runs


async def test_a_case_delivered_twice_runs_once(pipeline, redis):
    job_id = await seed("someone", "queued")
    await asyncio.gather(runner.run_case(job_id, 0), runner.run_case(job_id, 0))
    await runner.run_case(job_id, 0)
    assert pipeline == [(job_id, 0)]
    assert (await repositories.jobs.load(job_id)).status == "completed"
    assert not redis.exists(f"crimescope:running:{job_id}")
    assert "PIPELINE_COMPLETE" in redis.xrevrange(f"crimescope:events:{job_id}")[0][1]["e"]


async def test_an_old_attempt_changes_nothing(pipeline):
    job_id = await seed("someone", "failed")
    await repositories.jobs.retry(job_id)
    await runner.run_case(job_id, 0)
    assert pipeline == []


async def test_a_case_that_kills_workers_is_given_up(pipeline):
    job_id = await seed("someone", "processing")
    from app.core.redis_client import get_redis
    await get_redis().client.set(f"crimescope:starts:{job_id}:0", 3)
    await runner.run_case(job_id, 0)
    job = await repositories.jobs.load(job_id)
    assert (job.status, pipeline) == ("failed", [])


async def test_a_crash_is_saved_without_internal_details(pipeline, monkeypatch):
    async def crash(self, *_a, **_k):
        raise RuntimeError("bolt://secret")
    monkeypatch.setattr(runner.Supervisor, "run", crash)
    job_id = await seed("someone", "queued")
    await runner.run_case(job_id, 0)
    job = await repositories.jobs.load(job_id)
    assert job.status == "failed" and "secret" not in job.error_message


async def test_abandoned_cases_go_back_in_the_queue_once(queued, monkeypatch):
    from app.core.redis_client import get_redis
    lost, alive = await seed("someone", "processing"), await seed("someone", "processing")
    await get_redis().client.set(f"crimescope:running:{alive}", "x")

    async def stalled(_age):
        return [(lost, 0), (alive, 0)]
    monkeypatch.setattr(repositories.jobs, "stalled", stalled)
    assert (await runner.requeue_stalled(), await runner.requeue_stalled()) == (1, 0)
    assert queued == [(lost, 0)]


# ── Live progress ─────────────────────────────────────────────────────────


def events(redis, job_id, *names):
    import json
    return [redis.xadd(f"crimescope:events:{job_id}", {"e": json.dumps({"event": n, "data": {}})}) for n in names]


@contextmanager
def connect(client, job_id, token, after=None):
    with client.websocket_connect(f"/ws/analysis/{job_id}") as session:
        session.send_json({"type": "auth", "token": token, "after": after})
        yield session


def token_for(name):
    session = now(sessions.start(name, "password", "", ""))
    return create_access_token({"sub": name, "sid": session.id, "at": session.signed_in_at})


async def test_late_viewers_get_everything_and_resume_where_they_left(client, redis):
    job_id = await seed("viewer", "processing")
    ids = events(redis, job_id, "JOB_STARTED", "ACTIVITY", "PIPELINE_COMPLETE")
    with connect(client, job_id, token_for("viewer")) as s:
        assert s.receive_json()["event"] == "CONNECTED"
        batch = s.receive_json()
        assert [e["event"] for e in batch["data"]["events"]] == ["JOB_STARTED", "ACTIVITY", "PIPELINE_COMPLETE"]
        assert batch["id"] == ids[-1]
        with pytest.raises(WebSocketDisconnect) as closed:
            s.receive_json()
        assert closed.value.code == 1000
    with connect(client, job_id, token_for("viewer"), after=ids[1]) as s:
        s.receive_json()
        assert [e["event"] for e in s.receive_json()["data"]["events"]] == ["PIPELINE_COMPLETE"]


async def test_finished_case_without_events_still_answers(client):
    job_id = await seed("viewer", "partial")
    with connect(client, job_id, token_for("viewer")) as s:
        s.receive_json()
        assert s.receive_json()["data"] == {"status": "partial"}


@pytest.mark.parametrize("who,code", [("stranger", 4404), (None, 4401)])
async def test_live_progress_is_private(client, redis, who, code):
    job_id = await seed("viewer", "processing")
    events(redis, job_id, "ACTIVITY")
    with connect(client, job_id, token_for(who) if who else "bad") as s:
        with pytest.raises(WebSocketDisconnect) as closed:
            s.receive_json()
        assert closed.value.code == code


def test_other_sites_cannot_open_live_progress(client):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
        "/ws/analysis/x", headers={"Origin": "https://evil.test"}) as s:
        s.receive_json()


def test_health_names_no_details(client):
    r = client.get("/api/v1/healthz")
    assert r.status_code == 503
    assert set(r.json()["services"]) == {"redis", "neo4j", "storage", "database"}
    assert all(isinstance(v, str) and len(v) < 12 for v in r.json()["services"].values())
