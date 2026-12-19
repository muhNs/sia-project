from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

from app.core.config import DashboardAccountGroup

BranchCode = Annotated[str, StringConstraints(min_length=1,
                                             max_length=20, pattern=r"^[A-Z0-9][A-Z0-9_-]*$")]
AccountCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class BranchModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class BranchSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str


class BranchInput(BranchModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: BranchCode
    name: str = Field(min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=2000)

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


class BranchStatusUpdate(BranchModel):
    status: bool


class BranchResponse(BranchSummary):
    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)
    address: str | None
    status: bool
    created_at: datetime
    updated_at: datetime


class BranchQuery(BranchModel):
    search: str | None = Field(default=None, max_length=100)
    status: Literal["ALL", "ACTIVE", "INACTIVE"] = "ALL"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=100)


class BranchPage(BranchModel):
    items: list[BranchResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class AccountingConfig(BranchModel):
    journal_cash_bank_account_codes: list[AccountCode] = Field(default_factory=list, max_length=500)
    dashboard_cash_account_codes: list[AccountCode] = Field(default_factory=list, max_length=500)
    dashboard_coverage_start: date | None = None
    dashboard_account_groups: dict[AccountCode, DashboardAccountGroup] = Field(
        default_factory=dict, max_length=500, json_schema_extra={"deprecated": True},
    )

