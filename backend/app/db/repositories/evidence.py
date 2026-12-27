"""CrimeScope — evidence text repository."""

from __future__ import annotations

from sqlalchemy import delete, select

from app.db.dlq import WriteFailed
from app.db.models import EvidenceChunk
from app.db.session import SessionLocal


async def replace(job_id: str, chunks: list[str]) -> None:
    """Store the evidence text of a case, replacing an earlier attempt's."""
    async with SessionLocal() as session:
        try:
            await session.execute(delete(EvidenceChunk).where(EvidenceChunk.job_id == job_id))
            session.add_all(
                EvidenceChunk(job_id=job_id, position=i, content=c) for i, c in enumerate(chunks)
            )
            await session.commit()
        except Exception as e:
            await session.rollback()
            raise WriteFailed(f"evidence text write failed: {job_id}") from e


async def chunks(job_id: str) -> list[str]:
    try:
        async with SessionLocal() as session:
            rows = await session.scalars(
                select(EvidenceChunk.content)
                .where(EvidenceChunk.job_id == job_id)
                .order_by(EvidenceChunk.position)
            )
            return list(rows)
    except Exception as e:
        raise WriteFailed(f"evidence text read failed: {job_id}") from e
