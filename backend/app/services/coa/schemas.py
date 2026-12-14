"""Definisi skema request dan response Pydantic untuk Chart of Accounts."""
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database.models.enums import AccountCategory, AccountStatus, NormalBalance


class AccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kode_akun: str = Field(min_length=1, max_length=20)
    nama_akun: str = Field(min_length=1, max_length=100)
    kategori_akun: AccountCategory
    subkategori_akun: str | None = Field(default=None, max_length=100)
    saldo_normal: NormalBalance
    status: AccountStatus

    @field_validator("kode_akun")
    @classmethod
    def validate_kode_akun(cls, value: str) -> str:
        if value in {".", ".."} or "/" in value or "\\" in value or not value.isprintable():
            raise ValueError("Kode akun harus dapat dipakai sebagai satu segmen URL.")
        return value


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kode_akun: str
    nama_akun: str
    kategori_akun: AccountCategory
    subkategori_akun: str | None
    saldo_normal: NormalBalance
    status: AccountStatus
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def timestamp_in_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class AccountImportResponse(BaseModel):
    created: int
    skipped: int


class AccountListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    search: str | None = Field(default=None, max_length=100)
    kategori_akun: AccountCategory | None = None
    status: AccountStatus | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=100)


class AccountPage(BaseModel):
    items: list[AccountResponse]
    total: int
    page: int
    page_size: int


class AccountOptionResponse(BaseModel):
    model_config = ConfigDict(alias_generator=lambda value: value.split("_")[0] + "".join(
        part.capitalize() for part in value.split("_")[1:]
    ), populate_by_name=True)

    account_code: str
    account_name: str
    category: AccountCategory
    normal_balance: NormalBalance
    status: AccountStatus

    @classmethod
    def from_account(cls, account: object) -> "AccountOptionResponse":
        return cls(
            account_code=getattr(account, "kode_akun"),
            account_name=getattr(account, "nama_akun"),
            category=getattr(account, "kategori_akun"),
            normal_balance=getattr(account, "saldo_normal"),
            status=getattr(account, "status"),
        )
