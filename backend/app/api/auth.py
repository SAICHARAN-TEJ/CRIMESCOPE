"""
CrimeScope — sign in, sign up, sign out, forgotten passwords. See docs/SECURITY.md.

A password alone opens nothing: it earns a ticket for the second step, or for setting one
up. Only _finish starts a session.
"""

from __future__ import annotations

import secrets
from typing import Any

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError

from app.core import mail, onetime, passkeys, sessions, totp
from app.core.config import get_settings
from app.core.crypto import fingerprint, unseal
from app.core.licence import get_licence
from app.core.logger import get_logger
from app.core.passwords import (
    MIN_LENGTH,
    check_choice,
    check_password_async,
    hash_password_async,
    needs_rehash,
)
from app.core.security import (
    client_ip,
    create_access_token,
    get_current_user,
    rate_limiter,
    require_known_origin,
)
from app.db import repositories
from app.db.dlq import WriteFailed
from app.db.models import User
from app.schemas.events import (
    AppCodeRequest,
    ChangePasswordRequest,
    CodeRequest,
    EmailRequest,
    LoginRequest,
    PasskeyRequest,
    RecoveryRequest,
    ResetPasswordRequest,
    SignUpRequest,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["Auth"], dependencies=[Depends(require_known_origin)])
logger = get_logger("crimescope.auth")

COOKIE_PATH = "/api/v1/auth"
DEVICE_COOKIE = "crimescope_device"
_DEVICE_LIFE_S = 180 * 86400
_MAX_FAILURES = 100  # in a row, NIST SP 800-63B-4 section 3.2.2
_WRONG = "The username or password is not correct"
_USED = "This code is wrong or no longer valid"


# ── Cookies and devices ───────────────────────────────────────────────────


def _cookie(response: Response, name: str, value: str, max_age: int) -> None:
    s = get_settings()
    response.set_cookie(
        name, value, max_age=max_age, path=COOKIE_PATH, httponly=True,
        secure=s.is_production or s.cookie_samesite == "none", samesite=s.cookie_samesite,
    )


def _known_device(request: Request, username: str) -> str | None:
    """The id of a browser this person signed in with before."""
    try:
        claims = jwt.decode(
            request.cookies.get(DEVICE_COOKIE, ""), get_settings().jwt_secret,
            algorithms=[get_settings().jwt_algorithm], audience="device",
            options={"require": ["exp", "sub", "aud"]},
        )
    except jwt.PyJWTError:
        return None
    return claims.get("id") if claims["sub"] == username else None


def _device_name(request: Request) -> str:
    return "".join(c for c in request.headers.get("user-agent", "") if c.isprintable())[:200]


# ── Steps of a sign-in ────────────────────────────────────────────────────


def _failures_key(user: User) -> str:
    return f"crimescope:failures:{user.id}"


async def _failed(user: User, request: Request) -> None:
    count = await sessions.client().incr(_failures_key(user))
    await repositories.activity.record(user.username, "sign_in_failed", ip=client_ip(request))
    if count == _MAX_FAILURES and user.email:
        mail.send(user.email, "Sign-in with your password is paused", (
            "There were 100 wrong attempts in a row. Choose a new password with "
            '"Forgot password", or sign in with a passkey.'
        ))


async def _paused(user: User) -> bool:
    return int(await sessions.client().get(_failures_key(user)) or 0) >= _MAX_FAILURES


def access_token(user: User, session: sessions.Session) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token({
            "sub": user.username, "is_admin": bool(user.is_admin),
            "sid": session.id, "at": session.signed_in_at,
        }),
        expires_in=get_settings().jwt_expire_minutes * 60,
    )


async def finish(
    user: User, how: str, request: Request, response: Response, since: int | None = None
) -> TokenResponse:
    """The only place that starts a session."""
    ip, device = client_ip(request), _device_name(request)
    known = _known_device(request, user.username)
    old = request.cookies.get(sessions.SESSION_COOKIE, "").partition(".")[0]
    session = await sessions.start(user.username, how, ip, device, since)
    if old:
        await sessions.end(old, user.username)
    await sessions.client().delete(_failures_key(user))
    _cookie(response, sessions.SESSION_COOKIE, session.cookie, get_settings().session_hours * 3600)
    if not known:
        _cookie(response, DEVICE_COOKIE, jwt.encode(
            {"sub": user.username, "aud": "device", "id": secrets.token_hex(8),
             "exp": session.signed_in_at + _DEVICE_LIFE_S},
            get_settings().jwt_secret, algorithm=get_settings().jwt_algorithm,
        ), _DEVICE_LIFE_S)
        if user.email:
            mail.send(user.email, "New sign-in", (
                f"Somebody signed in to your account {user.username} on a new device.\n\n"
                f"Device: {device or 'unknown'}\nAddress: {ip}\n\n"
                "If that was not you, change your password now. That signs out every device."
            ))
    await repositories.activity.record(user.username, "signed_in", detail=how, ip=ip)
    return access_token(user, session)


async def _after_password(user: User, request: Request, response: Response) -> TokenResponse:
    ways: list[str] = []
    if user.totp_secret:
        ways.append("app")
    if await repositories.factors.passkeys(user.id):
        ways.append("passkey")
    if ways and await repositories.factors.codes_left(user.id):
        ways.append("recovery")
    if ways:
        ticket = await onetime.new_ticket("second", {"user": user.username})
        return TokenResponse(next="second_step", ticket=ticket, ways=ways)
    if get_settings().two_step_required:
        ticket = await onetime.new_ticket("set_up", {"user": user.username}, life_s=900)
        return TokenResponse(next="set_up", ticket=ticket)
    return await finish(user, "password", request, response)


@router.get("/config")
async def auth_config() -> dict[str, Any]:
    s = get_settings()
    return {
        "signup": s.allow_signup and mail.enabled(), "mail": mail.enabled(),
        "two_step_required": s.two_step_required, "passkeys": passkeys.site() is not None,
        "min_password": MIN_LENGTH,
    }


@router.post("/token", response_model=TokenResponse)
async def login(req: LoginRequest, request: Request, response: Response):
    typed, ip = req.username.strip().lower(), client_ip(request)
    email = mail.clean_address(typed)
    user = await (
        repositories.users.get_by_email(email) if email
        else repositories.users.get_by_username(req.username.strip())
    )
    name = user.username if user else typed
    await rate_limiter.hit(f"login:{ip}", 60, 60, fail_closed=True)
    device = _known_device(request, name)
    if device:
        await rate_limiter.hit(f"login:device:{device}", 10, 900, fail_closed=True)
    else:
        # Counted apart from known devices, so a stranger cannot lock the owner out.
        await rate_limiter.hit(f"login:{ip}:{fingerprint(name)}", 10, 900, fail_closed=True)
        await rate_limiter.hit(f"login:any:{fingerprint(name)}", 20, 3600, fail_closed=True)
    right = await check_password_async(req.password, user.password_hash if user else None)
    if user is None:
        # People type passwords into the wrong field, so unknown names are not kept.
        await repositories.activity.record("(unknown)", "sign_in_failed", ip=ip)
        raise HTTPException(401, _WRONG)
    if not right or await _paused(user):
        await _failed(user, request)
        raise HTTPException(401, _WRONG)
    if needs_rehash(user.password_hash):
        try:
            new_hash = await hash_password_async(req.password)
            await repositories.users.update_password_hash(user.id, new_hash)
        except (WriteFailed, HTTPException):
            logger.warning("Password hash upgrade postponed")
    return await _after_password(user, request, response)


async def _second_step(ticket: str) -> User:
    held = await onetime.look("second", ticket)
    user = await repositories.users.get_by_username(held["user"]) if held else None
    if user is None or await _paused(user):
        raise HTTPException(401, "Start again with your password")
    await rate_limiter.hit(f"second:{user.id}", 10, 900, fail_closed=True)
    return user


async def _spend(kind: str, ticket: str) -> None:
    if await onetime.spend(kind, ticket) is None:
        raise HTTPException(401, "Start again with your password")


@router.post("/second-step/app", response_model=TokenResponse)
async def app_code(req: AppCodeRequest, request: Request, response: Response):
    user = await _second_step(req.ticket)
    secret = unseal(user.totp_secret, "totp", user.id) if user.totp_secret else None
    step = totp.matching_step(secret, req.code) if secret else None
    if step is None or not await repositories.users.use_totp_step(user.id, step):
        await _failed(user, request)
        raise HTTPException(401, _USED)
    await _spend("second", req.ticket)
    return await finish(user, "password+app", request, response)


@router.post("/second-step/recovery", response_model=TokenResponse)
async def recovery_code(req: RecoveryRequest, request: Request, response: Response):
    user = await _second_step(req.ticket)
    code = "".join(c for c in req.code.upper() if c.isalnum())
    if not await repositories.factors.use_code(user.id, fingerprint(code)):
        await _failed(user, request)
        raise HTTPException(401, _USED)
    await _spend("second", req.ticket)
    left = await repositories.factors.codes_left(user.id)
    if user.email:
        mail.send(user.email, "A recovery code was used", (
            f"A recovery code opened your account {user.username}. {left} are left.\n\n"
            "If that was not you, change your password now."
        ))
    return await finish(user, "password+recovery", request, response)


@router.post("/passkey/options")
async def passkey_options(request: Request) -> dict[str, Any]:
    await rate_limiter.hit(f"passkey:{client_ip(request)}", 60, 60, fail_closed=True)
    options, challenge = passkeys.ask()
    return {"setup": await onetime.new_ticket("passkey", {"challenge": challenge}), "options": options}


@router.post("/passkey", response_model=TokenResponse)
async def passkey_login(req: PasskeyRequest, request: Request, response: Response):
    """A passkey checks the person too, so it is both factors."""
    await rate_limiter.hit(f"passkey:{client_ip(request)}", 60, 60, fail_closed=True)
    held = await onetime.spend("passkey", req.setup)
    found = await repositories.factors.find_passkey(str(req.credential.get("id", ""))) if held else None
    count = passkeys.check(req.credential, held["challenge"], found[0], found[1].id) if found else None
    if count is None:
        raise HTTPException(401, "This passkey is not known here")
    key, user = found
    await repositories.factors.count_use(key.id, count)
    return await finish(user, "passkey", request, response)


# ── Sessions ──────────────────────────────────────────────────────────────


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request, response: Response,
    session: str | None = Cookie(default=None, alias=sessions.SESSION_COOKIE),
):
    """Swap the session cookie for a new access token, and for a new cookie."""
    if not get_settings().auth_enabled:  # local development only, refused in production
        return TokenResponse(access_token=create_access_token({"sub": "local-user"}), expires_in=900)
    await rate_limiter.hit(f"refresh:{client_ip(request)}", 600, 60)
    try:
        used = await sessions.use(session) if session else None
    except sessions.StolenSession as e:
        logger.warning("An old session cookie came back. The session was ended")
        await repositories.activity.record(e.username, "session_stolen", ip=client_ip(request))
        used = None
    # Read again, so a removed account or changed role applies at once.
    user = await repositories.users.get_by_username(used.username) if used else None
    if user is None:
        raise HTTPException(401, "Not signed in")
    if used.cookie:
        _cookie(response, sessions.SESSION_COOKIE, used.cookie, get_settings().session_hours * 3600)
    return access_token(user, used)


@router.post("/logout", status_code=204)
async def logout(
    response: Response, session: str | None = Cookie(default=None, alias=sessions.SESSION_COOKIE)
):
    if session:
        try:
            used = await sessions.use(session)
            if used:
                await sessions.end(used.id, used.username)
                await repositories.activity.record(used.username, "signed_out")
        except sessions.StolenSession:
            pass  # ended already
    _cookie(response, sessions.SESSION_COOKIE, "", 0)


# ── Sign up: first the address, then a name and password ──────────────────


async def _limit_mail(request: Request, email: str) -> None:
    await rate_limiter.hit(f"mail:{client_ip(request)}", 10, 3600, fail_closed=True)
    await rate_limiter.hit(f"mail:to:{fingerprint(email)}", 3, 3600, fail_closed=True)


def _address(value: str) -> str:
    email = mail.clean_address(value)
    if email is None:
        raise HTTPException(422, "This is not an e-mail address")
    return email


CODE_TEXT = "Your code is {code}. It works for 10 minutes.\n\n{why}\n\nNever tell it to anybody. We do not ask for it."


@router.post("/signup", status_code=202)
async def sign_up(req: EmailRequest, request: Request) -> dict[str, str]:
    """The answer is the same whether or not the address has an account."""
    s = get_settings()
    if not (s.allow_signup and mail.enabled()):
        raise HTTPException(403, "New accounts are created by an administrator")
    email = _address(req.email)
    domains = [d.strip().lower() for d in s.signup_domains.split(",") if d.strip()]
    if domains and email.rpartition("@")[2] not in domains:
        raise HTTPException(422, f"Use an address at {', '.join(domains)}")
    await _limit_mail(request, email)
    number, code = onetime.new_request()
    if await repositories.users.get_by_email(email):
        mail.send(email, "You already have an account", (
            "Somebody tried to sign up with this address. You can sign in, or choose a new "
            'password with "Forgot password". If that was not you, there is nothing to do.'
        ))
    else:
        mail.send(email, "Your code", CODE_TEXT.format(
            code=code, why="Type it in to go on with your new account."
        ))
    await onetime.save_code(number, code, "signup", {"email": email})
    return {"request": number}


async def _redeem(req: CodeRequest, kind: str, request: Request) -> dict[str, Any]:
    await rate_limiter.hit(f"code:{client_ip(request)}", 30, 600, fail_closed=True)
    held = await onetime.redeem_code(req.request, req.code, kind)
    if held is None:
        raise HTTPException(401, _USED)
    return held


@router.post("/signup/verify")
async def sign_up_code(req: CodeRequest, request: Request) -> dict[str, str]:
    held = await _redeem(req, "signup", request)
    return {"ticket": await onetime.new_ticket("signup", held, life_s=1800)}


async def make_person(username: str, password_hash: str, *, is_admin=False, email=None) -> User:
    # shortcut: two requests at the same moment can pass this and exceed the plan by one
    seats = get_licence().allowed_seats
    if await repositories.users.count() >= seats:
        raise HTTPException(402, f"Your plan is for {seats} people")
    try:
        return await repositories.users.create_user(username, password_hash, is_admin, email)
    except IntegrityError as e:
        raise HTTPException(409, "This username is taken") from e


@router.post("/signup/finish", response_model=TokenResponse, status_code=201)
async def finish_sign_up(req: SignUpRequest, request: Request, response: Response):
    await rate_limiter.hit(f"signup:{client_ip(request)}", 30, 3600, fail_closed=True)
    held = await onetime.look("signup", req.ticket)
    if held is None or not get_settings().allow_signup:
        raise HTTPException(401, "Start again with your e-mail address")
    check_choice(req.password, req.username, *held["email"].split("@"))
    user = await make_person(
        req.username, await hash_password_async(req.password), email=held["email"]
    )
    await onetime.spend("signup", req.ticket)
    await repositories.activity.record(user.username, "account_created", ip=client_ip(request))
    return await _after_password(user, request, response)


# ── Passwords ─────────────────────────────────────────────────────────────


async def set_password(user: User, password: str, request: Request) -> None:
    """Everybody who was signed in, on any device, is signed out."""
    await repositories.users.update_password_hash(user.id, await hash_password_async(password))
    await sessions.end_all(user.username)
    await sessions.client().delete(_failures_key(user))
    await repositories.activity.record(user.username, "password_changed", ip=client_ip(request))
    if user.email:
        mail.send(user.email, "Your password was changed", (
            f"The password of {user.username} is new, and every device was signed out.\n\n"
            'If that was not you, choose a new one now with "Forgot password".'
        ))


@router.post("/password/forgot", status_code=202)
async def forgot(req: EmailRequest, request: Request) -> dict[str, str]:
    """The answer is the same whether or not the address has an account."""
    if not mail.enabled():
        raise HTTPException(403, "Ask an administrator for a new code to sign in")
    email = _address(req.email)
    await _limit_mail(request, email)
    number, code = onetime.new_request()
    user = await repositories.users.get_by_email(email)
    if user:
        mail.send(email, "Your code for a new password", CODE_TEXT.format(
            code=code, why="Type it in to choose a new password. If you did not ask for this, ignore it."
        ))
    await onetime.save_code(number, code, "reset", {"user": user.username if user else ""})
    return {"request": number}


@router.post("/password/verify")
async def reset_code(req: CodeRequest, request: Request) -> dict[str, str]:
    held = await _redeem(req, "reset", request)
    return {"ticket": await onetime.new_ticket("reset", held)}


async def _choose_password(kind: str, req: ResetPasswordRequest, request: Request) -> User:
    await rate_limiter.hit(f"reset:{client_ip(request)}", 30, 3600, fail_closed=True)
    held = await onetime.look(kind, req.ticket)
    user = await repositories.users.get_by_username(held["user"]) if held else None
    if user is None:
        raise HTTPException(401, _USED)
    check_choice(req.password, user.username, *(user.email or "").split("@"))
    if await onetime.spend(kind, req.ticket) is None:
        raise HTTPException(401, _USED)
    await set_password(user, req.password, request)
    return user


@router.post("/password/reset", response_model=TokenResponse)
async def reset_password(req: ResetPasswordRequest, request: Request, response: Response):
    """The second step is still needed: a mailbox alone does not open an account."""
    user = await _choose_password("reset", req, request)
    return await _after_password(user, request, response)


@router.post("/activate", response_model=TokenResponse)
async def activate(req: ResetPasswordRequest, request: Request, response: Response):
    """The first password, with the code an administrator handed over."""
    return await _after_password(
        await _choose_password("activate", req, request), request, response
    )


@router.post("/password", response_model=TokenResponse)
async def change_password(
    req: ChangePasswordRequest, request: Request, response: Response,
    me: dict[str, Any] = Depends(get_current_user),
):
    await rate_limiter.hit(f"password:{me['sub']}", 10, 900, fail_closed=True)
    user = await repositories.users.get_by_username(me["sub"])
    if user is None or not await check_password_async(req.current_password, user.password_hash):
        raise HTTPException(400, "The current password is not correct")
    check_choice(req.new_password, user.username, *(user.email or "").split("@"))
    await set_password(user, req.new_password, request)
    # Goes on from the time of the real sign-in: one password is not a full new one.
    return await finish(user, "password changed", request, response, since=me["at"])
