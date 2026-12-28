"""Markedline — codes of authenticator apps (RFC 6238: SHA-1, 6 digits, 30 seconds)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import struct
import time
from urllib.parse import quote, urlencode

STEP_S = 30


def code_at(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    at = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[at:at + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def matching_step(secret: bytes, code: str) -> int | None:
    """The time step a code belongs to: the current one, or the one before for slow typists."""
    now = int(time.time()) // STEP_S
    found = None
    for step in (now, now - 1):
        if hmac.compare_digest(code_at(secret, step), code):
            found = step
    return found


def setup_uri(secret: bytes, account: str, issuer: str) -> str:
    query = urlencode({"secret": as_text(secret), "issuer": issuer}, quote_via=quote)
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?{query}"


def as_text(secret: bytes) -> str:
    return base64.b32encode(secret).decode().rstrip("=")
