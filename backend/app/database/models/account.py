from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, Enum, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.mysql import VARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.report_groups import REPORT_GROUP_CHECK
from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin
from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance

if TYPE_CHECKING:
    from app.database.models.journal import JournalDetail
    from app.database.models.branch import Branch


class Account(TimestampMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        Index("uq_accounts_branch_id_id", "branch_id", "id", unique=True),
        Index("uq_accounts_branch_id_kode_akun", "branch_id", "kode_akun", unique=True),
        CheckConstraint(REPORT_GROUP_CHECK, name="report_group_category"),
        MYSQL_TABLE_OPTIONS,
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    branch_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("branches.id", ondelete="RESTRICT"), index=True
    )
    kode_akun: Mapped[str] = mapped_column(String(20))
    nama_akun: Mapped[str] = mapped_column(String(100))
    kategori_akun: Mapped[AccountCategory] = mapped_column(
        Enum(AccountCategory, name="account_category", validate_strings=True)
    )
    subkategori_akun: Mapped[str | None] = mapped_column(String(100))
    report_group: Mapped[str | None] = mapped_column(
        String(50).with_variant(VARCHAR(50, collation="utf8mb4_bin"), "mysql")
    )
    saldo_normal: Mapped[NormalBalance] = mapped_column(
        Enum(NormalBalance, name="normal_balance", validate_strings=True)
    )
    status: Mapped[AccountStatus] = mapped_column(
        Enum(AccountStatus, name="account_status", validate_strings=True)
    )

    branch: Mapped[Branch] = relationship()
    journal_details: Mapped[list[JournalDetail]] = relationship(viewonly=True)
