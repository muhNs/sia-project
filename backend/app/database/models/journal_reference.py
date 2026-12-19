from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, JSON, String, Text, text
from sqlalchemy.dialects.mysql import VARCHAR
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin


class JournalReference(TimestampMixin, Base):
    __tablename__ = "journal_references"
    __table_args__ = (
        Index("uq_journal_references_branch_hash", "branch_id", "content_hash", unique=True),
        Index("ix_journal_references_branch_status_id", "branch_id", "status", "id"),
        Index("ix_journal_references_branch_source_date", "branch_id", "source_journal_code", "transaction_date"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE') AND status = UPPER(status)", name="status"),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    branch_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("branches.id", ondelete="RESTRICT"))
    source_journal_code: Mapped[str] = mapped_column(
        String(120).with_variant(VARCHAR(120, collation="utf8mb4_bin"), "mysql")
    )
    transaction_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text)
    lines: Mapped[list[dict[str, str | int]]] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    source_filename: Mapped[str] = mapped_column(String(255))
    source_sheet: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(
        String(8).with_variant(VARCHAR(8, collation="utf8mb4_bin"), "mysql"), server_default=text("'ACTIVE'"),
    )
    created_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="RESTRICT"))
    updated_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="RESTRICT"))
