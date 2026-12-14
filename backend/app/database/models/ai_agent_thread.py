"""Model penyimpanan metadata sesi AI Agent."""

from uuid import uuid4

from sqlalchemy import ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin


class AIAgentThread(TimestampMixin, Base):
    __tablename__ = "ai_agent_threads"
    __table_args__ = (
        Index("ix_ai_agent_threads_user_id_updated_at", "user_id", "updated_at"),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(String(150))
    model_key: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), server_default="PROCESSING")
    proposal_version: Mapped[int] = mapped_column(Integer, server_default="0")
    saved_journals: Mapped[dict[str, object] | None] = mapped_column(
        JSON(none_as_null=True)
    )
