"""
CrimeScope — User repository (§2, v4.4 L6).

Auth-critical: NO DLQ. Failures raise (WriteFailed, or IntegrityError for
duplicate username) — login must never silently succeed against stale
data, and background replay of a password write would be a security
hazard. L4's login flow consumes get_by_username + verify_password and
persists rehash upgrades via update_password_hash.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app.db.dlq import WriteFailed
from app.db.models import CaseShare, Job, Passkey, RecoveryCode, User
from app.db.session import SessionLocal

logger = logging.getLogger("crimescope.db.users")

KIND = "user"  # registered for completeness; user writes are never DLQ-enqueued


async def get_by_username(username: str) -> User | None:
    """Fetch a user by username. Raises WriteFailed on DB failure —
    auth reads must fail loudly, never degrade to None."""
    try:
        async with SessionLocal() as session:
            res = await session.execute(select(User).where(User.username == username))
            return res.scalars().first()
    except Exception as e:
        logger.warning(f"User lookup failed for '{username}': {e}")
        raise WriteFailed(f"user lookup failed: {username}") from e


async def create_user(
    username: str, password_hash: str, is_admin: bool = False, email: str | None = None
) -> User:
    """Create a user. IntegrityError propagates for duplicate username —
    callers treat already-exists as success (init_db seed idempotency,
    multi-worker bootstrap races). Other failures raise WriteFailed."""
    async with SessionLocal() as session:
        user = User(
            id=uuid.uuid4().hex,
            username=username,
            password_hash=password_hash,
            is_admin=is_admin,
            email=email,
            totp_step=0,
        )
        session.add(user)
        try:
            await session.commit()
            return user
        except IntegrityError:
            await session.rollback()
            raise  # duplicate username — caller decides (seed race)
        except Exception as e:
            await session.rollback()
            logger.warning(f"User create failed for '{username}': {e}")
            raise WriteFailed(f"user create failed: {username}") from e


async def update_password_hash(user_id: str, password_hash: str) -> bool:
    """Persist a rotated/rehashed password (L4 rehash-on-login).
    Returns False when the user no longer exists; raises WriteFailed on
    DB failure — password persistence is never silently retried."""
    async with SessionLocal() as session:
        try:
            res = await session.execute(
                update(User).where(User.id == user_id).values(password_hash=password_hash)
            )
            if res.rowcount == 0:
                return False
            await session.commit()
            return True
        except Exception as e:
            await session.rollback()
            logger.warning(f"Password update failed for user {user_id}: {e}")
            raise WriteFailed(f"password update failed: {user_id}") from e


async def everyone() -> list[dict]:
    try:
        async with SessionLocal() as session:
            rows = await session.execute(
                select(
                    User.username, User.is_admin, func.count(Job.id).label("cases"),
                    (User.totp_secret.is_not(None) | User.id.in_(select(Passkey.user_id))).label("safe"),
                )
                .outerjoin(Job, Job.user_id == User.username)
                .group_by(User.id)
                .order_by(User.username)
            )
            return [{"username": r.username, "is_admin": r.is_admin, "cases": r.cases, "two_step": bool(r.safe)} for r in rows]
    except Exception as e:
        raise WriteFailed("people read failed") from e


async def count() -> int:
    try:
        async with SessionLocal() as session:
            return await session.scalar(select(func.count()).select_from(User)) or 0
    except Exception as e:
        raise WriteFailed("people count failed") from e


async def remove(username: str, heir: str) -> bool:
    """Delete an account. Its cases go to heir: evidence must not vanish with a person."""
    async with SessionLocal() as session:
        try:
            user_id = await session.scalar(select(User.id).where(User.username == username))
            if user_id is None:
                return False
            for table in (Passkey, RecoveryCode):
                await session.execute(delete(table).where(table.user_id == user_id))
            await session.execute(delete(User).where(User.id == user_id))
            await session.execute(delete(CaseShare).where(CaseShare.username == username))
            await session.execute(update(Job).where(Job.user_id == username).values(user_id=heir))
            await session.commit()
            return True
        except Exception as e:
            await session.rollback()
            raise WriteFailed("account removal failed") from e


async def get_by_email(email: str) -> User | None:
    try:
        async with SessionLocal() as session:
            return await session.scalar(select(User).where(User.email == email))
    except Exception as e:
        raise WriteFailed("user lookup failed") from e


async def _change(user_id: str, *conditions, **values) -> bool:
    """IntegrityError passes through: the address belongs to somebody else."""
    async with SessionLocal() as session:
        try:
            result = await session.execute(
                update(User).where(User.id == user_id, *conditions).values(**values)
            )
            await session.commit()
            return result.rowcount == 1
        except IntegrityError:
            await session.rollback()
            raise
        except Exception as e:
            await session.rollback()
            raise WriteFailed("account change failed") from e


async def set_email(user_id: str, email: str) -> bool:
    return await _change(user_id, email=email)


async def set_totp(user_id: str, sealed: bytes | None, step: int = 0) -> bool:
    return await _change(user_id, totp_secret=sealed, totp_step=step)


async def use_totp_step(user_id: str, step: int) -> bool:
    """True once for each step. The comparison and the write are one statement."""
    return await _change(user_id, User.totp_step < step, totp_step=step)


async def reset_sign_in(user_id: str, password_hash: str) -> None:
    """No password, app, passkey or recovery code works any more."""
    async with SessionLocal() as session:
        try:
            for table in (Passkey, RecoveryCode):
                await session.execute(delete(table).where(table.user_id == user_id))
            await session.execute(update(User).where(User.id == user_id).values(
                password_hash=password_hash, totp_secret=None, totp_step=0
            ))
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise WriteFailed("sign-in reset failed") from e
