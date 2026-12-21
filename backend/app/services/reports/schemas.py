"""Parameter dan respons laporan Laba Rugi dan Neraca."""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, model_validator
from pydantic.alias_generators import to_camel

from app.core.report_groups import ReportGroupValue
from app.database.models.enums import AccountCategory, ReportGroup as ReportGroup
from app.services.branches.schemas import BranchSummary


def _validate_date_format(value: object) -> object:
    if not isinstance(value, date) and (
        not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
    ):
        raise ValueError("Tanggal harus berformat YYYY-MM-DD.")
    return value


def _format_amount(value: Decimal) -> str:
    return format(value.copy_abs() if value.is_zero() else value, ".2f")


ReportDate = Annotated[date, BeforeValidator(_validate_date_format)]
ReportAmount = Annotated[Decimal, PlainSerializer(_format_amount, return_type=str, when_used="json")]


class ReportModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ProfitLossQuery(ReportModel):
    branch_id: str | None = Field(default=None, max_length=20)
    date_from: ReportDate
    date_to: ReportDate

    @model_validator(mode="after")
    def validate_date_range(self) -> "ProfitLossQuery":
        if self.date_from > self.date_to:
            raise ValueError("Tanggal mulai harus sebelum atau sama dengan tanggal akhir.")
        return self


class BalanceSheetQuery(ReportModel):
    branch_id: str | None = Field(default=None, max_length=20)
    as_of: ReportDate


class ReportAccount(ReportModel):
    account_code: str | None = Field(description="Kode akun. Null untuk baris agregat Saldo Akun Nonaktif.")
    account_name: str
    report_group: ReportGroupValue
    amount: ReportAmount


class ReportSubtotal(ReportModel):
    category: AccountCategory
    report_group: ReportGroupValue
    amount: ReportAmount


class ReportResponse(ReportModel):
    entity: str
    branch: BranchSummary
    currency: Literal["IDR"] = "IDR"
    journal_count: int
    subtotals: list[ReportSubtotal] = Field(
        description="Grup yang memiliki saldo akun nonnol. Subtotal dapat bernilai nol jika saldo saling mengimbangi."
    )
    mapping_incomplete: bool
    unmapped_account_count: int


class ProfitLossResponse(ReportResponse):
    date_from: date
    date_to: date
    revenue: list[ReportAccount]
    expenses: list[ReportAccount]
    total_revenue: ReportAmount
    total_expenses: ReportAmount
    gross_profit: ReportAmount | None
    operating_profit: ReportAmount | None
    profit_before_tax: ReportAmount | None
    profit: ReportAmount


class BalanceSheetResponse(ReportResponse):
    as_of: date
    assets: list[ReportAccount]
    liabilities: list[ReportAccount]
    equity: list[ReportAccount]
    total_assets: ReportAmount
    total_liabilities: ReportAmount
    recorded_equity: ReportAmount
    unclosed_earnings: ReportAmount
    total_equity: ReportAmount
    liabilities_and_equity: ReportAmount
    difference: ReportAmount
    is_balanced: bool
