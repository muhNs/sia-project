"""Skema request, query, dan response untuk manajemen pengguna."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints, ValidationInfo, field_validator,
)
from pydantic_core import PydanticCustomError

from app.core.security import NEW_PASSWORD_MIN_LENGTH, PASSWORD_MAX_LENGTH, validate_new_password
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.services.branches.schemas import BranchSummary


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: EmailStr = Field(max_length=150)
    password: SecretStr = Field(min_length=NEW_PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    role: UserRole
    branch_id: int | None = Field(default=None, alias="branchId", ge=1, le=2**63 - 1)

    @field_validator("password")
    @classmethod
    def enforce_password_policy(cls, value: SecretStr) -> SecretStr:
        validate_new_password(value.get_secret_value())
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserPasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    admin_password: SecretStr = Field(alias="adminPassword", min_length=1, max_length=PASSWORD_MAX_LENGTH)
    new_password: SecretStr = Field(
        alias="newPassword", min_length=NEW_PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
    )
    confirm_password: SecretStr = Field(
        alias="confirmPassword", min_length=NEW_PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
    )

    @field_validator("new_password")
    @classmethod
    def enforce_password_policy(cls, value: SecretStr) -> SecretStr:
        validate_new_password(value.get_secret_value())
        return value

    @field_validator("confirm_password")
    @classmethod
    def matching_passwords(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        new_password = info.data.get("new_password")
        if new_password is not None and value != new_password:
            raise PydanticCustomError("password_mismatch", "Konfirmasi password baru tidak cocok.")
        return value


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    email: EmailStr = Field(max_length=150)
    role: UserRole
    status: UserStatus
    branch_id: int | None = Field(default=None, alias="branchId", ge=1, le=2**63 - 1)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: UserStatus


class UserListQuery(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True,
    )

    search: str | None = Field(default=None, max_length=150)
    role: Literal["ALL"] | UserRole = "ALL"
    branch_id: int | None = Field(default=None, alias="branchId", ge=1, le=2**63 - 1)
    status: Literal["ALL"] | UserStatus = "ALL"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=100, alias="pageSize")

    @field_validator("search")
    @classmethod
    def empty_search_to_none(cls, value: str | None) -> str | None:
        return value or None


class UserResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int
    name: str
    email: EmailStr
    role: UserRole
    status: UserStatus
    branch_id: int | None = Field(serialization_alias="branchId")
    branch: BranchSummary | None
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    @field_validator("created_at", "updated_at")
    @classmethod
    def timestamp_in_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(
            id=user.id,
            name=user.nama,
            email=user.email,
            role=user.role,
            status=UserStatus.ACTIVE if user.status else UserStatus.INACTIVE,
            branch_id=user.branch_id,
            branch=BranchSummary.model_validate(user.branch) if user.branch else None,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


class UserPage(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    items: list[UserResponse]
    total: int
    page: int
    page_size: int = Field(serialization_alias="pageSize")
    total_pages: int = Field(serialization_alias="totalPages")
