from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.services.journals.schemas import CamelModel

ReferenceStatus = Literal["ACTIVE", "INACTIVE"]
Column = Literal["journal_code", "description", "account_code", "debit", "credit", "transaction_date", "account_name"]
ColumnIndex = Annotated[int, Field(strict=True, ge=0, lt=50)]


class ImportOptions(CamelModel):
    model_config = ConfigDict(str_strip_whitespace=False)
    sheet: str | None = Field(default=None, min_length=1, max_length=128)
    header_row: int | None = Field(default=None, ge=1, le=10001)
    delimiter: Literal[",", ";"] | None = None
    number_format: Literal["auto", "id-ID", "en-US"] = "auto"
    date_format: Literal["auto", "ISO", "DMY", "MDY"] = "auto"
    mapping: dict[Column, ColumnIndex] | None = None


class ImportIssue(CamelModel):
    row: int | None = None
    group: str | None = None
    field: str
    message: str


class ReferenceLine(CamelModel):
    account_id: int
    account_code: str
    debit: str
    credit: str


class PreviewSample(CamelModel):
    source_journal_code: str
    transaction_date: date | None
    description: str
    lines: list[ReferenceLine]


class ImportPreview(CamelModel):
    filename: str
    sheets: list[str]
    options: ImportOptions
    headers: list[str]
    suggested_mapping: dict[Column, int]
    required_fields: list[Column]
    sample_rows: list[list[str]]
    total_rows: int
    total_groups: int = 0
    valid: int = 0
    duplicates: int = 0
    inactive_duplicates: int = 0
    conflicts: int = 0
    invalid: int = 0
    examples: list[PreviewSample] = Field(default_factory=list)
    errors: list[ImportIssue] = Field(default_factory=list)
    warnings: list[ImportIssue] = Field(default_factory=list)
    fingerprint: str | None = None


class ImportResult(CamelModel):
    inserted: int
    skipped: int
    inactive_duplicates: int


class ReferenceQuery(CamelModel):
    branch_id: str | None = Field(default=None, max_length=20)
    search: str | None = Field(default=None, max_length=100)
    status: ReferenceStatus | None = None
    date_from: date | None = None
    date_to: date | None = None
    page: int = Field(default=1, ge=1, le=100000)
    page_size: int = Field(default=20, ge=1, le=100)

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Tanggal awal harus sebelum atau sama dengan tanggal akhir.")
        return self


class ReferenceMetadata(CamelModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    branch_id: int
    source_journal_code: str
    transaction_date: date | None
    source_filename: str
    source_sheet: str | None
    status: ReferenceStatus
    created_by: int
    updated_by: int | None
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def utc_timestamps(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class ReferenceSummary(ReferenceMetadata):
    description: str


class ReferenceDetailLine(ReferenceLine):
    current_account_code: str | None
    current_account_name: str | None
    account_active: bool


class ReferenceDetail(ReferenceSummary):
    lines: list[ReferenceDetailLine]
    accounts_valid: bool


class ReferencePage(CamelModel):
    items: list[ReferenceSummary | ReferenceMetadata]
    total: int
    page: int
    page_size: int


class StatusUpdate(CamelModel):
    status: ReferenceStatus
