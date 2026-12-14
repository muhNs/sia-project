from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator
from app.database.models.enums import UserRole


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailStr = Field(max_length=150)
    password: SecretStr = Field(min_length=1, max_length=128)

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
