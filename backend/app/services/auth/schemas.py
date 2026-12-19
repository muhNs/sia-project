from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from app.core.security import PASSWORD_MAX_LENGTH
from app.database.models.enums import UserRole
from app.services.branches.schemas import BranchSummary


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    email: EmailStr = Field(max_length=150)
    password: SecretStr = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama: str
    email: EmailStr
    role: UserRole
    status: bool
    branch_id: int | None = Field(default=None, serialization_alias="branchId")
    branch: BranchSummary | None = None
