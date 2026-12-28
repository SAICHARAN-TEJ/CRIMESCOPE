"""
Markedline — the activity log.

Each row carries a SHA-256 seal over its own content and the seal before it, so a row
that is changed or taken out later breaks the chain. Someone who controls the database
could still rebuild the whole chain or cut off its end. An exported copy, or the latest
seal written down elsewhere, shows that too.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import UTC, datetime

from sqlalchemy import select, text

from app.core.config import get_settings
from app.db.dlq import WriteFailed
from app.db.models import Activity
from app.db.session import SessionLocal

_LOCK = 730_115  # any fixed number, with the chain it names one lock
FIELDS = ("at", "actor", "action", "target", "detail", "ip")


def _seal(before: str, row: Activity) -> str:
    content = json.dumps(
        [before, row.chain, *(getattr(row, f) for f in FIELDS)], ensure_ascii=False
    )
    return hashlib.sha256(content.encode()).hexdigest()


async def record(actor: str, action: str, target: str = "", detail: str = "", ip: str = "") -> None:
    """Raises WriteFailed: what cannot be recorded should not look as if it was."""
    row = Activity(
        at=datetime.now(UTC).isoformat(timespec="milliseconds"), chain=random.randrange(get_settings().activity_chains),
        actor=actor[:64], action=action, target=target[:200], detail=detail[:500], ip=ip[:64],
    )
    try:
        async with SessionLocal() as session, session.begin():
            if session.get_bind().dialect.name == "postgresql":
                # Writers of one chain take turns, so it never forks.
                await session.execute(
                    text("SELECT pg_advisory_xact_lock(:n, :chain)"), {"n": _LOCK, "chain": row.chain}
                )
            before = await session.scalar(
                select(Activity.seal).where(Activity.chain == row.chain)
                .order_by(Activity.id.desc()).limit(1)
            )
            row.seal = _seal(before or "", row)
            session.add(row)
    except Exception as e:
        raise WriteFailed(f"activity not recorded: {action}") from e


async def page(limit: int, before_id: int | None = None) -> list[dict]:
    """Newest first."""
    query = select(Activity).order_by(Activity.id.desc()).limit(limit)
    if before_id is not None:
        query = query.where(Activity.id < before_id)
    try:
        async with SessionLocal() as session:
            rows = await session.scalars(query)
            return [
                {"id": r.id, **{f: getattr(r, f) for f in FIELDS}, "chain": r.chain, "seal": r.seal}
                for r in rows
            ]
    except Exception as e:
        raise WriteFailed("activity read failed") from e


async def verify() -> dict:
    """Recomputes every seal. {"rows", "intact", "broken_at"}"""
    latest: dict[int, str] = {}
    rows = 0
    try:
        async with SessionLocal() as session:
            async for row in await session.stream_scalars(
                select(Activity).order_by(Activity.id).execution_options(yield_per=1000)
            ):
                if row.seal != _seal(latest.get(row.chain, ""), row):
                    return {"rows": rows, "intact": False, "broken_at": row.at}
                latest[row.chain], rows = row.seal, rows + 1
    except Exception as e:
        raise WriteFailed("activity read failed") from e
    return {"rows": rows, "intact": True, "broken_at": None}
