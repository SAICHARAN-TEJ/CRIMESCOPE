"""CrimeScope — one's own account: ways to sign in, devices, e-mail address."""

from __future__ import annotations

import base64
import io
import secrets
from typing import Any

import segno
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.exc import IntegrityError

from app.api.auth import CODE_TEXT, _address, _limit_mail, _redeem, _spend, finish
from app.core import mail, onetime, passkeys, sessions, totp
from app.core.config import get_settings
from app.core.crypto import fingerprint, seal, unseal
from app.core.security import (
    bearer_scheme,
    client_ip,
    get_current_user,
    get_recent_user,
    rate_limiter,
    require_known_origin,
)
from app.db import repositories
from app.db.models import User
from app.schemas.events import (
    CodeRequest,
    ConfirmAppRequest,
    EmailRequest,
    NewPasskeyRequest,
    SetupRequest,
    TokenResponse,
)

router = APIRouter(prefix="/account", tags=["Account"], dependencies=[Depends(require_known_origin)])
Me = Depends(get_current_user)
RecentMe = Depends(get_recent_user)
_CODES = 8


async def _user(me: dict[str, Any]) -> User:
    user = await repositories.users.get_by_username(me["sub"])
    if user is None:
        raise HTTPException(401, "Not signed in")
    return user


async def _setting_up(
    ticket: str | None, credentials: HTTPAuthorizationCredentials | None
) -> User:
    """Somebody in their first sign-in, or somebody who signed in a moment ago."""
    if ticket:
        held = await onetime.look("set_up", ticket)
        user = await repositories.users.get_by_username(held["user"]) if held else None
        if user is None:
            raise HTTPException(401, "Start again with your password")
        # A ticket is only for the first second step, never for adding another one.
        if user.totp_secret or await repositories.factors.passkeys(user.id):
            raise HTTPException(401, "Start again with your password")
    else:
        user = await _user(await get_recent_user(await get_current_user(credentials)))
    await rate_limiter.hit(f"setup:{user.id}", 20, 900, fail_closed=True)
    return user


def _tell(user: User, what: str) -> None:
    if user.email:
        mail.send(user.email, "Your sign-in was changed", (
            f"{what} for your account {user.username}.\n\n"
            "If that was not you, change your password now and check your sign-in settings."
        ))


async def _new_codes(user: User) -> list[str]:
    """24 characters of base32 are 120 bits: no list of guesses can reach one."""
    codes = [base64.b32encode(secrets.token_bytes(15)).decode() for _ in range(_CODES)]
    await repositories.factors.new_codes(user.id, [fingerprint(c) for c in codes])
    return ["-".join(c[i:i + 4] for i in range(0, 24, 4)) for c in codes]


async def _added(
    user: User, how: str, what: str, ticket: str | None, request: Request, response: Response
) -> TokenResponse:
    await repositories.activity.record(user.username, "second_step_added", detail=how, ip=client_ip(request))
    _tell(user, what)
    first = not await repositories.factors.codes_left(user.id)
    codes = await _new_codes(user) if first else []
    answer = TokenResponse()
    if ticket:
        await _spend("set_up", ticket)
        answer = await finish(user, "passkey" if how == "passkey" else f"password+{how}", request, response)
    answer.recovery_codes = codes
    return answer


# ── Overview ──────────────────────────────────────────────────────────────


@router.get("")
async def overview(me: dict[str, Any] = Me) -> dict[str, Any]:
    user = await _user(me)
    return {
        "username": user.username, "email": user.email, "app": user.totp_secret is not None,
        "passkeys": [
            {"id": k.id, "name": k.name, "created": k.created_at.date().isoformat()}
            for k in await repositories.factors.passkeys(user.id)
        ],
        "codes_left": await repositories.factors.codes_left(user.id),
        "sessions": [
            {**s, "here": s["id"] == me.get("sid")} for s in await sessions.of(user.username)
        ],
    }


@router.delete("/sessions/{sid}", status_code=204)
async def end_session(sid: str, request: Request, me: dict[str, Any] = Me):
    """Ending is always allowed: it can only make an account safer."""
    if not (len(sid) == 32 and sid.isalnum() and await sessions.end(sid, me["sub"])):
        raise HTTPException(404, "This device is not signed in")
    await repositories.activity.record(me["sub"], "device_signed_out", ip=client_ip(request))


@router.delete("/sessions", status_code=204)
async def end_other_sessions(request: Request, me: dict[str, Any] = Me):
    await sessions.end_all(me["sub"], keep=me.get("sid"))
    await repositories.activity.record(me["sub"], "device_signed_out", detail="all others", ip=client_ip(request))


# ── Authenticator app ─────────────────────────────────────────────────────


@router.post("/app/start")
async def start_app(
    req: SetupRequest, credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
) -> dict[str, str]:
    user = await _setting_up(req.ticket, credentials)
    secret = secrets.token_bytes(20)
    picture = io.BytesIO()
    segno.make(totp.setup_uri(secret, user.username, get_settings().product_name)).save(
        picture, kind="svg", scale=5, border=2, light="#fff"
    )
    held = base64.b64encode(seal(secret, "totp", user.id)).decode()
    return {
        "setup": await onetime.new_ticket("app", {"user": user.id, "secret": held}),
        "secret": totp.as_text(secret),
        "picture": "data:image/svg+xml;base64," + base64.b64encode(picture.getvalue()).decode(),
    }


@router.post("/app/confirm", response_model=TokenResponse)
async def confirm_app(
    req: ConfirmAppRequest, request: Request, response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Saved only after a right code, so nobody locks themselves out with a wrong scan."""
    user = await _setting_up(req.ticket, credentials)
    held = await onetime.look("app", req.setup)
    if held is None or held["user"] != user.id:
        raise HTTPException(401, "Start the setup again")
    sealed = base64.b64decode(held["secret"])
    step = totp.matching_step(unseal(sealed, "totp", user.id) or b"", req.code)
    if step is None:
        raise HTTPException(422, "This code does not match. Check that the clock of your phone is right")
    if await onetime.spend("app", req.setup) is None:
        raise HTTPException(401, "Start the setup again")
    await repositories.users.set_totp(user.id, sealed, step)
    return await _added(user, "app", "An authenticator app was added", req.ticket, request, response)


@router.delete("/app", status_code=204)
async def remove_app(request: Request, me: dict[str, Any] = RecentMe):
    user = await _user(me)
    if not user.totp_secret:
        raise HTTPException(404, "There is no authenticator app")
    await _keep_one(user, passkeys_left=len(await repositories.factors.passkeys(user.id)), app_left=False)
    await repositories.users.set_totp(user.id, None)
    await _removed(user, "app", "An authenticator app was removed", me, request)


async def _keep_one(user: User, passkeys_left: int, app_left: bool) -> None:
    if get_settings().two_step_required and not passkeys_left and not app_left:
        raise HTTPException(409, "Add another way to sign in first")


async def _removed(user: User, how: str, what: str, me: dict[str, Any], request: Request) -> None:
    await sessions.end_all(user.username, keep=me.get("sid"))
    await repositories.activity.record(user.username, "second_step_removed", detail=how, ip=client_ip(request))
    _tell(user, what)


# ── Passkeys ──────────────────────────────────────────────────────────────


@router.post("/passkeys/start")
async def start_passkey(
    req: SetupRequest, credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
) -> dict[str, Any]:
    user = await _setting_up(req.ticket, credentials)
    known = await repositories.factors.passkeys(user.id)
    if len(known) >= 10:
        raise HTTPException(409, "Remove a passkey first")
    options, challenge = passkeys.offer(user.id, user.username, known)
    setup = await onetime.new_ticket("new-passkey", {"user": user.id, "challenge": challenge})
    return {"setup": setup, "options": options}


@router.post("/passkeys", response_model=TokenResponse)
async def add_passkey(
    req: NewPasskeyRequest, request: Request, response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    user = await _setting_up(req.ticket, credentials)
    held = await onetime.spend("new-passkey", req.setup)
    new = passkeys.accept(req.credential, held["challenge"]) if held and held["user"] == user.id else None
    if new is None or not await repositories.factors.add_passkey(user.id, *new, req.name.strip()):
        raise HTTPException(422, "The passkey could not be added. Try again")
    return await _added(user, "passkey", f'The passkey "{req.name}" was added', req.ticket, request, response)


@router.delete("/passkeys/{key_id}", status_code=204)
async def remove_passkey(key_id: str, request: Request, me: dict[str, Any] = RecentMe):
    user = await _user(me)
    known = await repositories.factors.passkeys(user.id)
    if key_id not in {k.id for k in known}:
        raise HTTPException(404, "This passkey is not known here")
    await _keep_one(user, passkeys_left=len(known) - 1, app_left=user.totp_secret is not None)
    await repositories.factors.remove_passkey(user.id, key_id)
    await _removed(user, "passkey", "A passkey was removed", me, request)


@router.post("/recovery-codes")
async def new_recovery_codes(request: Request, me: dict[str, Any] = RecentMe) -> dict[str, list[str]]:
    user = await _user(me)
    codes = await _new_codes(user)
    await repositories.activity.record(user.username, "recovery_codes_made", ip=client_ip(request))
    _tell(user, "New recovery codes were made")
    return {"recovery_codes": codes}


# ── E-mail address ────────────────────────────────────────────────────────


@router.post("/email", status_code=202)
async def change_email(req: EmailRequest, request: Request, me: dict[str, Any] = RecentMe) -> dict[str, str]:
    if not mail.enabled():
        raise HTTPException(403, "This server does not send e-mail")
    email = _address(req.email)
    await _limit_mail(request, email)
    number, code = onetime.new_request()
    if await repositories.users.get_by_email(email):
        mail.send(email, "Your address is in use", (
            "Somebody tried to add this address to another account. There is nothing to do."
        ))
    else:
        mail.send(email, "Your code", CODE_TEXT.format(
            code=code, why=f"Type it in to use this address for the account {me['sub']}."
        ))
    await onetime.save_code(number, code, "email", {"email": email, "user": me["sub"]})
    return {"request": number}


@router.post("/email/verify", status_code=204)
async def verify_email(req: CodeRequest, request: Request, me: dict[str, Any] = RecentMe):
    held = await _redeem(req, "email", request)
    user = await _user(me)
    if held["user"] != user.username:
        raise HTTPException(401, "This code is wrong or no longer valid")
    before = user.email
    try:
        await repositories.users.set_email(user.id, held["email"])
    except IntegrityError as e:
        raise HTTPException(409, "This address cannot be used") from e
    await repositories.activity.record(user.username, "email_changed", ip=client_ip(request))
    if before:
        mail.send(before, "Your e-mail address was changed", (
            f"The account {user.username} now uses another address. "
            "If that was not you, tell your administrator at once."
        ))
