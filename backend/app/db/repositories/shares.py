"""CrimeScope — who may open someone else's case."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.dlq import WriteFailed
from app.db.models import CaseShare
from app.db.session import SessionLocal


async def add(job_id: str, username: str) -> None:
    async with SessionLocal() as session:
        session.add(CaseShare(job_id=job_id, username=username))
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()  # already shared
        except Exception as e:
            await session.rollback()
            raise WriteFailed("share failed") from e


async def remove(job_id: str, username: str) -> None:
    async with SessionLocal() as session:
        try:
            await session.execute(
                delete(CaseShare).where(CaseShare.job_id == job_id, CaseShare.username == username)
            )
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise WriteFailed("unshare failed") from e


async def people(job_id: str) -> list[str]:
    try:
        async with SessionLocal() as session:
            return list(await session.scalars(
                select(CaseShare.username).where(CaseShare.job_id == job_id).order_by(CaseShare.username)
            ))
    except Exception as e:
        raise WriteFailed("share read failed") from e
