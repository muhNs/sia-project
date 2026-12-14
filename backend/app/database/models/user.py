from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Enum, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin
from app.database.models.enums import UserRole

if TYPE_CHECKING:
    from app.database.models.auth_session import AuthSession
    from app.database.models.journal import Journal


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = MYSQL_TABLE_OPTIONS

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nama: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(150), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role", validate_strings=True))
    status: Mapped[bool] = mapped_column(Boolean)

    auth_sessions: Mapped[list[AuthSession]] = relationship(
        back_populates="user", passive_deletes="all"
    )
    journals: Mapped[list[Journal]] = relationship(back_populates="creator", passive_deletes="all")