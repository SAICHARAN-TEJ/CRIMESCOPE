"""CrimeScope — passkeys (WebAuthn). The device checks the person, and the site's address."""

from __future__ import annotations

import ipaddress
import json
from typing import Any
from urllib.parse import urlsplit

from fastapi import HTTPException
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.config import get_settings
from app.db.models import Passkey


def site() -> str | None:
    """The host name passkeys belong to: the first address in CORS_ORIGINS. Not an IP address."""
    origins = get_settings().cors_origin_list
    host = urlsplit(origins[0]).hostname if origins else None
    try:
        ipaddress.ip_address(host or "")
    except ValueError:
        return host
    return None


def _site() -> str:
    host = site()
    if host is None:
        raise HTTPException(409, "Passkeys need a site with a name, not a number")
    return host


def _origins() -> list[str]:
    return [o for o in get_settings().cors_origin_list if urlsplit(o).hostname == _site()]


def offer(user_id: str, username: str, known: list[Passkey]) -> tuple[dict[str, Any], str]:
    """Options for a new passkey, and the challenge to keep."""
    options = generate_registration_options(
        rp_id=_site(), rp_name=get_settings().product_name,
        user_id=user_id.encode(), user_name=username,
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(k.id)) for k in known],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
    )
    return json.loads(options_to_json(options)), bytes_to_base64url(options.challenge)


def accept(credential: dict[str, Any], challenge: str) -> tuple[str, bytes, int] | None:
    """(id, public key, count) of a new passkey, or None."""
    try:
        new = verify_registration_response(
            credential=credential, expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=_site(), expected_origin=_origins(), require_user_verification=True,
        )
    except (WebAuthnException, ValueError, KeyError, TypeError):
        return None
    return bytes_to_base64url(new.credential_id), new.credential_public_key, new.sign_count


def ask() -> tuple[dict[str, Any], str]:
    options = generate_authentication_options(
        rp_id=_site(), user_verification=UserVerificationRequirement.REQUIRED
    )
    return json.loads(options_to_json(options)), bytes_to_base64url(options.challenge)


def check(credential: dict[str, Any], challenge: str, key: Passkey, owner_id: str) -> int | None:
    """The new count, or None. A count that does not grow means the passkey was copied."""
    try:
        handle = credential["response"].get("userHandle")
        if handle and base64url_to_bytes(handle) != owner_id.encode():
            return None
        return verify_authentication_response(
            credential=credential, expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=_site(), expected_origin=_origins(),
            credential_public_key=key.public_key, credential_current_sign_count=key.sign_count,
            require_user_verification=True,
        ).new_sign_count
    except (WebAuthnException, ValueError, KeyError, TypeError, AttributeError):
        return None
