"""
CrimeScope — the customer's licence.

A licence is a signed text the customer puts in LICENCE_KEY. It is checked here, on the
customer's server, with the public key in licence.pub. Nothing is sent anywhere.

Without a valid licence the Community plan applies. The analysis itself, security and
access to one's own cases are the same in every plan.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import jwt
from fastapi import HTTPException

from app.core.config import get_settings

logger = logging.getLogger("crimescope.licence")

PUBLIC_KEY_FILE = Path(__file__).with_name("licence.pub")
GRACE = timedelta(days=30)

SHARING, EXPORT, ACTIVITY = "sharing", "export", "activity"
FEATURES = {
    "community": frozenset(),
    "team": frozenset({SHARING, EXPORT}),
    "enterprise": frozenset({SHARING, EXPORT, ACTIVITY}),
}
_NAMES = {
    SHARING: "Sharing cases is part of the Team plan",
    EXPORT: "Word reports are part of the Team plan",
    ACTIVITY: "The activity log is part of the Enterprise plan",
}
COMMUNITY_SEATS = 3


@dataclass(frozen=True)
class Licence:
    plan: str = "community"
    seats: int = COMMUNITY_SEATS
    customer: str = ""
    expires: datetime | None = None
    problem: str = field(default="", compare=False)

    @property
    def state(self) -> str:
        """active, grace (ended, still working) or ended."""
        if self.expires is None or datetime.now(UTC) < self.expires:
            return "active"
        return "grace" if datetime.now(UTC) < self.expires + GRACE else "ended"

    @property
    def features(self) -> frozenset[str]:
        return frozenset() if self.state == "ended" else FEATURES[self.plan]

    @property
    def allowed_seats(self) -> int:
        return COMMUNITY_SEATS if self.state == "ended" else self.seats


@lru_cache(maxsize=4)
def read_licence(key: str) -> Licence:
    if not key:
        return Licence()
    try:
        data = jwt.decode(
            key, PUBLIC_KEY_FILE.read_text(), algorithms=["EdDSA"], audience="crimescope-licence",
            # An ended licence is still read, for its grace period and its name.
            options={"require": ["exp", "aud", "sub"], "verify_exp": False},
        )
        if data["plan"] not in FEATURES:
            raise ValueError("unknown plan")
        return Licence(
            plan=data["plan"], seats=max(1, int(data["seats"])), customer=str(data["sub"]),
            expires=datetime.fromtimestamp(data["exp"], UTC),
        )
    except (jwt.PyJWTError, OSError, KeyError, TypeError, ValueError) as e:
        logger.error("LICENCE_KEY is not valid (%s). The Community plan applies", type(e).__name__)
        return Licence(problem="The licence key is not valid. The Community plan applies")


def get_licence() -> Licence:
    return read_licence(get_settings().licence_key.strip())


def require_feature(name: str) -> None:
    if name not in get_licence().features:
        raise HTTPException(402, _NAMES[name])
