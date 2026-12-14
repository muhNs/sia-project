"""The third AI Agent option uses the Groq credential and endpoint."""

from unittest.mock import patch

from app.services.ai_agent.llm import ModelCatalog, _create_chat_model
from tests.ai_provider_responses import make_settings


def test_gpt_oss_is_third_option_with_groq_key():
    settings = make_settings(groq_api_key="offline-groq", xai_api_key="")
    catalog = ModelCatalog(settings)
    options = catalog.list_options()
    assert [item["model_key"] for item in options[:3]] == ["gemini", "gpt", "gpt_oss_120b"]
    assert all(item["model_key"] != "grok" for item in options)
    resolved = catalog.resolve("gpt_oss_120b")
    assert {entry["provider"] for entry in resolved["models_by_node"].values()} == {"groq"}
    assert {entry["model_id"] for entry in resolved["models_by_node"].values()} == {"openai/gpt-oss-120b"}


def test_groq_client_uses_openai_compatible_endpoint():
    settings = make_settings(groq_api_key="offline-groq", xai_api_key="")
    model = ModelCatalog(settings).models["gpt_oss_120b"]
    with patch("langchain_openai.ChatOpenAI") as client:
        _create_chat_model(model, settings)
    assert client.call_args.kwargs["base_url"] == "https://api.groq.com/openai/v1"
    assert client.call_args.kwargs["model"] == "openai/gpt-oss-120b"
    assert client.call_args.kwargs["api_key"] == "offline-groq"
