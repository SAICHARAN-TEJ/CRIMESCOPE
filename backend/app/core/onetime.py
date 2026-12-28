"""
Markedline — things that work once: e-mail codes and tickets.

A code is short, for people to type. It belongs to one request, allows five tries and
lasts ten minutes. A ticket is long, for the browser to carry from one step to the next.
"""

from __future__ import annotations

import hmac
import json
import secrets
from typing import Any

from app.core.crypto import fingerprint, keyed_hash
from app.core.sessions import client

CODE_LIFE_S = 600
TRIES = 5

# Counts the try before the answer is known, so parallel guesses cannot exceed the limit.
_TRY = """
local v = redis.call('HMGET', KEYS[1], 'code', 'data')
if not v[1] then return nil end
if redis.call('HINCRBY', KEYS[1], 'tries', 1) > tonumber(ARGV[1]) then
  redis.call('DEL', KEYS[1])
  return nil
end
return v
"""


def _code_key(request: str) -> str:
    return f"crimescope:code:{fingerprint(request)}"


def new_request() -> tuple[str, str]:
    return secrets.token_urlsafe(24), f"{secrets.randbelow(1_000_000):06d}"


async def save_code(request: str, code: str, kind: str, data: dict[str, Any]) -> None:
    key = _code_key(request)
    pipe = client().pipeline()
    pipe.hset(key, mapping={
        "code": keyed_hash(f"{kind}:{request}:{code}", "code"), "tries": 0, "data": json.dumps(data),
    })
    pipe.expire(key, CODE_LIFE_S)
    await pipe.execute()


async def redeem_code(request: str, code: str, kind: str) -> dict[str, Any] | None:
    key = _code_key(request)
    found = await client().eval(_TRY, 1, key, TRIES)
    if not found or not hmac.compare_digest(found[0], keyed_hash(f"{kind}:{request}:{code}", "code")):
        return None
    # Of two equal requests only one gets to delete it.
    return json.loads(found[1]) if await client().delete(key) else None


def _ticket_key(kind: str, token: str) -> str:
    return f"crimescope:ticket:{kind}:{fingerprint(token)}"


async def new_ticket(kind: str, data: dict[str, Any], life_s: int = 600) -> str:
    token = secrets.token_urlsafe(32)
    await client().set(_ticket_key(kind, token), json.dumps(data), ex=life_s)
    return token


async def look(kind: str, token: str) -> dict[str, Any] | None:
    raw = await client().get(_ticket_key(kind, token))
    return json.loads(raw) if raw else None


async def spend(kind: str, token: str) -> dict[str, Any] | None:
    raw = await client().getdel(_ticket_key(kind, token))
    return json.loads(raw) if raw else None
