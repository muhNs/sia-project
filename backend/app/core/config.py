import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

from app.core.ai_config import LLM_NODES, ModelCombination, ModelDefinition
from app.database.models.enums import AccountCategory

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class DashboardAccountGroup(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: AccountCategory
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")
    label: str = Field(min_length=1, max_length=100)


class Settings(BaseSettings):
    app_name: str = "SIA Accounting API"
    db_host: str | None = None
    db_port: int | None = Field(default=None, ge=1, le=65535)
    db_name: str | None = None
    db_user: str | None = None
    db_password: SecretStr = SecretStr("")
    db_echo: bool = False

    jwt_access_secret: SecretStr
    jwt_refresh_secret: SecretStr
    jwt_issuer: str = "sia-api"
    jwt_audience: str = "sia-web"
    access_token_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_days: int = Field(default=7, ge=1, le=90)
    auth_cookie_secure: bool = False

    cors_origins: Annotated[list[str], NoDecode] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "https://sia-azure.vercel.app",
    ]
    business_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None = None
    business_timezone: str = "Asia/Jakarta"
    dashboard_coverage_start: date | None = None
    dashboard_cash_account_codes: Annotated[list[str], NoDecode] = Field(default_factory=list)
    dashboard_account_groups: dict[str, DashboardAccountGroup] = Field(default_factory=dict)

    google_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")
    xai_api_key: SecretStr = SecretStr("")

    ai_gemini_model_id: str = Field(default="gemini-3.1-flash-lite", min_length=1)
    ai_gpt_model_id: str = Field(default="gpt-4.1-mini", min_length=1)
    ai_groq_model_id: str = Field(default="openai/gpt-oss-120b", min_length=1)
    ai_grok_model_id: str = Field(default="grok-3-mini", min_length=1)
    ai_default_model_key: str = Field(default="gpt_oss_120b", min_length=1)
    ai_extra_models: list[ModelDefinition] = Field(default_factory=list)
    ai_model_combinations: list[ModelCombination] = Field(default_factory=list)
    ai_llm_timeout_seconds: float = Field(default=60, gt=0, le=600)
    ai_llm_max_retries: int = Field(default=1, ge=0, le=5)

    ai_agent_checkpoint_path: Path = PROJECT_ROOT / "data" / "ai_agent" / "checkpoints.sqlite"
    
    journal_cash_bank_account_codes: Annotated[list[str], NoDecode] = ["1001"]
    login_max_attempts: int = Field(default=5, ge=1, le=100)
    login_attempt_window_seconds: int = Field(default=300, ge=10, le=3600)
    
    seed_admin_name: str = Field(default="Administrator", min_length=1, max_length=100)
    seed_admin_email: EmailStr = "admin@example.com"
    seed_admin_password: SecretStr = SecretStr("Admin123!")

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("cors_origins", "journal_cash_bank_account_codes", "dashboard_cash_account_codes", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        raw = value.strip()
        if raw.startswith("["):
            return json.loads(raw)
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: list[str]) -> list[str]:
        origins = list(dict.fromkeys(origin.rstrip("/") for origin in value))
        if not origins or any(origin == "*" for origin in origins):
            raise ValueError("CORS_ORIGINS harus berisi origin eksplisit.")
        return origins

    @field_validator("journal_cash_bank_account_codes")
    @classmethod
    def validate_journal_cash_bank_account_codes(cls, value: list[str]) -> list[str]:
        codes = list(dict.fromkeys(code.strip() for code in value if code.strip()))
        if not codes:
            raise ValueError("JOURNAL_CASH_BANK_ACCOUNT_CODES tidak boleh kosong.")
        return codes

    @field_validator("dashboard_coverage_start", mode="before")
    @classmethod
    def empty_dashboard_coverage_date(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("dashboard_account_groups")
    @classmethod
    def validate_dashboard_group_labels(
        cls, groups: dict[str, DashboardAccountGroup]
    ) -> dict[str, DashboardAccountGroup]:
        labels: dict[tuple[AccountCategory, str], str] = {}
        for group in groups.values():
            key = (group.category, group.code)
            if labels.setdefault(key, group.label) != group.label:
                raise ValueError(f"Label kelompok dashboard {group.category}.{group.code} harus konsisten.")
        return groups

    @model_validator(mode="after")
    def validate_ai_settings(self) -> "Settings":
        single_keys = ["gemini", "gpt", "gpt_oss_120b", "grok", *(m.model_key for m in self.ai_extra_models)]
        keys = [*single_keys, *(m.model_key for m in self.ai_model_combinations)]
        if len(keys) != len(set(keys)):
            raise ValueError("Kunci katalog AI harus unik, termasuk entri dasar dan profil.")
        if self.ai_default_model_key not in keys:
            raise ValueError("AI_DEFAULT_MODEL_KEY tidak ada dalam katalog AI.")
        for model_id in (self.ai_gemini_model_id, self.ai_gpt_model_id, self.ai_groq_model_id, self.ai_grok_model_id):
            if not model_id.strip():
                raise ValueError("ID model AI tidak boleh kosong.")
        for profile in self.ai_model_combinations:
            if set(profile.models_by_node) - set(LLM_NODES):
                raise ValueError("Override profil AI hanya boleh menunjuk node yang memakai LLM.")
            if {profile.default_model_key, *profile.models_by_node.values()} - set(single_keys):
                raise ValueError("Profil AI harus menunjuk model tunggal yang terdaftar.")
        return self

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "Settings":
        access_secret = self.jwt_access_secret.get_secret_value()
        refresh_secret = self.jwt_refresh_secret.get_secret_value()
        seed_admin_password = self.seed_admin_password.get_secret_value()
        if len(access_secret) < 32 or len(refresh_secret) < 32:
            raise ValueError("JWT access dan refresh secret minimal 32 karakter.")
        if access_secret == refresh_secret:
            raise ValueError("JWT access dan refresh secret harus berbeda.")
        if not self.jwt_issuer.strip() or not self.jwt_audience.strip():
            raise ValueError("JWT_ISSUER dan JWT_AUDIENCE tidak boleh kosong.")
        if not 8 <= len(seed_admin_password) <= 128:
            raise ValueError("SEED_ADMIN_PASSWORD harus sepanjang 8-128 karakter.")
        return self

    @property
    def database_url(self) -> URL:
        password = self.db_password.get_secret_value()
        if not all((self.db_host, self.db_port, self.db_name, self.db_user, password)):
            raise RuntimeError("Isi DB_HOST, DB_PORT, DB_NAME, DB_USER, dan DB_PASSWORD di .env.")

        return URL.create(
            "mysql+pymysql",
            username=self.db_user,
            password=password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
