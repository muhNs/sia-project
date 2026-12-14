from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    DECIMAL,
    CheckConstraint,
    Computed,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin
from app.database.models.enums import (
    JournalNumberMode,
    JournalSource,
    JournalStatus,
    JournalType,
)

if TYPE_CHECKING:
    from app.database.models.account import Account
    from app.database.models.user import User


class Journal(TimestampMixin, Base):
    __tablename__ = "journals"
    __table_args__ = (
        Index("uq_journals_single_opening", "opening_marker", unique=True),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nomor_jurnal: Mapped[str] = mapped_column(String(30), unique=True)
    tanggal: Mapped[date] = mapped_column(Date)
    deskripsi: Mapped[str] = mapped_column(Text)
    jenis_jurnal: Mapped[JournalType] = mapped_column(
        Enum(JournalType, name="journal_type", validate_strings=True),
        server_default=JournalType.GENERAL.value,
    )
    status: Mapped[JournalStatus] = mapped_column(
        Enum(JournalStatus, name="journal_status", validate_strings=True),
        server_default=JournalStatus.DRAFT.value,
    )
    sumber: Mapped[JournalSource] = mapped_column(
        Enum(JournalSource, name="journal_source", validate_strings=True),
        server_default=JournalSource.MANUAL.value,
    )
    numbering_mode: Mapped[JournalNumberMode] = mapped_column(
        Enum(JournalNumberMode, name="journal_number_mode", validate_strings=True),
        server_default=JournalNumberMode.MANUAL.value,
    )
    opening_marker: Mapped[int | None] = mapped_column(
        Integer,
        Computed(
            "CASE WHEN jenis_jurnal = 'OPENING' THEN 1 ELSE NULL END",
            persisted=True,
        ),
        nullable=True,
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))

    creator: Mapped[User] = relationship(back_populates="journals")
    details: Mapped[list[JournalDetail]] = relationship(
        back_populates="journal", order_by="JournalDetail.line_no", passive_deletes="all"
    )


POSTED_JOURNAL_FILTER = Journal.status == JournalStatus.POSTED


class JournalDetail(Base):
    __tablename__ = "journal_details"
    __table_args__ = (
        UniqueConstraint("journal_id", "line_no", name="uq_journal_details_journal_id_line_no"),
        CheckConstraint("line_no > 0", name="positive_line_no"),
        CheckConstraint(
            "(debit > 0 AND kredit = 0) OR (debit = 0 AND kredit > 0)",
            name="one_positive_side",
        ),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    journal_id: Mapped[int] = mapped_column(ForeignKey("journals.id", ondelete="RESTRICT"))
    line_no: Mapped[int] = mapped_column(Integer)
    kode_akun: Mapped[str] = mapped_column(
        String(20), ForeignKey("accounts.kode_akun", ondelete="RESTRICT")
    )
    debit: Mapped[Decimal] = mapped_column(DECIMAL(19, 2))
    kredit: Mapped[Decimal] = mapped_column(DECIMAL(19, 2))

    journal: Mapped[Journal] = relationship(back_populates="details")
    account: Mapped[Account] = relationship(back_populates="journal_details")


class JournalCodeSequence(Base):
    __tablename__ = "journal_code_sequences"
    __table_args__ = (
        UniqueConstraint(
            "tanggal_pembuatan",
            "tipe_kode",
            name="uq_journal_code_sequences_date_type",
        ),
        CheckConstraint("`last_value` >= 0", name="nonnegative_last_value"),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tanggal_pembuatan: Mapped[date] = mapped_column(Date)
    tipe_kode: Mapped[str] = mapped_column(String(3))
    last_value: Mapped[int] = mapped_column(Integer, default=0)


class JournalIdempotency(Base):
    __tablename__ = "journal_idempotencies"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "operation",
            "idempotency_key",
            name="uq_journal_idempotencies_user_operation_key",
        ),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    operation: Mapped[str] = mapped_column(String(30))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    payload_hash: Mapped[str] = mapped_column(String(64))
    response_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        server_default="CURRENT_TIMESTAMP"
    )
