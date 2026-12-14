from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Enum, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin
from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance

if TYPE_CHECKING:
    from app.database.models.journal import JournalDetail


class Account(TimestampMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = MYSQL_TABLE_OPTIONS

    kode_akun: Mapped[str] = mapped_column(String(20), primary_key=True)
    nama_akun: Mapped[str] = mapped_column(String(100))
    kategori_akun: Mapped[AccountCategory] = mapped_column(
        Enum(AccountCategory, name="account_category", validate_strings=True)
    )
    subkategori_akun: Mapped[str | None] = mapped_column(String(100))
    saldo_normal: Mapped[NormalBalance] = mapped_column(
        Enum(NormalBalance, name="normal_balance", validate_strings=True)
    )
    status: Mapped[AccountStatus] = mapped_column(
        Enum(AccountStatus, name="account_status", validate_strings=True)
    )

    journal_details: Mapped[list[JournalDetail]] = relationship(
        back_populates="account", passive_deletes="all"
    )