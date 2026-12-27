"""Plans, people, shared cases, Word reports and the activity log, through the real app."""

from __future__ import annotations

import asyncio
import base64
import io
import json

import pytest
from docx import Document
from sqlalchemy import delete, update

from app.core.licence import get_licence
from app.db import repositories
from app.db.models import Activity
from app.db.session import SessionLocal
from tests.test_api import client, person, register, seed  # noqa: F401  (client is a fixture)

API = "/api/v1"


@pytest.fixture
def admin(client):  # noqa: F811
    r = client.post(f"{API}/auth/token", json={"username": "admin", "password": "crimescope"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def change(statement):
    async with SessionLocal() as session, session.begin():
        await session.execute(statement)


@pytest.fixture(autouse=True)
def empty_log():
    asyncio.run(change(delete(Activity)))


# ── Licence ───────────────────────────────────────────────────────────────


def test_without_a_licence_it_is_the_community_plan(licence):
    licence(key=" ")
    assert (get_licence().plan, get_licence().allowed_seats, get_licence().problem) == ("community", 3, "")


def test_a_changed_licence_is_refused(licence):
    head, body, seal = licence("team", 5).split(".")
    claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    claims.update(plan="enterprise", seats=999)
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    for forged in (f"{head}.{body}.{seal}", f"{head}.{body}.", "nonsense"):
        licence(key=forged)
        assert get_licence().plan == "community"
        assert get_licence().problem


def test_unsigned_and_wrongly_signed_licences_are_refused(licence):
    import jwt

    from app.core import licence as module

    licence()
    claims = {"aud": "crimescope-licence", "sub": "x", "plan": "enterprise", "seats": 9, "exp": 4e9}
    none = jwt.encode(claims, None, algorithm="none")
    # The public key is known to everyone, so it must not work as a shared secret.
    public = module.PUBLIC_KEY_FILE.read_bytes()
    b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
    import hashlib
    import hmac
    start = b64(b'{"alg":"HS256","typ":"JWT"}') + "." + b64(json.dumps(claims).encode())
    shared = start + "." + b64(hmac.new(public, start.encode(), hashlib.sha256).digest())
    for forged in (none, shared):
        licence(key=forged)
        assert get_licence().plan == "community"


def test_an_ended_licence_has_thirty_days_of_grace(licence):
    licence("team", 8, days=-29)
    assert (get_licence().state, get_licence().allowed_seats) == ("grace", 8)
    assert "sharing" in get_licence().features
    licence("team", 8, days=-31)
    assert (get_licence().state, get_licence().allowed_seats) == ("ended", 3)
    assert not get_licence().features


def test_a_full_plan_takes_nobody_new_but_locks_nobody_out(client, licence):  # noqa: F811
    name, _ = register(client)
    licence("team", 1)
    r = client.post(f"{API}/auth/register", json={"username": person(), "password": "correct-horse-battery"})
    assert r.status_code == 402
    r = client.post(f"{API}/auth/token", json={"username": name, "password": "correct-horse-battery"})
    assert r.status_code == 200


# ── People ────────────────────────────────────────────────────────────────


def test_signing_up_never_makes_an_administrator(client):  # noqa: F811
    r = client.post(f"{API}/auth/register", json={
        "username": person(), "password": "correct-horse-battery", "is_admin": True})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/team", headers=headers).status_code == 403


def test_a_removed_person_is_out_at_once_and_the_cases_stay(client, admin):  # noqa: F811
    name, headers = register(client)
    job = asyncio.run(seed(name))
    assert client.delete(f"{API}/team/{name}", headers=headers).status_code == 403
    assert client.delete(f"{API}/team/admin", headers=admin).status_code == 409
    assert client.delete(f"{API}/team/{name}", headers=admin).status_code == 204
    assert client.get(f"{API}/analysis", headers=headers).status_code == 401
    assert client.post(f"{API}/auth/refresh").status_code == 401
    assert client.get(f"{API}/analysis/{job}", headers=admin).json()["mine"] is True
    assert client.delete(f"{API}/team/{name}", headers=admin).status_code == 404


# ── Sharing ───────────────────────────────────────────────────────────────


def test_a_shared_case_can_be_read_but_not_changed(client):  # noqa: F811
    owner, mine = register(client)
    friend, theirs = register(client)
    _, stranger = register(client)
    job = asyncio.run(seed(owner, "partial", entities=[]))
    url = f"{API}/analysis/{job}"
    assert client.get(url, headers=theirs).status_code == 404
    assert client.post(f"{url}/share", headers=theirs, json={"username": friend}).status_code == 404
    assert client.post(f"{url}/share", headers=mine, json={"username": "nobody-here"}).status_code == 404
    assert client.post(f"{url}/share", headers=mine, json={"username": friend}).status_code == 204
    assert client.post(f"{url}/share", headers=mine, json={"username": friend}).status_code == 204

    seen = client.get(url, headers=theirs).json()
    assert (seen["mine"], seen["owner"], seen["shared_with"]) == (False, owner, [])
    assert client.get(url, headers=mine).json()["shared_with"] == [friend]
    assert [c["job_id"] for c in client.get(f"{API}/analysis", headers=theirs).json()["cases"]] == [job]
    assert client.get(f"{url}/evidence", headers=theirs).status_code == 200
    assert client.delete(url, headers=theirs).status_code == 403
    assert client.post(f"{url}/retry", headers=theirs).status_code == 403
    assert client.post(f"{url}/share", headers=theirs, json={"username": "admin"}).status_code == 403
    assert client.get(url, headers=stranger).status_code == 404

    assert client.delete(f"{url}/share/{friend}", headers=mine).status_code == 204
    assert client.get(url, headers=theirs).status_code == 404


def test_sharing_pauses_with_the_plan_but_can_always_be_undone(client, licence):  # noqa: F811
    owner, mine = register(client)
    friend, theirs = register(client)
    job = asyncio.run(seed(owner))
    url = f"{API}/analysis/{job}"
    client.post(f"{url}/share", headers=mine, json={"username": friend})
    licence(key=" ")
    assert client.get(url, headers=theirs).status_code == 404
    assert client.get(f"{API}/analysis", headers=theirs).json()["cases"] == []
    assert client.post(f"{url}/share", headers=mine, json={"username": friend}).status_code == 402
    assert client.delete(f"{url}/share/{friend}", headers=mine).status_code == 204
    assert client.get(url, headers=mine).status_code == 200


# ── Word report ───────────────────────────────────────────────────────────


def test_word_report_marks_only_quotes_that_exist(client, licence):  # noqa: F811
    owner, mine = register(client)
    side = {"quote": "left at nine", "source": "[Source: a.pdf, page 1]"}
    job = asyncio.run(seed(owner, report={
        "summary": "Two accounts\x07 differ.", "timeline": [{"time": "", "event": "Van", "source": "log"}],
        "key_findings": [{"finding": "A", "quote": "real words", "source": "a", "verified": True},
                         {"finding": "B", "quote": "made up", "source": "a", "verified": False}],
        "evidence_gaps": ["Who drove?"], "recommended_actions": []},
        contradictions=[{"topic": "Time", "explanation": "Differs", "first": side, "second": side}],
        evidence=[{"filename": "a.pdf", "sha256": "ab" * 32}, {"filename": "b.exe", "error": "Cannot be read"}]))
    r = client.get(f"{API}/analysis/{job}/report.docx", headers=mine)
    assert r.status_code == 200, r.text
    runs = [run for p in Document(io.BytesIO(r.content)).paragraphs for run in p.runs]
    marked = [run.text for run in runs if run.font.highlight_color]
    assert marked == ["left at nine", "left at nine", "real words"]
    text = " ".join(run.text for run in runs)
    assert "ab" * 32 in text and "Cannot be read" in text and "[Source" not in text
    licence("community", 9)
    assert client.get(f"{API}/analysis/{job}/report.docx", headers=mine).status_code == 402


# ── Activity log ──────────────────────────────────────────────────────────


def test_activity_is_recorded_once_per_visit(client, admin):  # noqa: F811
    owner, mine = register(client)
    job = asyncio.run(seed(owner))
    for _ in range(3):
        client.get(f"{API}/analysis/{job}", headers=mine)
    client.post(f"{API}/auth/token", json={"username": owner, "password": "wrong-password"})
    client.post(f"{API}/auth/token", json={"username": "my-secret-password", "password": "oops"})
    rows = client.get(f"{API}/team/activity", headers=admin).json()["rows"]
    assert [(r["actor"], r["action"]) for r in rows if r["actor"] != "admin"] == [
        ("(unknown)", "sign_in_failed"), (owner, "sign_in_failed"),
        (owner, "case_opened"), (owner, "account_created"),
    ]
    assert client.get(f"{API}/team/activity", headers=mine).status_code == 403


def test_a_changed_or_missing_row_is_noticed():
    async def run():
        for i in range(5):
            await repositories.activity.record("ann", "case_opened", f"case-{i}")
        assert (await repositories.activity.verify())["intact"]
        ids = [r["id"] for r in await repositories.activity.page(10)]
        await change(update(Activity).where(Activity.id == ids[2]).values(actor="bob"))
        broken = await repositories.activity.verify()
        assert (broken["intact"], broken["rows"]) == (False, 2)
        await change(update(Activity).where(Activity.id == ids[2]).values(actor="ann"))
        assert (await repositories.activity.verify())["intact"]
        await change(delete(Activity).where(Activity.id == ids[2]))
        assert not (await repositories.activity.verify())["intact"]
    asyncio.run(run())


def test_the_log_opens_safely_in_a_spreadsheet(client, admin):  # noqa: F811
    asyncio.run(repositories.activity.record("ann", "case_started", "x", "=HYPERLINK(1)"))
    r = client.get(f"{API}/team/activity.csv", headers=admin)
    assert "'=HYPERLINK(1)" in r.text and ",=HYPERLINK" not in r.text


def test_the_activity_log_needs_the_enterprise_plan(client, admin, licence):  # noqa: F811
    licence("team", 9)
    for path in ("activity", "activity/check", "activity.csv"):
        assert client.get(f"{API}/team/{path}", headers=admin).status_code == 402
