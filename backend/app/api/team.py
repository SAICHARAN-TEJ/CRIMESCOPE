"""CrimeScope — people, plan and activity log. For administrators."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from redis.exceptions import RedisError

from app.api.access import log
from app.api.dependencies import rate_limit
from app.core.licence import ACTIVITY, get_licence, require_feature
from app.core.security import get_admin_user, revoke_tokens, sessions
from app.db import repositories

router = APIRouter(prefix="/team", tags=["Team"], dependencies=[Depends(rate_limit)])
Admin = Depends(get_admin_user)

_CSV_MAX = 100_000


@router.get("")
async def team(_: dict[str, Any] = Admin):
    licence = get_licence()
    people = await repositories.users.everyone()
    return {
        "plan": licence.plan if licence.state != "ended" else "community",
        "state": licence.state,
        "customer": licence.customer,
        "expires": licence.expires.date().isoformat() if licence.expires else None,
        "problem": licence.problem,
        "seats": licence.allowed_seats,
        "features": sorted(licence.features),
        "people": people,
    }


@router.delete("/{username}", status_code=204)
async def remove_person(username: str, request: Request, me: dict[str, Any] = Admin):
    """Removes an account at once. Its cases go to the administrator who removes it."""
    if username == me["sub"]:
        raise HTTPException(409, "Another administrator has to remove your account")
    try:
        # First, so a failure further down cannot leave a removed person signed in.
        await revoke_tokens(username)
        await sessions.end_all(username)
    except (RedisError, OSError) as e:
        raise HTTPException(503, "The person could not be removed. Try again shortly") from e
    if not await repositories.users.remove(username, heir=me["sub"]):
        raise HTTPException(404, "There is no such person")
    await log(request, me, "person_removed", username)


@router.get("/activity")
async def activity(
    limit: int = Query(default=100, ge=1, le=500),
    before: int | None = Query(default=None, ge=1),
    _: dict[str, Any] = Admin,
):
    require_feature(ACTIVITY)
    return {"rows": await repositories.activity.page(limit, before)}


@router.get("/activity/check")
async def check_activity(_: dict[str, Any] = Admin):
    """Recomputes every seal."""
    require_feature(ACTIVITY)
    return await repositories.activity.verify()


def _cell(value: Any) -> str:
    # A spreadsheet would run a cell that starts like a formula.
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@router.get("/activity.csv")
async def export_activity(request: Request, me: dict[str, Any] = Admin):
    """Newest first. shortcut: the newest 100,000 rows, stream it when logs get longer."""
    require_feature(ACTIVITY)
    await log(request, me, "activity_exported")
    out = io.StringIO()
    writer = csv.writer(out)
    columns = ["id", *repositories.activity.FIELDS, "seal"]
    writer.writerow(columns)
    for row in await repositories.activity.page(_CSV_MAX):
        writer.writerow([_cell(row[c]) for c in columns])
    return Response(
        out.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="activity.csv"'},
    )
