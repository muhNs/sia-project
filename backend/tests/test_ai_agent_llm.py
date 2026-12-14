"""Stage 2 acceptance tests using real LangChain adapters and mocked SDK responses."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError
from pydantic_settings import SettingsError
from langchain_core.messages import HumanMessage

from app.core.config import Settings, get_settings
from app.services.ai_agent.graph.checkpointer import open_sqlite_checkpointer
from app.services.ai_agent.graph.workflow import WorkflowDependencies, WorkflowSession, build_workflow, database_dependencies
from app.services.ai_agent.llm import AgentLLMError, LLMAdapter, ModelCatalog, ModelUnavailableError
from app.services.ai_agent.schemas import DomainDecision, TransactionFacts
from app.services.ai_agent.service import AIAgentService, AgentServiceError
from tests.ai_provider_responses import SDKResponses, make_settings
from tests.test_ai_agent_workflow import FixedAccounts, FixedStore, FixedValidator

BATCH = ("Pembelian peralatan Rp4.000.000 dibayar tunai Rp1.000.000 dan sisanya utang\n"
         "Tagihan listrik Rp350.000 belum memiliki cara bayar\n"
         "Pendapatan jasa tunai Rp1.250.000")


class CatalogTests(unittest.TestCase):
    def test_invalid_environment_json_is_rejected(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / ".env"
            for variable in ("AI_EXTRA_MODELS", "AI_MODEL_COMBINATIONS"):
                path.write_text(f"{variable}=invalid-json", encoding="utf-8")
                with self.subTest(variable=variable), self.assertRaises(SettingsError):
                    Settings(_env_file=path)

    def test_template_load_reload_and_extra_models(self):
        template = Path(".env.example").read_text(encoding="utf-8")
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / ".env"
            path.write_text(template, encoding="utf-8")
            first = Settings(_env_file=path)
            self.assertEqual(ModelCatalog(first).list_options(), [])
            self.assertEqual(first.ai_llm_timeout_seconds, 60)
            self.assertEqual(first.ai_gemini_model_id, "gemini-3.1-flash-lite")
            self.assertEqual(first.ai_llm_max_retries, 1)
            extra = [{"model_key": "gpt_extra", "provider": "openai", "model_id": "custom-model", "label": "Varian"}]
            template = template.replace("OPENAI_API_KEY=", "OPENAI_API_KEY=offline-key")
            template = template.replace("AI_GPT_MODEL_ID=gpt-4.1-mini", "AI_GPT_MODEL_ID=configured-model")
            template = template.replace("AI_DEFAULT_MODEL_KEY=gpt_oss_120b", "AI_DEFAULT_MODEL_KEY=gpt_extra")
            template = template.replace("AI_EXTRA_MODELS=[]", f"AI_EXTRA_MODELS={json.dumps(extra)}")
            path.write_text(template, encoding="utf-8")
            second = Settings(_env_file=path)
            catalog = ModelCatalog(second)
            self.assertEqual(catalog.resolve()["model_key"], "gpt_extra")
            self.assertEqual(catalog.resolve("gpt")["models_by_node"]["parse_and_clarify"]["model_id"], "configured-model")
            self.assertEqual({row["model_key"] for row in catalog.list_options()}, {"gpt", "gpt_extra"})
            with SDKResponses() as sdk:
                adapter = LLMAdapter(second).for_node("input_domain_guard", catalog.resolve())
                self.assertIsInstance(adapter.classify_domain("Pendapatan jasa tunai Rp100.000"), DomainDecision)
                self.assertEqual(sdk.calls[0]["model"], "custom-model")

    def test_invalid_catalog_definitions(self):
        invalid = [
            {"ai_extra_models": "not-json"},
            {"ai_extra_models": [{"model_key": "gemini", "provider": "openai", "model_id": "id", "label": "Duplicate"}]},
            {"ai_extra_models": [{"model_key": "other", "provider": "unsupported", "model_id": "id", "label": "Other"}]},
            {"ai_extra_models": [{"model_key": "gabungan", "provider": "openai", "model_id": "id", "label": "Duplicate"}]},
            {"ai_model_combinations": [{"model_key": "p", "label": "P", "default_model_key": "p"}]},
            {"ai_model_combinations": [{"model_key": "p", "label": "P", "default_model_key": "gpt", "models_by_node": {"human_review": "gpt"}}]},
            {"ai_model_combinations": [{"model_key": "p", "label": "P", "default_model_key": "gpt", "models_by_node": {"lookup_and_classify_accounts": "unknown"}}]},
            {"ai_default_model_key": "unknown"}, {"ai_gpt_model_id": " "},
            {"ai_llm_max_retries": -1}, {"ai_llm_timeout_seconds": 0},
        ]
        for overrides in invalid:
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                make_settings(**overrides)

    def test_empty_credentials_are_lazy_and_unavailable(self):
        settings = make_settings(google_api_key="", openai_api_key="", xai_api_key="")
        with patch("app.services.ai_agent.llm._create_chat_model") as create:
            adapter = LLMAdapter(settings)
            dependencies = database_dependencies(lambda: None, 1, adapter)
            self.assertIs(dependencies.llm, adapter)
            self.assertEqual(ModelCatalog(settings).list_options(), [])
            for key in (None, "gemini", "gpt", "grok", "gabungan", "unknown"):
                with self.subTest(key=key), self.assertRaises(ModelUnavailableError):
                    ModelCatalog(settings).resolve(key)
            create.assert_not_called()


class AdapterWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.sdk = self.enterContext(SDKResponses())
        self.settings = make_settings()
        self.catalog = ModelCatalog(self.settings)
        directory = self.enterContext(TemporaryDirectory())
        self.saver = self.enterContext(open_sqlite_checkpointer(Path(directory) / "state.sqlite"))
        self.store = FixedStore()
        self.dependencies = WorkflowDependencies(LLMAdapter(self.settings), FixedAccounts(), FixedValidator(), self.store)
        self.workflow = WorkflowSession(build_workflow(self.dependencies, self.saver), self.store, self.catalog)

    def test_every_variant_batch_clarification_manual_edit_and_approval(self):
        for key, provider in (("gemini", "google_genai"), ("gpt", "openai"), ("grok", "xai"), ("gabungan", "google_genai")):
            with self.subTest(key=key):
                thread = str(uuid4())
                self.workflow.start({"thread_id": thread, "text": BATCH}, model_key=key)
                state = self.workflow.state(thread)
                self.assertEqual([row["status"] for row in state["transactions"]], ["VALID", "NEEDS_CLARIFICATION", "VALID"])
                self.assertEqual(state["model_usage"][0]["provider"], provider)
                classification = [entry for entry in state["model_usage"] if entry["node"] == "lookup_and_classify_accounts"]
                self.assertTrue(classification)
                self.assertEqual({row["provider"] for row in classification}, {"openai" if key == "gabungan" else provider})
                self.workflow.resume(thread, {"action": "clarify", "proposal_version": 1,
                                             "transaction_id": state["transactions"][1]["transaction_id"], "answer": "transfer dari Bank BCA"}, model_key=key)
                state = self.workflow.state(thread)
                self.assertEqual(state["proposal_version"], 2)
                self.assertEqual([row["status"] for row in state["transactions"]], ["VALID"] * 3)
                first = state["transactions"][0]
                proposal = {**first["proposal"], "description": "Pembelian peralatan dikoreksi pengguna"}
                self.workflow.resume(thread, {"action": "edit", "proposal_version": 2,
                                             "transaction_id": first["transaction_id"], "proposal": proposal}, model_key=key)
                self.assertEqual(self.workflow.state(thread)["proposal_version"], 3)
                self.workflow.resume(thread, {"action": "approve", "proposal_version": 3}, model_key=key)
                final = self.workflow.state(thread)
                self.assertEqual(final["status"], "DRAFT_SAVED")
                self.assertEqual(len(final["saved_journals"]), 3)
                self.assertNotIn("offline-", json.dumps(final))

    def test_checkpoint_resume_changes_only_target_and_records_origins(self):
        thread = str(uuid4())
        self.workflow.start({"thread_id": thread, "text": BATCH}, model_key="gpt")
        before = self.workflow.state(thread)
        target = before["transactions"][1]["transaction_id"]
        # Reconstruct the graph/session, retaining the persisted thread and history.
        session = WorkflowSession(build_workflow(self.dependencies, self.saver), self.store, self.catalog)
        session.resume(thread, {"action": "clarify", "proposal_version": 1, "transaction_id": target,
                                "answer": "transfer dari Bank BCA"}, model_key="grok")
        after = session.state(thread)
        self.assertEqual(after["transactions"][0], before["transactions"][0])
        self.assertEqual(after["transactions"][2], before["transactions"][2])
        origins = after["transactions"][1]["llm_origins"]
        self.assertEqual([row["provider"] for row in origins], ["openai", "xai", "xai"])
        self.assertEqual(after["transactions"][1]["transaction_id"], target)
        self.assertEqual(after["messages"][:len(before["messages"])], before["messages"])
        # An unchanged clarification with a new model does not change the version.
        session.resume(thread, {"action": "clarify", "proposal_version": 2, "transaction_id": target,
                                "answer": "transfer dari Bank BCA"}, model_key="gabungan")
        self.assertEqual(session.state(thread)["proposal_version"], 2)

    def test_selection_is_frozen_during_run(self):
        thread = str(uuid4())
        self.sdk.on_call = lambda _: setattr(self.settings, "ai_gpt_model_id", "changed-mid-run")
        self.workflow.start({"thread_id": thread, "text": "Pendapatan jasa tunai Rp100.000"}, model_key="gpt")
        state = self.workflow.state(thread)
        self.assertEqual({row["model_id"] for row in state["model_usage"]}, {"gpt-4.1-mini"})
        self.assertEqual({request["model"] for request in self.sdk.calls}, {"gpt-4.1-mini"})
        self.workflow.catalog = ModelCatalog(self.settings)  # Configuration reload for the next run.
        self.workflow.resume(thread, {"action": "clarify", "proposal_version": 1,
                                     "transaction_id": state["transactions"][0]["transaction_id"],
                                     "answer": "tunai"}, model_key="gpt")
        self.assertEqual(self.workflow.state(thread)["model_usage"][-1]["model_id"], "changed-mid-run")
        self.assertEqual(self.workflow.state(thread)["proposal_version"], 1)

    def test_timeout_budget_and_retry_keeps_snapshot(self):
        thread = str(uuid4())
        self.workflow.start({"thread_id": thread, "text": BATCH}, model_key="gpt")
        before = self.workflow.state(thread)
        self.sdk.failures = [TimeoutError("sensitive-provider-payload")] * 2
        count = len(self.sdk.calls)
        with self.assertRaisesRegex(AgentLLMError, "batas retry") as error:
            self.workflow.resume(thread, {"action": "clarify", "proposal_version": 1,
                                         "transaction_id": before["transactions"][1]["transaction_id"],
                                         "answer": "transfer dari Bank BCA"}, model_key="gpt")
        self.assertNotIn("sensitive-provider-payload", str(error.exception))
        self.assertEqual(len(self.sdk.calls) - count, 2)
        failed = self.workflow.state(thread)
        self.assertEqual(failed["transactions"], before["transactions"])
        self.assertEqual(failed["proposal_version"], 1)
        self.workflow.retry(thread, model_key="grok")
        self.assertEqual(self.workflow.state(thread)["proposal_version"], 2)
        self.assertEqual(self.workflow.state(thread)["status"], "READY_FOR_REVIEW")
        self.assertEqual(self.store.save_calls, 0)

    def test_invalid_output_and_foreign_accounts_keep_checkpoint(self):
        for attribute in ("invalid_output", "invalid_account"):
            thread = str(uuid4())
            setattr(self.sdk, attribute, True)
            with self.subTest(attribute=attribute), self.assertRaises(AgentLLMError):
                self.workflow.start({"thread_id": thread, "text": "Pendapatan jasa tunai Rp100.000"}, model_key="gpt")
            self.assertEqual(self.store.save_calls, 0)
            setattr(self.sdk, attribute, False)
            self.workflow.retry(thread, model_key="gpt")
            self.assertEqual(self.workflow.state(thread)["status"], "READY_FOR_REVIEW")

    def test_failed_reclassification_retains_last_valid_proposal(self):
        thread = str(uuid4())
        self.workflow.start({"thread_id": thread, "text": "Pendapatan jasa tunai Rp100.000"}, model_key="gpt")
        original = self.workflow.state(thread)["transactions"][0]
        self.sdk.invalid_account = True
        action = {"action": "clarify", "proposal_version": 1,
                  "transaction_id": original["transaction_id"], "answer": "transfer dari Bank BCA"}
        with self.assertRaisesRegex(AgentLLMError, "di luar hasil tool"):
            self.workflow.resume(thread, action, model_key="gpt")
        failed = self.workflow.state(thread)
        self.assertEqual(failed["transactions"][0]["last_valid_proposal"], original["proposal"])
        self.assertIsNone(failed["transactions"][0]["proposal"])
        self.assertFalse(failed["can_approve"])
        with self.assertRaisesRegex(ValueError, "gunakan retry"):
            self.workflow.resume(thread, action, model_key="gpt")
        self.sdk.invalid_account = False
        self.workflow.retry(thread, model_key="grok")
        self.assertEqual(self.workflow.state(thread)["proposal_version"], 2)
        self.assertEqual(self.store.save_calls, 0)

    def test_google_wrapped_rate_limit_retries_and_auth_is_clear(self):
        from google.genai.errors import ClientError
        adapter = LLMAdapter(self.settings).for_node("input_domain_guard", self.catalog.resolve("gemini"))
        self.sdk.failures = [ClientError(429, {"error": {"code": 429, "message": "rate limited", "status": "RESOURCE_EXHAUSTED"}})]
        self.assertEqual(adapter.classify_domain("Pendapatan jasa tunai Rp100.000").outcome, "IN_SCOPE")
        self.assertEqual(len(self.sdk.calls), 2)
        self.sdk.failures = [ClientError(403, {"error": {"code": 403, "message": "secret", "status": "PERMISSION_DENIED"}})]
        with self.assertRaisesRegex(AgentLLMError, "Kredensial ditolak"):
            adapter.classify_domain("Pendapatan jasa")
        self.assertEqual(len(self.sdk.calls), 3)

    def test_temporary_failure_retries_without_fallback_and_auth_does_not_retry(self):
        settings = self.settings
        resolved = self.catalog.resolve("gpt")
        adapter = LLMAdapter(settings).for_node("input_domain_guard", resolved)
        self.sdk.failures = [TimeoutError("temporary")]
        self.assertEqual(adapter.classify_domain("Pendapatan jasa tunai Rp100.000").outcome, "IN_SCOPE")
        self.assertEqual(len(self.sdk.calls), 2)
        self.assertEqual({row["model"] for row in self.sdk.calls}, {settings.ai_gpt_model_id})
        from openai import AuthenticationError
        import httpx
        self.sdk.failures = [AuthenticationError("secret", response=httpx.Response(401, request=httpx.Request("POST", "https://example.test")), body=None)]
        with self.assertRaisesRegex(AgentLLMError, "Kredensial ditolak"):
            adapter.classify_domain("Pendapatan jasa")
        self.assertEqual(len(self.sdk.calls), 3)

    def test_sdk_receives_timeout_and_no_nested_retry(self):
        for key in ("gemini", "gpt", "grok"):
            adapter = LLMAdapter(self.settings).for_node("input_domain_guard", self.catalog.resolve(key))
            adapter.classify_domain("Pendapatan jasa tunai Rp100.000")
            client = adapter.client
            self.assertEqual(client.max_retries, 0)
            if key == "gemini":
                options = self.sdk.calls[-1]["config"].http_options
                self.assertEqual(options.timeout, 60000)
                self.assertEqual(options.retry_options.attempts, 0)
            else:
                self.assertEqual(client.request_timeout, 60)
                self.assertEqual(client.root_client.max_retries, 0)

    def test_busy_provider_uses_bounded_exponential_backoff_and_jitter(self):
        from google.genai.errors import ServerError
        self.settings.ai_llm_max_retries = 2
        self.sdk.failures = [ServerError(503, {"error": {"code": 503, "message": "private-provider-data"}})] * 3
        adapter = LLMAdapter(self.settings).for_node("input_domain_guard", self.catalog.resolve("gemini"))
        with patch("app.services.ai_agent.llm.uniform", return_value=0.25), self.assertRaises(AgentLLMError) as error:
            adapter.classify_domain("Pendapatan jasa tunai Rp100.000")
        self.assertEqual(len(self.sdk.calls), 3)
        self.assertEqual([call.args[0] for call in self.sdk.retry_sleeps.call_args_list], [1.25, 2.25])
        self.assertEqual(error.exception.code, "provider_busy")
        self.assertEqual(error.exception.http_status, 503)
        self.assertNotIn("private-provider-data", str(error.exception))
        self.assertNotIn("Timeout", str(error.exception))

    def test_provider_error_codes_survive_google_wrapping_and_reach_service(self):
        from google.genai.errors import ClientError, ServerError
        self.settings.ai_llm_max_retries = 0
        for status, code, api_status in (
            (403, "provider_auth_error", 503), (404, "provider_model_not_found", 503),
            (429, "provider_rate_limited", 503), (503, "provider_busy", 503), (504, "provider_timeout", 504),
        ):
            error_type = ServerError if status >= 500 else ClientError
            self.sdk.failures = [error_type(status, {"error": {"code": status, "message": "private-payload"}})]
            adapter = LLMAdapter(self.settings).for_node("input_domain_guard", self.catalog.resolve("gemini"))
            with self.subTest(status=status), self.assertRaises(AgentServiceError) as error:
                AIAgentService._run("owned-thread", lambda: adapter.classify_domain("Pendapatan jasa tunai Rp100.000"))
            self.assertEqual(error.exception.code, code)
            self.assertEqual(error.exception.status, api_status)
            self.assertEqual(error.exception.thread_id, "owned-thread")
            self.assertNotIn("private-payload", error.exception.detail)
        self.sdk.retry_sleeps.assert_not_called()

    def test_exhausted_credit_is_not_retried(self):
        import httpx
        from openai import RateLimitError
        self.sdk.failures = [RateLimitError("private-credit-message", response=httpx.Response(
            429, request=httpx.Request("POST", "https://example.test")), body={"code": "credit_balance_exhausted"})]
        adapter = LLMAdapter(self.settings).for_node("input_domain_guard", self.catalog.resolve("gpt"))
        with self.assertRaises(AgentLLMError) as error:
            adapter.classify_domain("Pendapatan jasa tunai Rp100.000")
        self.assertEqual(error.exception.code, "provider_quota_exhausted")
        self.assertEqual(len(self.sdk.calls), 1)
        self.sdk.retry_sleeps.assert_not_called()
        self.assertNotIn("private-credit-message", str(error.exception))


@unittest.skipUnless(os.environ.get("RUN_AI_GEMINI_LIVE_TEST") == "1", "Gemini-only live smoke test is opt-in")
class GeminiLiveSmokeTests(unittest.TestCase):
    def test_text_structured_transaction_and_coa_tool(self):
        settings = get_settings()
        catalog = ModelCatalog(settings)
        resolved = catalog.resolve("gemini")
        adapter = LLMAdapter(settings)

        def report(stage, started):
            print(json.dumps({"stage": stage, "ok": True, "model": settings.ai_gemini_model_id,
                              "elapsed_seconds": round(perf_counter() - started, 2)}), flush=True)

        started = perf_counter()
        print(json.dumps({"stage": "text", "started": True, "model": settings.ai_gemini_model_id}), flush=True)
        text_llm = adapter.for_node("input_domain_guard", resolved)
        response = text_llm._invoke(text_llm.client, [HumanMessage(content="Balas hanya OK.")])
        self.assertTrue(response.content)
        report("text", started)

        started = perf_counter()
        print(json.dumps({"stage": "structured_transaction", "started": True}), flush=True)
        parsed = adapter.for_node("parse_and_clarify", resolved).parse_transactions(
            "Pendapatan jasa tunai Rp100.000 tanggal 2026-11-30")
        self.assertEqual(len(parsed), 1)
        facts = parsed[0].facts
        self.assertEqual((facts.kind, facts.amount, facts.payment), ("REVENUE", "100000.00", "CASH"))
        self.assertEqual(facts.transaction_date.isoformat(), "2026-11-30")
        report("structured_transaction", started)

        started = perf_counter()
        print(json.dumps({"stage": "coa_tool", "started": True}), flush=True)
        selection = adapter.for_node("lookup_and_classify_accounts", resolved).classify_accounts(
            facts, {"main": "pendapatan jasa", "payment": "kas"},
            {"main": "REVENUE", "payment": "ASSET"}, FixedAccounts())
        self.assertFalse(selection["issues"])
        self.assertEqual({role: row["code"] for role, row in selection["accounts"].items()},
                         {"main": "4001", "payment": "1001"})
        report("coa_tool", started)


@unittest.skipUnless(os.environ.get("RUN_AI_AGENT_LIVE_TEST") == "1", "Live provider tests are opt-in")
class LiveProviderTests(unittest.TestCase):
    def test_configured_variants_tool_and_pydantic(self):
        settings = get_settings()
        catalog = ModelCatalog(settings)
        variants = [row for row in catalog.list_options() if row["kind"] == "single"]
        if not variants:
            self.skipTest("Tidak ada provider dengan kredensial terisi.")
        for variant in variants:
            with self.subTest(model_key=variant["model_key"], model_id=variant["model_id"]):
                resolved = catalog.resolve(variant["model_key"])
                adapter = LLMAdapter(settings)
                self.assertEqual(adapter.for_node("input_domain_guard", resolved).classify_domain(
                    "Pendapatan jasa tunai Rp100.000 tanggal 2026-11-29").outcome, "IN_SCOPE")
                facts = adapter.for_node("parse_and_clarify", resolved).parse_transactions(
                    "Pendapatan jasa tunai Rp100.000 tanggal 2026-11-29")[0].facts
                self.assertIsInstance(facts, TransactionFacts)
                selection = adapter.for_node("lookup_and_classify_accounts", resolved).classify_accounts(
                    facts, {"main": "pendapatan jasa", "payment": "kas"},
                    {"main": "REVENUE", "payment": "ASSET"}, FixedAccounts())
                self.assertFalse(selection["issues"])
                self.assertEqual({role: row["code"] for role, row in selection["accounts"].items()},
                                 {"main": "4001", "payment": "1001"})


if __name__ == "__main__":
    unittest.main()
