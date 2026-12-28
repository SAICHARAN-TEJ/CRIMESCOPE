"""Signing up and in, seen by an attacker. Rules: docs/SECURITY.md, OWASP ASVS 5.0 V6 and V7."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

from app.core import mail, sessions, totp
from app.core.config import get_settings
from app.core.passwords import hash_password
from app.db import repositories
from app.main import app
from tests.conftest import now
from tests.test_api import PASSWORD, client, person, seed  # noqa: F401

API = "/api/v1"
SITE = "http://localhost:3000"
HASH = hash_password(PASSWORD)


@pytest.fixture
def web(client, monkeypatch):  # noqa: F811
    """The real rules: two steps for everybody, and e-mail."""
    s = get_settings()
    monkeypatch.setattr(s, "two_step_required", True)
    monkeypatch.setattr(s, "smtp_host", "mail.test")
    return client


@pytest.fixture(autouse=True)
def inbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send", lambda to, subject, text: sent.append((to, subject, text)))
    return sent


@pytest.fixture
def clock(monkeypatch):
    """Moves the time that authenticator codes use."""
    class Clock:
        ahead = 0
    real = time.time
    monkeypatch.setattr(totp.time, "time", lambda: real() + Clock.ahead)
    return Clock


class Device:
    """A passkey in software: does what a phone or security key does."""

    def __init__(self, origin=SITE, rp="localhost", verified=True):
        self.key, self.id, self.count = ec.generate_private_key(ec.SECP256R1()), hashlib.sha256(str(id(self)).encode()).digest(), 0
        self.origin, self.rp, self.verified, self.user = origin, rp, verified, b""

    def _client_data(self, kind, challenge):
        return json.dumps({"type": kind, "challenge": challenge, "origin": self.origin}).encode()

    def _auth_data(self, extra=b"", flag=0):
        flags = 1 | (4 if self.verified else 0) | flag
        return hashlib.sha256(self.rp.encode()).digest() + bytes([flags]) + self.count.to_bytes(4, "big") + extra

    def create(self, options):
        self.user = base64url_to_bytes(options["user"]["id"])
        n = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        data = self._auth_data(bytes(16) + len(self.id).to_bytes(2, "big") + self.id + cose, flag=64)
        b64 = bytes_to_base64url
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "response": {
            "clientDataJSON": b64(self._client_data("webauthn.create", options["challenge"])),
            "attestationObject": b64(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data}))}}

    def get(self, options):
        self.count += 1
        client_data, data = self._client_data("webauthn.get", options["challenge"]), self._auth_data()
        signature = self.key.sign(data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        b64 = bytes_to_base64url
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "response": {
            "clientDataJSON": b64(client_data), "authenticatorData": b64(data),
            "signature": b64(signature), "userHandle": b64(self.user)}}


def post(web, path, body=None, headers=None, **kw):
    return web.post(API + path, json=body or {}, headers=headers, **kw)


def bearer(answer):
    return {"Authorization": f"Bearer {answer.json()['access_token']}"}


def make(name=None, **more):
    name = name or person()
    now(repositories.users.create_user(name, HASH, **more))
    return name


def app_code(secret, step=0):
    import base64
    raw = base64.b32decode(secret + "=" * (-len(secret) % 8))
    return totp.code_at(raw, int(totp.time.time()) // 30 + step)


def with_app(web, name=None, **more):
    """Somebody with an authenticator app: (name, app secret, recovery codes, headers)."""
    name = make(name, **more)
    ticket = post(web, "/auth/token", {"username": name, "password": PASSWORD}).json()["ticket"]
    setup = post(web, "/account/app/start", {"ticket": ticket}).json()
    r = post(web, "/account/app/confirm", {"ticket": ticket, "setup": setup["setup"], "code": app_code(setup["secret"])})
    assert r.status_code == 200, r.text
    return name, setup["secret"], r.json()["recovery_codes"], bearer(r)


def second(web, name):
    r = post(web, "/auth/token", {"username": name, "password": PASSWORD})
    assert r.json()["next"] == "second_step", r.text
    return r.json()


def code_in(inbox):
    return re.search(r"\b(\d{6})\b", inbox[-1][2])[1]


# ── Sign-up ───────────────────────────────────────────────────────────────


def sign_up(web, inbox, email, name=None, password="four unrelated words here"):
    request = post(web, "/auth/signup", {"email": email}).json()["request"]
    ticket = post(web, "/auth/signup/verify", {"request": request, "code": code_in(inbox)}).json()["ticket"]
    return post(web, "/auth/signup/finish", {"ticket": ticket, "username": name or person(), "password": password})


def test_sign_up_proves_the_address_and_ends_in_a_second_step(web, inbox):
    name = person()
    r = sign_up(web, inbox, f" {name}@Example.COM ", name)
    assert r.status_code == 201 and r.json()["next"] == "set_up" and not r.json()["access_token"]
    assert web.cookies.get(sessions.SESSION_COOKIE) is None
    user = now(repositories.users.get_by_username(name))
    assert (user.email, user.is_admin) == (f"{name}@example.com", False)


def test_sign_up_does_not_tell_who_has_an_account(web, inbox):
    known = person() + "@example.com"
    make(email=known)
    a, b = post(web, "/auth/signup", {"email": known}), post(web, "/auth/signup", {"email": "new" + known})
    assert (a.status_code, a.json().keys()) == (b.status_code, b.json().keys())
    assert "already have an account" in inbox[0][1] and "code" in inbox[1][1]
    # A guessed code for the known address is a code that nobody was sent.
    r = post(web, "/auth/signup/verify", {"request": a.json()["request"], "code": "000000"})
    assert r.status_code == 401
    a, b = post(web, "/auth/password/forgot", {"email": known}), post(web, "/auth/password/forgot", {"email": "x" + known})
    assert (a.status_code, a.json().keys()) == (b.status_code, b.json().keys())
    assert len(inbox) == 3


def test_a_code_allows_five_tries_and_works_once(web, inbox):
    email = person() + "@example.com"
    request = post(web, "/auth/signup", {"email": email}).json()["request"]
    right = code_in(inbox)
    wrong = "000000" if right != "000000" else "111111"
    for _ in range(5):
        assert post(web, "/auth/signup/verify", {"request": request, "code": wrong}).status_code == 401
    assert post(web, "/auth/signup/verify", {"request": request, "code": right}).status_code == 401
    request = post(web, "/auth/signup", {"email": email}).json()["request"]
    right = code_in(inbox)
    assert post(web, "/auth/signup/verify", {"request": request, "code": right}).status_code == 200
    assert post(web, "/auth/signup/verify", {"request": request, "code": right}).status_code == 401


def test_a_code_belongs_to_one_request_and_one_purpose(web, inbox):
    name = make(email=(email := person() + "@example.com"))
    reset = post(web, "/auth/password/forgot", {"email": email}).json()["request"]
    code = code_in(inbox)
    other = post(web, "/auth/password/forgot", {"email": email}).json()["request"]
    assert post(web, "/auth/signup/verify", {"request": reset, "code": code}).status_code == 401
    assert post(web, "/auth/password/verify", {"request": other, "code": code}).status_code == 401
    assert name


def test_a_mailbox_cannot_be_flooded(web, inbox):
    email = person() + "@example.com"
    codes = [post(web, "/auth/signup", {"email": email}).status_code for _ in range(5)]
    assert codes == [202, 202, 202, 429, 429] and len(inbox) == 3


@pytest.mark.parametrize("email", ["a@b", "a b@c.de", "a@b.de\nBcc: x@y.de", "a@b.de,x@y.de", "<a@b.de>", "a@-b.de", "@b.de"])
def test_broken_addresses_are_refused(web, email):
    assert post(web, "/auth/signup", {"email": email}).status_code == 422


def test_sign_up_can_be_off_or_limited_to_a_company(web, monkeypatch):
    monkeypatch.setattr(get_settings(), "signup_domains", "firm.example")
    assert post(web, "/auth/signup", {"email": "a@other.example"}).status_code == 422
    assert post(web, "/auth/signup", {"email": "a@evil-firm.example"}).status_code == 422
    assert post(web, "/auth/signup", {"email": "a@firm.example"}).status_code == 202
    monkeypatch.setattr(get_settings(), "allow_signup", False)
    assert post(web, "/auth/signup", {"email": "a@firm.example"}).status_code == 403


@pytest.mark.parametrize("password", ["short", "passwordpassword", "aaaaaaaaaaaaaaaa", "Markedline123", "1234567890123",
                                      "password1234567", "!!Liverpool2026!!", "2026-dragon-2026"])
def test_weak_and_leaked_passwords_are_refused(web, inbox, password):
    assert sign_up(web, inbox, person() + "@example.com", password=password).status_code == 422


def test_the_name_may_not_be_the_password(web, inbox):
    assert sign_up(web, inbox, "x" + person() + "@example.com", "margarethe99", "margarethe99!").status_code == 422


@pytest.mark.parametrize("name", ["../admin", "a/b", "Ann", "ab", "x" * 33, "ann lee", "", "аdmin"])
def test_unsafe_usernames_are_refused(web, inbox, name):
    request = post(web, "/auth/signup", {"email": person() + "@example.com"}).json()["request"]
    ticket = post(web, "/auth/signup/verify", {"request": request, "code": code_in(inbox)}).json()["ticket"]
    r = post(web, "/auth/signup/finish", {"ticket": ticket, "username": name, "password": PASSWORD, "is_admin": True})
    assert r.status_code == 422


# ── Sign-in ───────────────────────────────────────────────────────────────


def test_a_password_alone_opens_nothing(web):
    name = make()
    r = post(web, "/auth/token", {"username": name, "password": PASSWORD})
    assert r.json()["next"] == "set_up" and not r.json()["access_token"]
    assert "set-cookie" not in r.headers
    # The ticket is not an access token.
    assert web.get(f"{API}/analysis", headers={"Authorization": f"Bearer {r.json()['ticket']}"}).status_code == 401


def test_app_code_works_once_and_not_with_another_ticket(web, clock):
    name, secret, _, _ = with_app(web)
    clock.ahead = 60
    code = app_code(secret)
    assert post(web, "/auth/second-step/app", {"ticket": "x" * 43, "code": code}).status_code == 401
    ticket = second(web, name)["ticket"]
    assert post(web, "/auth/second-step/app", {"ticket": ticket, "code": code}).json()["next"] == "done"
    assert post(web, "/auth/second-step/app", {"ticket": ticket, "code": code}).status_code == 401
    assert post(web, "/auth/second-step/app", {"ticket": second(web, name)["ticket"], "code": code}).status_code == 401
    clock.ahead = 120
    older = app_code(secret, -2)
    assert post(web, "/auth/second-step/app", {"ticket": second(web, name)["ticket"], "code": older}).status_code == 401


def test_app_codes_follow_the_standard():
    secret = b"12345678901234567890"  # RFC 6238, appendix B, last six digits
    for at, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert totp.code_at(secret, at // 30) == code


def test_guessing_app_codes_is_stopped(web, clock):
    name, secret, _, _ = with_app(web)
    clock.ahead = 60
    ticket = second(web, name)["ticket"]
    codes = [post(web, "/auth/second-step/app", {"ticket": ticket, "code": "000000"}).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    assert post(web, "/auth/second-step/app", {"ticket": ticket, "code": app_code(secret)}).status_code == 429


def test_a_recovery_code_works_once(web, inbox):
    name, _, codes, _ = with_app(web, email=person() + "@example.com")
    assert len(set(codes)) == 8
    typed = codes[0].lower().replace("-", " ")
    r = post(web, "/auth/second-step/recovery", {"ticket": second(web, name)["ticket"], "code": typed})
    assert r.json()["next"] == "done" and any("7 are left" in m[2] for m in inbox)
    r = post(web, "/auth/second-step/recovery", {"ticket": second(web, name)["ticket"], "code": codes[0]})
    assert r.status_code == 401


def test_secrets_are_not_readable_in_the_stores(web, redis):
    name, secret, codes, _ = with_app(web)
    user = now(repositories.users.get_by_username(name))
    import base64
    assert base64.b32decode(secret + "=" * (-len(secret) % 8)) not in user.totp_secret
    cookie = web.cookies.get(sessions.SESSION_COOKIE).split(".")[1]
    kept = str([(k, redis.hgetall(k) if redis.type(k) == "hash" else redis.type(k)) for k in redis.keys("*")])
    assert cookie not in kept and codes[0].replace("-", "") not in kept


def test_a_sealed_app_secret_cannot_be_given_to_somebody_else(web):
    a, secret, _, _ = with_app(web)
    b = make()
    ua, ub = (now(repositories.users.get_by_username(n)) for n in (a, b))
    now(repositories.users.set_totp(ub.id, ua.totp_secret))
    r = post(web, "/auth/second-step/app", {"ticket": second(web, b)["ticket"], "code": app_code(secret)})
    assert r.status_code == 401


def test_wrong_name_and_wrong_password_look_the_same(web):
    name = make()
    a = post(web, "/auth/token", {"username": name, "password": "wrong"})
    b = post(web, "/auth/token", {"username": person(), "password": "wrong"})
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (401, a.json())


def test_an_unknown_name_takes_as_long_as_a_known_one(web):
    name = make()

    def median(who):
        times = []
        for _ in range(7):
            start = time.perf_counter()
            post(web, "/auth/token", {"username": who, "password": "wrong"})
            times.append(time.perf_counter() - start)
        return sorted(times)[3]
    known, unknown = median(name), median(person())
    assert 0.5 < known / unknown < 2


def test_strangers_cannot_lock_the_owner_out(web, clock):
    name, secret, _, _ = with_app(web)  # this browser is known now
    stranger = TestClient(app)
    codes = [post(stranger, "/auth/token", {"username": name, "password": "wrong"}).status_code for _ in range(12)]
    assert codes[-1] == 429
    clock.ahead = 60
    r = post(web, "/auth/second-step/app", {"ticket": second(web, name)["ticket"], "code": app_code(secret)})
    assert r.json()["next"] == "done"


def test_a_hundred_failures_pause_the_password_but_not_passkeys(web, inbox, redis):
    name = make(email=(email := person() + "@example.com"))
    user = now(repositories.users.get_by_username(name))
    redis.set(f"crimescope:failures:{user.id}", 99)
    assert post(web, "/auth/token", {"username": name, "password": "wrong"}).status_code == 401
    assert "paused" in inbox[-1][1]
    assert post(web, "/auth/token", {"username": name, "password": PASSWORD}).status_code == 401
    request = post(web, "/auth/password/forgot", {"email": email}).json()["request"]
    ticket = post(web, "/auth/password/verify", {"request": request, "code": code_in(inbox)}).json()["ticket"]
    assert post(web, "/auth/password/reset", {"ticket": ticket, "password": "a completely new phrase"}).status_code == 200
    assert post(web, "/auth/token", {"username": name, "password": "a completely new phrase"}).status_code == 200


# ── Passkeys ──────────────────────────────────────────────────────────────


def with_passkey(web, device=None):
    name, device = make(), device or Device()
    ticket = post(web, "/auth/token", {"username": name, "password": PASSWORD}).json()["ticket"]
    start = post(web, "/account/passkeys/start", {"ticket": ticket}).json()
    r = post(web, "/account/passkeys", {"ticket": ticket, "setup": start["setup"], "credential": device.create(start["options"]), "name": "Phone"})
    return name, device, r


def use(web, device, **change):
    start = post(web, "/auth/passkey/options").json()
    return post(web, "/auth/passkey", {"setup": start["setup"], "credential": {**device.get(start["options"]), **change}})


def test_a_passkey_signs_in_by_itself(web):
    name, device, r = with_passkey(web)
    assert r.json()["next"] == "done" and len(r.json()["recovery_codes"]) == 8
    r = use(web, device)
    assert r.json()["next"] == "done", r.text
    assert web.get(f"{API}/account", headers=bearer(r)).json()["username"] == name


def test_a_passkey_answer_cannot_be_replayed(web):
    _, device, _ = with_passkey(web)
    start = post(web, "/auth/passkey/options").json()
    body = {"setup": start["setup"], "credential": device.get(start["options"])}
    assert post(web, "/auth/passkey", body).status_code == 200
    assert post(web, "/auth/passkey", body).status_code == 401
    # Nor with a fresh challenge.
    body["setup"] = post(web, "/auth/passkey/options").json()["setup"]
    assert post(web, "/auth/passkey", body).status_code == 401


def test_passkeys_from_a_copied_site_or_without_a_check_are_refused(web):
    for bad in (Device(origin="https://localhost.evil.test"), Device(rp="evil.test"), Device(verified=False)):
        assert with_passkey(web, bad)[2].status_code == 422
    _, device, _ = with_passkey(web)
    device.origin = "https://localhost.evil.test"
    assert use(web, device).status_code == 401
    device.origin, device.verified = SITE, False
    assert use(web, device).status_code == 401


def test_a_copied_passkey_and_a_wrong_signature_are_refused(web):
    _, device, _ = with_passkey(web)
    assert use(web, device).status_code == 200
    device.count = 0  # a copy that was made earlier
    assert use(web, device).status_code == 401
    device.count, device.key = 50, ec.generate_private_key(ec.SECP256R1())
    assert use(web, device).status_code == 401


def test_a_passkey_opens_only_its_own_account(web):
    _, device, _ = with_passkey(web)
    device.user = b"someone-else"
    assert use(web, device).status_code == 401


@pytest.mark.parametrize("junk", [{}, {"id": 5}, {"id": "x", "response": None}, {"id": "x" * 5000, "response": {"a": 1}}])
def test_broken_passkey_answers_are_refused(web, junk):
    setup = post(web, "/auth/passkey/options").json()["setup"]
    assert post(web, "/auth/passkey", {"setup": setup, "credential": junk}).status_code == 401


# ── Sessions ──────────────────────────────────────────────────────────────


def test_the_cookie_is_locked_down_and_changes_every_time(web, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    name = make()
    ticket = post(web, "/auth/token", {"username": name, "password": PASSWORD}).json()["ticket"]
    setup = post(web, "/account/app/start", {"ticket": ticket}).json()
    r = post(web, "/account/app/confirm", {"ticket": ticket, "setup": setup["setup"], "code": app_code(setup["secret"])})
    for cookie in r.headers.get_list("set-cookie"):
        low = cookie.lower()
        assert all(w in low for w in ("httponly", "secure", "samesite=lax", "path=/api/v1/auth")), cookie


def test_a_stolen_cookie_ends_the_session_for_both(web, monkeypatch):
    _, _, _, headers = with_app(web)
    stolen = web.cookies.get(sessions.SESSION_COOKIE)
    assert post(web, "/auth/refresh").status_code == 200
    assert web.cookies.get(sessions.SESSION_COOKIE) != stolen
    thief = TestClient(app)
    thief.cookies.set(sessions.SESSION_COOKIE, stolen)
    monkeypatch.setattr(sessions, "_OVERLAP_S", -1)  # later than the overlap for two tabs
    assert post(thief, "/auth/refresh").status_code == 401
    assert post(web, "/auth/refresh").status_code == 401
    assert web.get(f"{API}/analysis", headers=headers).status_code == 401
    rows = now(repositories.activity.page(5))
    assert "session_stolen" in [r["action"] for r in rows]


def test_two_tabs_may_refresh_at_once(web):
    with_app(web)
    cookie = web.cookies.get(sessions.SESSION_COOKIE)
    assert post(web, "/auth/refresh").status_code == 200
    other = TestClient(app)
    other.cookies.set(sessions.SESSION_COOKIE, cookie)
    r = post(other, "/auth/refresh")
    assert r.status_code == 200 and "set-cookie" not in r.headers


def test_signing_out_ends_the_access_token_too(web):
    _, _, _, headers = with_app(web)
    cookie = web.cookies.get(sessions.SESSION_COOKIE)
    assert web.get(f"{API}/analysis", headers=headers).status_code == 200
    assert post(web, "/auth/logout").status_code == 204
    assert web.get(f"{API}/analysis", headers=headers).status_code == 401
    web.cookies.set(sessions.SESSION_COOKIE, cookie, path="/api/v1/auth")
    assert post(web, "/auth/refresh").status_code == 401
    with pytest.raises(WebSocketDisconnect) as closed, web.websocket_connect("/ws/analysis/" + "a" * 32) as ws:
        ws.send_json({"type": "auth", "token": headers["Authorization"][7:]})
        ws.receive_json()
    assert closed.value.code == 4401


def test_sessions_end_after_a_day_even_when_used(web, monkeypatch, redis):
    with_app(web)
    sid = web.cookies.get(sessions.SESSION_COOKIE).split(".")[0]
    assert 0 < redis.ttl(f"crimescope:session:{sid}") <= 3600
    redis.hset(f"crimescope:session:{sid}", "ends", int(time.time()) - 1)
    assert post(web, "/auth/refresh").status_code == 401


def test_only_ten_sessions(web):
    name = make()
    made = [now(sessions.start(name, "passkey", "", "")) for _ in range(12)]
    assert [now(sessions.alive(s.id)) for s in made] == [False] * 2 + [True] * 10


def test_devices_are_listed_and_ended_only_by_their_owner(web):
    name, _, _, headers = with_app(web)
    other = now(sessions.start(name, "passkey", "10.0.0.9", "Phone"))
    _, _, _, stranger = with_app(TestClient(app))
    listed = web.get(f"{API}/account", headers=headers).json()["sessions"]
    assert [(s["device"], s["here"]) for s in listed if s["id"] == other.id] == [("Phone", False)]
    assert web.delete(f"{API}/account/sessions/{other.id}", headers=stranger).status_code == 404
    assert now(sessions.alive(other.id))
    assert web.delete(f"{API}/account/sessions", headers=headers).status_code == 204
    assert not now(sessions.alive(other.id))
    assert web.get(f"{API}/account", headers=headers).status_code == 200


def test_other_sites_cannot_use_the_session(web):
    with_app(web)
    for path in ("/auth/refresh", "/auth/logout", "/auth/token", "/auth/signup"):
        assert post(web, path, headers={"Origin": "https://evil.test"}).status_code == 403


def test_redis_down_means_nobody_gets_in(web, monkeypatch):
    from redis.exceptions import ConnectionError as Down
    name, _, _, headers = with_app(web)

    async def down(*_a, **_k):
        raise Down("secret-host:6379")
    monkeypatch.setattr(sessions, "alive", down)
    r = web.get(f"{API}/analysis", headers=headers)
    assert r.status_code == 503 and "secret-host" not in r.text
    monkeypatch.setattr(sessions, "client", lambda: (_ for _ in ()).throw(Down("secret-host")))
    r = post(web, "/auth/token", {"username": name, "password": PASSWORD})
    assert r.status_code == 503 and "secret-host" not in r.text


# ── Changing how one signs in ─────────────────────────────────────────────


def test_sensitive_changes_need_a_recent_sign_in(web, redis):
    from app.core.security import create_access_token
    name, _, _, headers = with_app(web)
    sid = web.cookies.get(sessions.SESSION_COOKIE).split(".")[0]
    old = {"Authorization": "Bearer " + create_access_token({"sub": name, "sid": sid, "at": int(time.time()) - 601})}
    for method, path in (("DELETE", "/account/app"), ("POST", "/account/recovery-codes"), ("POST", "/account/email"),
                         ("POST", "/account/app/start"), ("POST", "/account/passkeys/start")):
        r = web.request(method, API + path, headers=old, json={"email": "a@example.com"} if "email" in path else {})
        assert (r.status_code, r.json()["detail"]["code"]) == (403, "sign_in_again"), path
    assert web.get(f"{API}/analysis", headers=old).status_code == 200
    assert post(web, "/account/recovery-codes", headers=headers).status_code == 200


def test_the_last_second_step_cannot_be_removed(web):
    _, _, _, headers = with_app(web)
    assert web.delete(f"{API}/account/app", headers=headers).status_code == 409
    device = Device()
    start = post(web, "/account/passkeys/start", headers=headers).json()
    r = post(web, "/account/passkeys", {"setup": start["setup"], "credential": device.create(start["options"])}, headers)
    assert r.status_code == 200 and r.json()["recovery_codes"] == []
    assert web.delete(f"{API}/account/app", headers=headers).status_code == 204
    key = web.get(f"{API}/account", headers=headers).json()["passkeys"][0]["id"]
    assert web.delete(f"{API}/account/passkeys/{key}", headers=headers).status_code == 409


def test_a_setup_ticket_is_useless_once_there_is_a_second_step(web):
    name = make()
    ticket = post(web, "/auth/token", {"username": name, "password": PASSWORD}).json()["ticket"]
    another = post(web, "/auth/token", {"username": name, "password": PASSWORD}).json()["ticket"]
    setup = post(web, "/account/app/start", {"ticket": ticket}).json()
    late = post(web, "/account/app/start", {"ticket": another}).json()
    assert post(web, "/account/app/confirm", {"ticket": ticket, "setup": setup["setup"], "code": app_code(setup["secret"])}).status_code == 200
    # Somebody who knew the password at that moment cannot add their own app afterwards.
    assert post(web, "/account/app/confirm", {"ticket": another, "setup": late["setup"], "code": app_code(late["secret"])}).status_code == 401
    assert post(web, "/account/passkeys/start", {"ticket": another}).status_code == 401


def test_a_new_password_does_not_skip_the_second_step(web, inbox):
    name, _, _, headers = with_app(web, email=(email := person() + "@example.com"))
    request = post(web, "/auth/password/forgot", {"email": email}).json()["request"]
    ticket = post(web, "/auth/password/verify", {"request": request, "code": code_in(inbox)}).json()["ticket"]
    r = post(web, "/auth/password/reset", {"ticket": ticket, "password": "a completely new phrase"})
    assert r.json()["next"] == "second_step" and not r.json()["access_token"]
    assert web.get(f"{API}/analysis", headers=headers).status_code == 401
    assert post(web, "/auth/password/reset", {"ticket": ticket, "password": "yet another new phrase"}).status_code == 401
    assert post(web, "/auth/token", {"username": name, "password": PASSWORD}).status_code == 401


def test_changing_the_password_signs_out_other_devices(web):
    name, _, _, headers = with_app(web)
    other = now(sessions.start(name, "passkey", "", ""))
    r = post(web, "/auth/password", {"current_password": "wrong", "new_password": "a completely new phrase"}, headers)
    assert r.status_code == 400
    r = post(web, "/auth/password", {"current_password": PASSWORD, "new_password": "a completely new phrase"}, headers)
    assert r.status_code == 200 and web.get(f"{API}/analysis", headers=bearer(r)).status_code == 200
    assert not now(sessions.alive(other.id))


def test_a_new_address_is_proven_and_the_old_one_told(web, inbox):
    _, _, _, headers = with_app(web, email=(old := person() + "@example.com"))
    new = person() + "@example.com"
    request = post(web, "/account/email", {"email": new}, headers).json()["request"]
    code = code_in(inbox)
    _, _, _, stranger = with_app(TestClient(app))
    assert post(web, "/account/email/verify", {"request": request, "code": code}, stranger).status_code == 401
    request = post(web, "/account/email", {"email": new}, headers).json()["request"]
    assert post(web, "/account/email/verify", {"request": request, "code": code_in(inbox)}, headers).status_code == 204
    assert inbox[-1][0] == old and web.get(f"{API}/account", headers=headers).json()["email"] == new


# ── Administrators ────────────────────────────────────────────────────────


def test_an_administrator_adds_and_resets_people_without_knowing_a_password(web):
    _, _, _, admin = with_app(web, is_admin=True)
    name = person()
    r = post(web, "/team", {"username": name}, admin)
    assert r.status_code == 201
    code = r.json()["code"]
    assert post(web, "/auth/token", {"username": name, "password": "!"}).status_code == 401
    r = post(web, "/auth/activate", {"ticket": code, "password": "short"})
    assert r.status_code == 422  # and the code still works
    r = post(web, "/auth/activate", {"ticket": code, "password": "a completely new phrase"})
    assert r.json()["next"] == "set_up"
    assert post(web, "/auth/activate", {"ticket": code, "password": "yet another new phrase"}).status_code == 401
    held = now(sessions.start(name, "passkey", "", ""))
    assert post(web, f"/team/{name}/reset", headers=admin).status_code == 200
    assert not now(sessions.alive(held.id))
    assert post(web, "/auth/token", {"username": name, "password": "a completely new phrase"}).status_code == 401


def test_only_administrators_manage_people(web):
    _, _, _, headers = with_app(web)
    for method, path in (("GET", "/team"), ("POST", "/team"), ("POST", "/team/admin/reset"), ("DELETE", "/team/admin")):
        assert web.request(method, API + path, headers=headers, json={"username": person()}).status_code == 403


# ── At the same moment ────────────────────────────────────────────────────


def test_parallel_guesses_do_not_exceed_the_tries(web, inbox):
    from app.core import onetime

    async def run():
        await onetime.save_code("r" * 32, "123456", "signup", {"email": "a"})
        wrong = await asyncio.gather(*(onetime.redeem_code("r" * 32, "000000", "signup") for _ in range(20)))
        right = await onetime.redeem_code("r" * 32, "123456", "signup")
        await onetime.save_code("s" * 32, "123456", "signup", {"email": "a"})
        both = await asyncio.gather(*(onetime.redeem_code("s" * 32, "123456", "signup") for _ in range(5)))
        return wrong, right, sum(b is not None for b in both)
    wrong, right, winners = now(run())
    assert not any(wrong) and right is None and winners == 1


def test_one_app_code_opens_one_of_many_parallel_sign_ins(web):
    name = make()
    user = now(repositories.users.get_by_username(name))

    async def run():
        return await asyncio.gather(*(repositories.users.use_totp_step(user.id, 77) for _ in range(8)))
    assert sum(now(run())) == 1
