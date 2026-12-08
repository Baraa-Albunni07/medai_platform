"""The logged-in user: name, role and what they may document.

The frontend uses this to show the user and to hide actions their role may
not use. The permissions come from app.auth, the same table the write
endpoints enforce.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.auth import WRITE_ROLES, CurrentUser
from app.models import Me

router = APIRouter(tags=["meta"])


@router.get("/me", response_model=Me)
async def me(user: CurrentUser) -> Me:
    return Me(
        username=user.username,
        name=user.name,
        roles=sorted(user.roles),
        role_label=user.role_label,
        practitioner_id=user.practitioner_id,
        may_write={area: user.may_write(area) for area in WRITE_ROLES},
    )
