"""Skema request dan response untuk layanan Saldo Awal."""
from datetime import date
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database.models.enums import JournalStatus, JournalType


_DECIMAL_PATTERN = re.compile(r"^(?:0|[1-9]\d{0,16})(?:\.\d{1,2})?$")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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


class OpeningBalanceLineInput(CamelModel):
    account_code: str = Field(min_length=1, max_length=20)
    debit: str
    credit: str

    @field_validator("debit", "credit")
    @classmethod
    def validate_amount(cls, value: str) -> str:
        if not _DECIMAL_PATTERN.fullmatch(value):
            raise ValueError(
                "Nominal harus string desimal nonnegatif, maksimal 17 digit bulat dan 2 desimal."
            )
        try:
            amount = Decimal(value)
        except InvalidOperation as exc:
            raise ValueError("Nominal tidak valid.") from exc
        return format(amount, ".2f")


class OpeningBalancePayload(CamelModel):
    opening_date: date
    description: str = Field(min_length=1, max_length=2000)
    lines: list[OpeningBalanceLineInput] = Field(min_length=2, max_length=200)

    @field_validator("opening_date", mode="before")
    @classmethod
    def validate_opening_date(cls, value: object) -> object:
        if isinstance(value, date):
            return value
        if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
            raise ValueError("openingDate harus berupa tanggal YYYY-MM-DD.")
        return value


class OpeningBalanceLineResponse(CamelModel):
    line_no: int
    account_code: str
    account_name: str
    debit: str
    credit: str


class OpeningBalanceResponse(CamelModel):
    journal_id: int
    transaction_code: str
    type: JournalType
    status: JournalStatus
    opening_date: date
    description: str
    total_debit: str
    total_credit: str
    lines: list[OpeningBalanceLineResponse]

    @classmethod
    def from_journal(cls, journal: Any) -> "OpeningBalanceResponse":
        details = sorted(journal.details, key=lambda item: item.line_no)
        total_debit = sum((detail.debit for detail in details), Decimal("0.00"))
        total_credit = sum((detail.kredit for detail in details), Decimal("0.00"))
        return cls(
            journal_id=journal.id,
            transaction_code=journal.nomor_jurnal,
            type=journal.jenis_jurnal,
            status=journal.status,
            opening_date=journal.tanggal,
            description=journal.deskripsi,
            total_debit=format(total_debit, ".2f"),
            total_credit=format(total_credit, ".2f"),
            lines=[
                OpeningBalanceLineResponse(
                    line_no=detail.line_no,
                    account_code=detail.kode_akun,
                    account_name=detail.account.nama_akun,
                    debit=format(detail.debit, ".2f"),
                    credit=format(detail.kredit, ".2f"),
                )
                for detail in details
            ],
        )
