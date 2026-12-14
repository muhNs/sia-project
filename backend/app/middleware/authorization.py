from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.database.models.enums import UserRole
from app.database.models.user import User
from app.middleware.authentication import authenticate


def require_roles(*roles: UserRole | str) -> Callable[..., User]:
    if not roles:
        raise ValueError("require_roles membutuhkan minimal satu peran.")
    allowed_roles = {
        role.value if isinstance(role, UserRole) else str(role)
        for role in roles
    }

    def authorize(
        user: Annotated[User, Depends(authenticate)],
    ) -> User:
        if user.role.value not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Peran pengguna tidak diizinkan.",
            )
        return user

    return authorize
