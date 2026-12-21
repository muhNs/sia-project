"""Skema request dan response untuk layanan Jurnal Umum."""
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.database.models.enums import JournalSource, JournalStatus, JournalType
from app.services.branches.schemas import BranchSummary


_DECIMAL_PATTERN = re.compile(r"^(?:0|[1-9]\d{0,16})(?:\.\d{1,2})?$")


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


class JournalLineInput(CamelModel):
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


class JournalDraftPayload(CamelModel):
    transaction_code: str = Field(default="", max_length=30)
    transaction_date: date
    description: str = Field(min_length=1, max_length=2000)
    lines: list[JournalLineInput] = Field(min_length=2, max_length=200)


class CreateJournalBatchRequest(CamelModel):
    journals: list[JournalDraftPayload] = Field(min_length=1, max_length=100)
    type: JournalType = JournalType.GENERAL
    source: JournalSource = JournalSource.MANUAL
    proposal_id: str | None = Field(default=None, min_length=1, max_length=128)
    proposal_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_origin(self) -> "CreateJournalBatchRequest":
        if self.type != JournalType.GENERAL:
            raise ValueError("Endpoint jurnal manual hanya dapat membuat jurnal GENERAL.")
        if self.source == JournalSource.AI_AGENT and (
            self.proposal_id is None or self.proposal_version is None
        ):
            raise ValueError("Jurnal AI_AGENT wajib menyertakan proposalId dan proposalVersion.")
        return self


class JournalListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, populate_by_name=True)

    branch_id: str | None = Field(default=None, alias="branchId", max_length=20)
    search: str | None = Field(default=None, max_length=100)
    date_from: date | None = None
    date_to: date | None = None
    status: JournalStatus | None = None
    source: JournalSource | None = None
    account_code: str | None = Field(default=None, max_length=20)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=100)

    @model_validator(mode="after")
    def validate_date_range(self) -> "JournalListQuery":
        if self.date_from is not None and self.date_to is not None:
            if self.date_from > self.date_to:
                raise ValueError("Tanggal mulai harus sebelum atau sama dengan tanggal akhir.")
        return self


class JournalLineResponse(CamelModel):
    id: int
    account_id: int
    account_code: str
    account_name: str
    debit: str
    credit: str


class JournalResponse(CamelModel):
    id: int
    branch_id: int
    branch: BranchSummary
    transaction_code: str
    transaction_date: date
    description: str
    status: JournalStatus
    source: JournalSource
    type: JournalType
    created_by: int
    created_by_name: str = Field(description="Nama pengguna yang membuat jurnal.")
    created_at: datetime
    lines: list[JournalLineResponse]

    @field_validator("created_at")
    @classmethod
    def timestamp_in_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @classmethod
    def from_journal(cls, journal: Any) -> "JournalResponse":
        return cls(
            id=journal.id,
            branch_id=journal.branch_id,
            branch=BranchSummary.model_validate(journal.branch),
            transaction_code=journal.nomor_jurnal,
            transaction_date=journal.tanggal,
            description=journal.deskripsi,
            status=journal.status,
            source=journal.sumber,
            type=journal.jenis_jurnal,
            created_by=journal.created_by,
            created_by_name=journal.creator.nama,
            created_at=journal.created_at,
            lines=[
                JournalLineResponse(
                    id=detail.id,
                    account_id=detail.account_id,
                    account_code=detail.kode_akun,
                    account_name=detail.account.nama_akun,
                    debit=format(detail.debit, ".2f"),
                    credit=format(detail.kredit, ".2f"),
                )
                for detail in sorted(journal.details, key=lambda item: item.line_no)
            ],
        )


class JournalPage(CamelModel):
    items: list[JournalResponse]
    total: int
    page: int
    page_size: int
    draft_count: int
    posted_count: int
    posted_total_debit: str = Field(description="Total debit jurnal POSTED sesuai filter sebelum paginasi.")
    posted_total_credit: str = Field(description="Total kredit jurnal POSTED sesuai filter sebelum paginasi.")


class CreateJournalBatchResponse(CamelModel):
    created: int
    journal_ids: list[int]
    transaction_codes: list[str]
    cash_classification_configured: bool | None = None
