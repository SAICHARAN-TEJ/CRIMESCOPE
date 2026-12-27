"""CrimeScope — passwords: which are allowed, how they are stored and checked."""

from __future__ import annotations

import asyncio
import gzip
import hashlib
import hmac
import os
import re
import unicodedata
import weakref
from functools import lru_cache
from pathlib import Path

import bcrypt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException

from app.core.config import get_settings

MIN_LENGTH, MAX_LENGTH = 12, 128

# OWASP's first choice. 19 MB for each check.
_hasher = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
_LEGACY_SHA256 = re.compile(r"[0-9a-f]{32}\$[0-9a-f]{64}", re.IGNORECASE)

# Checked when a name does not exist, so both cases take the same time.
_ABSENT_HASH = _hasher.hash(os.urandom(16).hex())
NO_PASSWORD = "!"  # no password opens this account

_SLOTS = min(8, max(2, os.cpu_count() or 2))
_WAIT_S = 5
_slots: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    weakref.WeakKeyDictionary()
)


@lru_cache(maxsize=1)
def _leaked() -> frozenset[str]:
    """Leaked passwords of 12 characters and more, and the 20,000 most common of any length
    without the digits and signs around them. From SecLists (MIT licence)."""
    data = gzip.decompress(Path(__file__).with_name("leaked_passwords.txt.gz").read_bytes())
    return frozenset(data.decode().split("\n"))


def check_choice(password: str, *personal: str) -> None:
    """Length and what attackers try first. No rules about digits or symbols: they do not help."""
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise HTTPException(422, f"Use {MIN_LENGTH} to {MAX_LENGTH} characters")
    plain = password.casefold()
    words = {get_settings().product_name.casefold(), *(p.casefold() for p in personal if len(p) > 2)}
    rest = plain
    for word in words:
        rest = rest.replace(word, "")
    # "password1234567" is on no list, and still among the first that are tried.
    core = plain.strip("0123456789!?.,-_#*+@$ ")
    if plain in _leaked() or core in _leaked() or len(set(plain)) < 5 or len(rest) < MIN_LENGTH // 2:
        raise HTTPException(422, "This password is easy to guess. A few unrelated words work well")


def hash_password(password: str) -> str:
    return _hasher.hash(unicodedata.normalize("NFC", password))


def verify_password(plain: str, hashed: str) -> bool:
    """Argon2id, and what older versions stored: bcrypt and salted SHA-256."""
    try:
        if hashed.startswith("$argon2"):
            return _hasher.verify(hashed, unicodedata.normalize("NFC", plain))
        if hashed.startswith(("$2a$", "$2b$", "$2y$")):
            return bcrypt.checkpw(plain.encode()[:72], hashed.encode())
        if _LEGACY_SHA256.fullmatch(hashed):
            salt, digest = hashed.split("$")
            return hmac.compare_digest(hashlib.sha256(f"{salt}{plain}".encode()).hexdigest(), digest.lower())
    except (VerificationError, InvalidHashError, ValueError):
        pass
    return False


def needs_rehash(hashed: str) -> bool:
    return not hashed.startswith("$argon2") or _hasher.check_needs_rehash(hashed)


async def _slow(work, *args):
    """A few at a time in threads. A flood of sign-ins must not use up the memory."""
    loop = asyncio.get_running_loop()
    slot = _slots.setdefault(loop, asyncio.Semaphore(_SLOTS))
    try:
        await asyncio.wait_for(slot.acquire(), _WAIT_S)
    except TimeoutError as e:
        raise HTTPException(503, "Many people are signing in. Try again shortly", {"Retry-After": "5"}) from e
    try:
        return await asyncio.to_thread(work, *args)
    finally:
        slot.release()


async def hash_password_async(password: str) -> str:
    return await _slow(hash_password, password)


async def check_password_async(plain: str, hashed: str | None) -> bool:
    known = hashed is not None and hashed != NO_PASSWORD
    ok = await _slow(verify_password, plain, hashed if known else _ABSENT_HASH)
    return ok and known
