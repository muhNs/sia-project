from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Computed, Enum, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin
from app.database.models.enums import UserRole

if TYPE_CHECKING:
    from app.database.models.auth_session import AuthSession
    from app.database.models.branch import Branch
    from app.database.models.journal import Journal


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("uq_users_single_admin", "admin_marker", unique=True),
        CheckConstraint("role <> 'ADMIN' OR status = 1", name="admin_active"),
        CheckConstraint(
            "(role = 'ADMIN' AND branch_id IS NULL) OR (role = 'ACCOUNTANT' AND branch_id IS NOT NULL)",
            name="role_branch",
        ),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nama: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(150), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role", validate_strings=True))
    status: Mapped[bool] = mapped_column(Boolean)
    admin_marker: Mapped[int | None] = mapped_column(
        Integer, Computed("CASE WHEN role = 'ADMIN' THEN 1 ELSE NULL END", persisted=True)
    )
    branch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("branches.id", ondelete="RESTRICT"), index=True
    )

    branch: Mapped[Branch | None] = relationship()
    auth_sessions: Mapped[list[AuthSession]] = relationship(
        back_populates="user", passive_deletes="all"
    )
    journals: Mapped[list[Journal]] = relationship(back_populates="creator", passive_deletes="all")
