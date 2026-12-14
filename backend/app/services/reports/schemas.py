"""Parameter dan respons laporan Laba Rugi dan Neraca."""

import re
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, PlainSerializer, model_validator
from pydantic.alias_generators import to_camel

from app.database.models.enums import AccountCategory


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
    date_from: ReportDate
    date_to: ReportDate

    @model_validator(mode="after")
    def validate_date_range(self) -> "ProfitLossQuery":
        if self.date_from > self.date_to:
            raise ValueError("Tanggal mulai harus sebelum atau sama dengan tanggal akhir.")
        return self


class BalanceSheetQuery(ReportModel):
    as_of: ReportDate


class ReportGroup(StrEnum):
    ASET_LANCAR = "ASET_LANCAR"
    ASET_TIDAK_LANCAR = "ASET_TIDAK_LANCAR"
    LIABILITAS_JANGKA_PENDEK = "LIABILITAS_JANGKA_PENDEK"
    LIABILITAS_JANGKA_PANJANG = "LIABILITAS_JANGKA_PANJANG"
    MODAL = "MODAL"
    SALDO_LABA = "SALDO_LABA"
    EKUITAS_LAIN = "EKUITAS_LAIN"
    PENJUALAN_BERSIH = "PENJUALAN_BERSIH"
    PENGHASILAN_OPERASIONAL_LAIN = "PENGHASILAN_OPERASIONAL_LAIN"
    PENGHASILAN_LAIN = "PENGHASILAN_LAIN"
    HPP = "HPP"
    BEBAN_OPERASIONAL = "BEBAN_OPERASIONAL"
    BEBAN_KEUANGAN = "BEBAN_KEUANGAN"
    BEBAN_LAIN = "BEBAN_LAIN"
    BEBAN_PAJAK_PENGHASILAN = "BEBAN_PAJAK_PENGHASILAN"
    BELUM_DIPETAKAN = "BELUM_DIPETAKAN"


class ReportAccount(ReportModel):
    account_code: str
    account_name: str
    report_group: ReportGroup
    amount: ReportAmount


class ReportSubtotal(ReportModel):
    category: AccountCategory
    report_group: ReportGroup
    amount: ReportAmount


class ReportResponse(ReportModel):
    entity: str
    currency: Literal["IDR"] = "IDR"
    journal_count: int
    subtotals: list[ReportSubtotal]


class ProfitLossResponse(ReportResponse):
    date_from: date
    date_to: date
    revenue: list[ReportAccount]
    expenses: list[ReportAccount]
    total_revenue: ReportAmount
    total_expenses: ReportAmount
    gross_profit: ReportAmount | None
    operating_profit: ReportAmount | None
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
