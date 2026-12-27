"""CrimeScope — keys and encryption for account data. Every purpose has its own key."""

from __future__ import annotations

import hashlib
import hmac
import os
from functools import lru_cache

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_settings


@lru_cache(maxsize=8)
def _derive(secret: str, purpose: str) -> bytes:
    return HKDF(hashes.SHA256(), 32, salt=None, info=f"crimescope/{purpose}".encode()).derive(
        secret.encode()
    )


def seal(plain: bytes, purpose: str, owner: str) -> bytes:
    """AES-256-GCM. The owner is authenticated, so a sealed value cannot be moved to someone else."""
    nonce = os.urandom(12)
    key = _derive(get_settings().data_key, purpose)
    return nonce + AESGCM(key).encrypt(nonce, plain, owner.encode())


def unseal(sealed: bytes, purpose: str, owner: str) -> bytes | None:
    """None when DATA_KEY changed or the value was tampered with."""
    key = _derive(get_settings().data_key, purpose)
    try:
        return AESGCM(key).decrypt(sealed[:12], sealed[12:], owner.encode())
    except (InvalidTag, ValueError):
        return None


def keyed_hash(value: str, purpose: str) -> str:
    """For short secrets: without the key, trying all six-digit codes reveals nothing."""
    return hmac.new(_derive(get_settings().data_key, purpose), value.encode(), hashlib.sha256).hexdigest()


def fingerprint(token: str) -> str:
    """For secrets of 120 bits and more, where a plain hash is enough."""
    return hashlib.sha256(token.encode()).hexdigest()
