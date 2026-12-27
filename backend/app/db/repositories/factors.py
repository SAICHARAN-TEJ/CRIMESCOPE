"""CrimeScope — passkeys and recovery codes."""

from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app.db.dlq import WriteFailed
from app.db.models import Passkey, RecoveryCode, User
from app.db.session import SessionLocal


async def passkeys(user_id: str) -> list[Passkey]:
    try:
        async with SessionLocal() as session:
            return list(await session.scalars(
                select(Passkey).where(Passkey.user_id == user_id).order_by(Passkey.created_at)
            ))
    except Exception as e:
        raise WriteFailed("passkey read failed") from e


async def find_passkey(credential_id: str) -> tuple[Passkey, User] | None:
    try:
        async with SessionLocal() as session:
            row = (await session.execute(
                select(Passkey, User).join(User, User.id == Passkey.user_id)
                .where(Passkey.id == credential_id)
            )).first()
            return (row[0], row[1]) if row else None
    except Exception as e:
        raise WriteFailed("passkey read failed") from e


async def add_passkey(user_id: str, credential_id: str, public_key: bytes, count: int, name: str) -> bool:
    """False when this passkey is already known."""
    async with SessionLocal() as session:
        session.add(Passkey(
            id=credential_id, user_id=user_id, public_key=public_key, sign_count=count, name=name
        ))
        try:
            await session.commit()
            return True
        except IntegrityError:
            await session.rollback()
            return False
        except Exception as e:
            await session.rollback()
            raise WriteFailed("passkey not saved") from e


async def _run(statement) -> int:
    async with SessionLocal() as session:
        try:
            result = await session.execute(statement)
            await session.commit()
            return result.rowcount
        except Exception as e:
            await session.rollback()
            raise WriteFailed("sign-in change failed") from e


async def count_use(credential_id: str, count: int) -> None:
    await _run(update(Passkey).where(Passkey.id == credential_id).values(sign_count=count))


async def remove_passkey(user_id: str, credential_id: str) -> bool:
    return await _run(
        delete(Passkey).where(Passkey.id == credential_id, Passkey.user_id == user_id)
    ) == 1


async def new_codes(user_id: str, fingerprints: list[str]) -> None:
    """Replaces all earlier codes."""
    async with SessionLocal() as session:
        try:
            await session.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
            session.add_all(RecoveryCode(user_id=user_id, code=f) for f in fingerprints)
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise WriteFailed("recovery codes not saved") from e


async def use_code(user_id: str, fingerprint: str) -> bool:
    """Deleting is the check, so a code cannot be used twice at the same moment."""
    return await _run(
        delete(RecoveryCode).where(RecoveryCode.user_id == user_id, RecoveryCode.code == fingerprint)
    ) == 1


async def codes_left(user_id: str) -> int:
    try:
        async with SessionLocal() as session:
            return await session.scalar(
                select(func.count()).where(RecoveryCode.user_id == user_id)
            ) or 0
    except Exception as e:
        raise WriteFailed("recovery code read failed") from e
