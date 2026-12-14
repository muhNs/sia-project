from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

LLM_NODES = (
    "input_domain_guard", "parse_and_clarify", "lookup_and_classify_accounts",
    "form_and_validate_journals",
)
Provider = Literal["google_genai", "openai", "groq", "xai"]


class ModelDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    model_key: str = Field(min_length=1)
    provider: Provider
    model_id: str = Field(min_length=1)
    label: str = Field(min_length=1)


class ModelCombination(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    model_key: str = Field(min_length=1)
    label: str = Field(min_length=1)
    default_model_key: str = Field(min_length=1)
    models_by_node: dict[str, str] = Field(default_factory=dict)
