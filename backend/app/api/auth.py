"""CrimeScope — sign in, sign out, accounts."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.logger import get_logger
from app.core.security import (
    SESSION_COOKIE,
    check_password_async,
    client_ip,
    create_access_token,
    get_admin_user,
    get_current_user,
    hash_password_async,
    needs_rehash,
    rate_limiter,
    require_known_origin,
    sessions,
)
from app.db import repositories
from app.db.dlq import WriteFailed
from app.db.models import User
from app.schemas.events import (
    ChangePasswordRequest,
    LoginRequest,
    NewAccountRequest,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["Auth"])
logger = get_logger("crimescope.auth")


def _token(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token({
            "sub": user.username, "username": user.username, "is_admin": bool(user.is_admin),
        }),
        expires_in=get_settings().jwt_expire_minutes * 60,
    )


async def _start_session(response: Response, user: User) -> TokenResponse:
    s = get_settings()
    try:
        token = await sessions.create(user.username)
    except (RedisError, OSError) as e:
        raise HTTPException(503, "Sign-in is unavailable for a moment. Try again shortly") from e
    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=s.session_days * 86400,
        path="/api/v1/auth",
        httponly=True,
        secure=s.is_production or s.cookie_samesite == "none",
        samesite=s.cookie_samesite,
    )
    return _token(user)


def _check_password_choice(username: str, password: str) -> None:
    if len(password.encode()) > 72:
        raise HTTPException(422, "The password is too long")
    if username.lower() in password.lower() or len(set(password)) < 5:
        raise HTTPException(422, "Choose a password that is harder to guess")


@router.get("/config")
async def auth_config() -> dict[str, bool]:
    return {"signup": get_settings().allow_signup}


@router.post("/token", response_model=TokenResponse, dependencies=[Depends(require_known_origin)])
async def login(req: LoginRequest, request: Request, response: Response):
    username, ip = req.username.strip(), client_ip(request)
    await rate_limiter.hit(f"login:{ip}", 20, 60, fail_closed=True)
    await rate_limiter.hit(f"login:{ip}:{username.lower()}", 10, 900, fail_closed=True)
    user = await repositories.users.get_by_username(username)
    if not await check_password_async(req.password, user.password_hash if user else None):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The username or password is not correct")
    if needs_rehash(user.password_hash):
        try:
            new_hash = await hash_password_async(req.password)
            await repositories.users.update_password_hash(user.id, new_hash)
        except (WriteFailed, ValueError):
            logger.warning("Password hash upgrade postponed")
    return await _start_session(response, user)


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(require_known_origin)])
async def refresh(
    request: Request, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)
):
    """Swap the session cookie for a new access token."""
    if not get_settings().auth_enabled:  # local development only, refused in production
        return TokenResponse(access_token=create_access_token({"sub": "local-user"}), expires_in=900)
    await rate_limiter.hit(f"refresh:{client_ip(request)}", 120, 60)
    try:
        username = await sessions.username(session) if session else None
    except (RedisError, OSError) as e:
        raise HTTPException(503, "Sign-in is unavailable for a moment. Try again shortly") from e
    # Read again, so a removed account or changed role applies at once.
    user = await repositories.users.get_by_username(username) if username else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return _token(user)


@router.post("/logout", status_code=204, dependencies=[Depends(require_known_origin)])
async def logout(
    response: Response, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)
):
    if session:
        try:
            await sessions.end(session)
        except (RedisError, OSError) as e:
            raise HTTPException(503, "Could not sign out. Try again shortly") from e
    s = get_settings()
    response.delete_cookie(
        SESSION_COOKIE, path="/api/v1/auth", httponly=True,
        secure=s.is_production or s.cookie_samesite == "none", samesite=s.cookie_samesite,
    )


async def _create(req: NewAccountRequest) -> User:
    _check_password_choice(req.username, req.password)
    try:
        return await repositories.users.create_user(
            req.username, await hash_password_async(req.password)
        )
    except IntegrityError as e:
        raise HTTPException(409, "This username is taken") from e


@router.post(
    "/register", response_model=TokenResponse, status_code=201,
    dependencies=[Depends(require_known_origin)],
)
async def register(req: NewAccountRequest, request: Request, response: Response):
    if not get_settings().allow_signup:
        raise HTTPException(403, "New accounts are created by an administrator")
    await rate_limiter.hit(f"register:{client_ip(request)}", 10, 3600, fail_closed=True)
    return await _start_session(response, await _create(req))


@router.post("/users", status_code=201)
async def add_user(req: NewAccountRequest, _: dict[str, Any] = Depends(get_admin_user)):
    """An administrator creates an account for someone."""
    user = await _create(req)
    return {"username": user.username}


@router.post(
    "/password", response_model=TokenResponse, dependencies=[Depends(require_known_origin)]
)
async def change_password(
    req: ChangePasswordRequest, response: Response, me: dict[str, Any] = Depends(get_current_user)
):
    """Change the password and sign out everywhere else."""
    username = me["sub"]
    await rate_limiter.hit(f"password:{username}", 10, 900, fail_closed=True)
    user = await repositories.users.get_by_username(username)
    if user is None or not await check_password_async(req.current_password, user.password_hash):
        raise HTTPException(400, "The current password is not correct")
    _check_password_choice(username, req.new_password)
    await repositories.users.update_password_hash(user.id, await hash_password_async(req.new_password))
    try:
        await sessions.end_all(username)
    except (RedisError, OSError) as e:
        raise HTTPException(503, "Password changed, but other devices are still signed in") from e
    return await _start_session(response, user)
