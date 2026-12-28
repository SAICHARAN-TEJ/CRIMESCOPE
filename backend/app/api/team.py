"""Markedline — people, plan and activity log. For administrators."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from app.api.access import log
from app.api.auth import make_person
from app.api.dependencies import rate_limit
from app.core import mail, onetime, sessions
from app.core.licence import ACTIVITY, get_licence, require_feature
from app.core.passwords import NO_PASSWORD
from app.core.security import get_admin_user, get_recent_admin
from app.db import repositories
from app.schemas.events import NewPersonRequest

router = APIRouter(prefix="/team", tags=["Team"], dependencies=[Depends(rate_limit)])
Admin = Depends(get_admin_user)
RecentAdmin = Depends(get_recent_admin)
_ACTIVATION_S = 86400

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


async def _activation(username: str) -> str:
    """Works once, for a day. The administrator never learns the password."""
    return await onetime.new_ticket("activate", {"user": username}, life_s=_ACTIVATION_S)


@router.post("", status_code=201)
async def add_person(
    req: NewPersonRequest, request: Request, me: dict[str, Any] = RecentAdmin
) -> dict[str, str]:
    await make_person(req.username, NO_PASSWORD, is_admin=req.is_admin)
    await log(request, me, "person_added", req.username, "administrator" if req.is_admin else "")
    return {"username": req.username, "code": await _activation(req.username)}


@router.post("/{username}/reset")
async def reset_person(
    username: str, request: Request, me: dict[str, Any] = RecentAdmin
) -> dict[str, str]:
    """For somebody who lost every way to sign in. All of them stop working."""
    if username == me["sub"]:
        raise HTTPException(409, "Another administrator has to do this for you")
    user = await repositories.users.get_by_username(username)
    if user is None:
        raise HTTPException(404, "There is no such person")
    await repositories.users.reset_sign_in(user.id, NO_PASSWORD)
    await sessions.end_all(username)
    await log(request, me, "sign_in_reset", username)
    if user.email:
        mail.send(user.email, "Your sign-in was reset", (
            f"The administrator {me['sub']} reset the sign-in of {username}. "
            "They give you a code to choose a new password."
        ))
    return {"username": username, "code": await _activation(username)}


@router.delete("/{username}", status_code=204)
async def remove_person(username: str, request: Request, me: dict[str, Any] = RecentAdmin):
    """Removes an account at once. Its cases go to the administrator who removes it."""
    if username == me["sub"]:
        raise HTTPException(409, "Another administrator has to remove your account")
    if not await repositories.users.remove(username, heir=me["sub"]):
        raise HTTPException(404, "There is no such person")
    # Afterwards, so nobody can sign in again in between.
    await sessions.end_all(username)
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
async def export_activity(request: Request, me: dict[str, Any] = RecentAdmin):
    """Newest first. shortcut: the newest 100,000 rows, stream it when logs get longer."""
    require_feature(ACTIVITY)
    await log(request, me, "activity_exported")
    out = io.StringIO()
    writer = csv.writer(out)
    columns = ["id", *repositories.activity.FIELDS, "chain", "seal"]
    writer.writerow(columns)
    for row in await repositories.activity.page(_CSV_MAX):
        writer.writerow([_cell(row[c]) for c in columns])
    return Response(
        out.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="activity.csv"'},
    )
