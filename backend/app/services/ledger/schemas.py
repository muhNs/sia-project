"""Skema request dan response untuk Buku Besar per akun."""

from datetime import date
from decimal import Decimal

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.database.models.enums import AccountStatus, JournalType, NormalBalance
from app.services.branches.schemas import BranchSummary


def _to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part.capitalize() for part in rest)


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
        extra="forbid",
        str_strip_whitespace=True,
    )


class LedgerQuery(CamelModel):
    branch_id: str | None = Field(default=None, max_length=20)
    account_code: str = Field(min_length=1, max_length=20)
    date_from: date
    date_to: date
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)

    @field_validator("account_code")
    @classmethod
    def validate_account_code(cls, value: str) -> str:
        if value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("Kode akun tidak valid.")
        return value

    @field_validator("date_from", "date_to", mode="before")
    @classmethod
    def validate_date_format(cls, value: object) -> object:
        if isinstance(value, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Tanggal harus berformat YYYY-MM-DD.")
        return value

    @model_validator(mode="after")
    def validate_date_range(self) -> "LedgerQuery":
        if self.date_from > self.date_to:
            raise ValueError("Tanggal mulai harus sebelum atau sama dengan tanggal akhir.")
        return self


class LedgerAccount(CamelModel):
    id: int
    code: str
    name: str
    normal_balance: NormalBalance
    status: AccountStatus


class LedgerPeriod(CamelModel):
    date_from: date
    date_to: date


class LedgerSummary(CamelModel):
    opening_balance: str
    opening_balance_side: NormalBalance | None
    total_debit: str
    total_credit: str
    closing_balance: str
    closing_balance_side: NormalBalance | None


class LedgerEntry(CamelModel):
    id: int
    journal_id: int
    journal_code: str
    journal_type: JournalType
    line_no: int
    transaction_date: date
    description: str
    debit: str
    credit: str
    running_balance: str
    running_balance_side: NormalBalance | None


class LedgerPagination(CamelModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class LedgerResponse(CamelModel):
    branch: BranchSummary
    account: LedgerAccount
    period: LedgerPeriod
    summary: LedgerSummary
    entries: list[LedgerEntry]
    pagination: LedgerPagination


class LedgerExportResponse(CamelModel):
    branch: BranchSummary
    account: LedgerAccount
    period: LedgerPeriod
    summary: LedgerSummary
    entries: list[LedgerEntry]


def amount(value: Decimal) -> str:
    return format(value or Decimal("0"), ".2f")
