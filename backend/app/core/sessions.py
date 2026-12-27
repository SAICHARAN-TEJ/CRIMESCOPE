"""
CrimeScope — sessions.

A signed-in browser holds a short-lived access token in memory and an httpOnly cookie.
The cookie is "<session id>.<secret>". The secret changes each time it is used. When an
old one comes back later, somebody copied it, and the session ends for both.

Everything is in Redis under keys that hold one session each, so this also works on a
Redis cluster.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Any

from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.crypto import fingerprint
from app.core.redis_client import get_redis

SESSION_COOKIE = "crimescope_session"
MAX_PER_PERSON = 10
# Two tabs may use the same cookie at the same moment. That is not theft.
_OVERLAP_S = 30

# Swaps the secret in one step, so two requests cannot both win.
# Returns: nothing (no such session), {"stolen", user} or {"new"|"same", fields...}
_USE = """
local s = redis.call('HMGET', KEYS[1], 'secret', 'before', 'swapped', 'user', 'at', 'how', 'ends')
if not s[1] then return nil end
local now = tonumber(ARGV[3])
if now >= tonumber(s[7]) then redis.call('DEL', KEYS[1]); return nil end
local kind = 'new'
if ARGV[1] == s[1] then
  redis.call('HSET', KEYS[1], 'before', s[1], 'secret', ARGV[2], 'swapped', now, 'seen', now)
elseif ARGV[1] == s[2] and now - tonumber(s[3]) <= tonumber(ARGV[4]) then
  kind = 'same'
else
  redis.call('DEL', KEYS[1])
  return {'stolen', s[4]}
end
redis.call('EXPIRE', KEYS[1], math.min(tonumber(ARGV[5]), tonumber(s[7]) - now))
return {kind, s[4], s[5], s[6]}
"""


class StolenSession(Exception):
    def __init__(self, username: str) -> None:
        self.username = username


@dataclass(frozen=True)
class Session:
    id: str
    username: str
    signed_in_at: int
    how: str  # "passkey", "password+app", "password+recovery", "password"
    cookie: str | None  # None: the browser already has a newer one


def _key(sid: str) -> str:
    return f"crimescope:session:{sid}"


def _list_key(username: str) -> str:
    return f"crimescope:sessions:{username}"


def client():
    redis = get_redis().client
    if redis is None:
        raise RedisError("Redis is not configured")
    return redis


async def start(
    username: str, how: str, ip: str, device: str, since: int | None = None
) -> Session:
    """since: the time of the real sign-in, when an existing session is only replaced."""
    s, now = get_settings(), int(time.time())
    sid, secret = secrets.token_hex(16), secrets.token_urlsafe(32)
    at = since or now
    ends = at + s.session_hours * 3600
    await client().hset(_key(sid), mapping={
        "user": username, "secret": fingerprint(secret), "before": "", "swapped": now,
        "at": at, "seen": now, "ends": ends, "how": how, "ip": ip, "device": device[:200],
    })
    await client().expire(_key(sid), s.session_idle_minutes * 60)
    await client().zadd(_list_key(username), {sid: time.time()})
    await client().expire(_list_key(username), s.session_hours * 3600)
    for old in await client().zrange(_list_key(username), 0, -MAX_PER_PERSON - 1):
        await end(old, username)
    return Session(sid, username, at, how, f"{sid}.{secret}")


async def use(cookie: str) -> Session | None:
    """Check a cookie and swap its secret. Raises StolenSession when an old one comes back."""
    sid, _, secret = cookie.partition(".")
    if len(sid) != 32 or not sid.isalnum() or not secret:
        return None
    fresh = secrets.token_urlsafe(32)
    reply = await client().eval(
        _USE, 1, _key(sid), fingerprint(secret), fingerprint(fresh), int(time.time()),
        _OVERLAP_S, get_settings().session_idle_minutes * 60,
    )
    if not reply:
        return None
    if reply[0] == "stolen":
        await client().zrem(_list_key(reply[1]), sid)
        raise StolenSession(reply[1])
    return Session(
        sid, reply[1], int(reply[2]), reply[3], f"{sid}.{fresh}" if reply[0] == "new" else None
    )


async def alive(sid: str) -> bool:
    return bool(await client().exists(_key(sid)))


async def of(username: str) -> list[dict[str, Any]]:
    """What a person may see about their sessions, newest first."""
    found = []
    for sid in await client().zrevrange(_list_key(username), 0, -1):
        seen, ip, device, how = await client().hmget(_key(sid), "seen", "ip", "device", "how")
        if seen is None:
            await client().zrem(_list_key(username), sid)
        else:
            found.append({"id": sid, "seen": int(seen), "ip": ip, "device": device, "how": how})
    return found


async def end(sid: str, username: str) -> bool:
    """Only a session of this person."""
    if await client().hget(_key(sid), "user") != username:
        await client().zrem(_list_key(username), sid)
        return False
    await client().delete(_key(sid))
    await client().zrem(_list_key(username), sid)
    return True


async def end_all(username: str, keep: str | None = None) -> int:
    ended = 0
    for sid in await client().zrange(_list_key(username), 0, -1):
        if sid != keep:
            ended += await end(sid, username)
    return ended
