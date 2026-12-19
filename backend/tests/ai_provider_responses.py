"""Anonymous SDK responses. Production adapters, tool binding and parsers stay real."""

from contextlib import ExitStack
from datetime import datetime
import json
import re
from types import SimpleNamespace
from unittest.mock import patch

from app.core.config import Settings
from app.services.ai_agent.schemas import TransactionFacts


def make_settings(**overrides):
    values = dict(jwt_access_secret="a" * 32, jwt_refresh_secret="b" * 32,
                  ai_default_model_key="gemini",
                  google_api_key="offline-google", openai_api_key="offline-openai", xai_api_key="offline-xai",
                  ai_model_combinations=[{"model_key": "gabungan", "label": "Gemini + GPT",
                                          "default_model_key": "gemini", "models_by_node": {
                                              "form_and_validate_journals": "gpt"}}])
    return Settings(_env_file=None, **(values | overrides))


def _amounts(text):
    matches = re.findall(r"\b(?:Rp\s*([\d.,]+)(?:\s+(ribu|juta)\b)?|([\d.,]+)\s+(ribu|juta)\b)", text, re.I)
    return [TransactionFacts(amount=f"{rupiah or bare} {rupiah_unit or bare_unit}").amount
            for rupiah, rupiah_unit, bare, bare_unit in matches]


def _facts(text, previous=None):
    data = dict(previous or {"kind": "UNKNOWN", "transaction_date": None,
                             "amount": None, "cash_amount": None, "payment": None, "bank_name": None})
    lower = text.lower()
    amounts = _amounts(text)
    for word, kind in (("peralatan", "EQUIPMENT"), ("listrik", "ELECTRICITY"),
                       ("pendapatan", "REVENUE"), ("penjualan makanan", "FOOD_SALES")):
        if word in lower:
            data["kind"] = kind
    matched = re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
    if matched:
        data["transaction_date"] = matched.group()
    elif named := re.search(r"\b\d{1,2}\s+November\s+\d{4}\b", text, re.I):
        data["transaction_date"] = datetime.strptime(named.group(), "%d %B %Y").date().isoformat()
    had_amount = data["amount"] is not None
    if not had_amount and amounts:
        data["amount"] = amounts[0]
    if "tunai" in lower:
        data["payment"] = "CASH"
    elif "transfer" in lower or "bank" in lower:
        data["payment"] = "BANK"
    elif "utang" in lower or "belum dibayar" in lower:
        data["payment"] = "PAYABLE"
    if "bca" in lower:
        data["bank_name"] = "BCA"
    if data["kind"] == "EQUIPMENT" and data["payment"] in {"CASH", "BANK"} and amounts and (had_amount or len(amounts) > 1):
        data["cash_amount"] = amounts[-1]
    return data


def _transaction(text, context=None):
    context = context or {}
    answer = context.get("answer", "")
    prior = context.get("confirmed_facts")
    facts = _facts(answer, {**prior, "kind": _facts(text)["kind"]}) if prior and answer else _facts(text)
    kind = facts.pop("kind", None)
    if kind is None:
        # The production schema stores facts and roles, rather than template kinds.
        kind = _facts(text)["kind"]
    roles = []
    if kind in {"EQUIPMENT", "ELECTRICITY", "REVENUE", "FOOD_SALES"}:
        name, category = {
            "EQUIPMENT": ("peralatan", "ASSET"), "ELECTRICITY": ("beban listrik", "EXPENSE"),
            "REVENUE": ("pendapatan jasa", "REVENUE"),
            "FOOD_SALES": ("penjualan makanan", "REVENUE"),
        }[kind]
        roles.append({"role_id": "main", "purpose": name, "category": category})
        if facts["payment"] in {"CASH", "BANK"}:
            roles.append({"role_id": "funds", "purpose": (facts.get("bank_name") or "bank")
                          if facts["payment"] == "BANK" else "kas", "category": "ASSET"})
        if facts["payment"] == "PAYABLE" or facts.get("cash_amount"):
            roles.append({"role_id": "payable", "purpose": "utang", "category": "LIABILITY"})
    question = None
    if kind == "UNKNOWN":
        question = "Transaksi tunai untuk kegiatan apa?"
    elif not facts["amount"]:
        question = "Berapa total nilai transaksinya?"
    elif not facts["payment"]:
        question = "Transaksi dibayar dengan cara apa?"
    return {"description": text, "facts": facts, "account_roles": roles,
            "status": "NEEDS_CLARIFICATION" if question else "PARSED", "question": question}


def _walk(value):
    if hasattr(value, "model_dump"):
        value = value.model_dump(exclude_none=True)
    yield value
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item)


class SDKResponses(ExitStack):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.failures = []
        self.invalid_account = False
        self.invalid_output = False
        self.on_call = None

    def __enter__(self):
        super().__enter__()
        # Observe production retry scheduling without delaying offline tests.
        self.retry_sleeps = self.enter_context(patch("app.services.ai_agent.llm.sleep"))
        self.enter_context(patch("google.genai.models.Models.generate_content", side_effect=self.google))
        self.enter_context(patch("openai.resources.chat.completions.Completions.create", side_effect=self.openai))
        return self

    def response(self, request, tool_name):
        self.calls.append(request)
        if self.on_call:
            self.on_call(request)
        if self.failures:
            raise self.failures.pop(0)
        payloads = []
        for value in _walk(request):
            if isinstance(value, dict) and "role" in value and "accounts" in value:
                payloads.append(value)
            if isinstance(value, str) and value.startswith("{"):
                try:
                    parsed = json.loads(value)
                except ValueError:
                    continue
                if isinstance(parsed, dict):
                    payloads.append(parsed)
        data = next(row for row in payloads if any(key in row for key in ("text", "facts", "candidate")))
        if tool_name == "search_active_accounts":
            if any("accounts" in row and "role" in row for row in payloads):
                return []
            return [(tool_name, {"role": role, "query": query}) for role, query in data["roles"].items()]
        if self.invalid_output:
            return [(tool_name, {"unexpected": True})]
        if tool_name == "DomainDecision":
            text = data["text"].lower()
            result = {"outcome": "IN_SCOPE", "response": None}
            if "cuaca" in text:
                result = {"outcome": "OUT_OF_SCOPE", "response": "Saya membantu transaksi akuntansi."}
            elif text == "catat ini":
                result = {"outcome": "AMBIGUOUS", "response": "Transaksi apa?"}
        elif tool_name == "ParsedBatch":
            context = data.get("context") or {}
            lower = (context.get("answer") or data["text"]).lower()
            if "cuaca" in lower:
                result = {"status": "OUT_OF_SCOPE", "response": "Saya hanya membantu transaksi akuntansi."}
            elif lower == "catat ini":
                result = {"status": "NEEDS_CLARIFICATION", "response": "Transaksi apa?"}
            else:
                result = {"transactions": [_transaction(part, context)
                                           for part in re.split(r"[\n;]+", data["text"]) if part.strip()]}
        elif tool_name == "JournalPlan":
            incoming = any(role["category"] == "REVENUE" for role in data["account_roles"])
            split = bool(data["facts"].get("cash_amount"))
            lines = []
            for role in data["account_roles"]:
                key = role["role_id"]
                lines.append({"role_id": key, "account_code": "9999" if self.invalid_account else data["candidates"][key][0]["code"],
                              "side": "DEBIT" if (key == "main") != incoming else "CREDIT",
                              "amount_source": {"funds": "paid", "payable": "remainder"}.get(key, "total")
                              if split else "total"})
            result = {"lines": sorted(lines, key=lambda line: line["side"] != "DEBIT")}
        elif tool_name == "RevisionIntent":
            result = {"operation": "description", "value": data["text"].split("‘", 1)[1].rstrip("’")}
        elif tool_name == "TransactionFacts":
            result = _facts(data["answer"], data["facts"])
        elif tool_name == "AccountChoices":
            rows_by_role = {}
            for row in payloads:
                if "role" in row and "accounts" in row:
                    rows_by_role[row["role"]] = row["accounts"]
            selections = []
            for role in data["roles"]:
                rows = rows_by_role.get(role, [])
                code = rows[0]["code"] if len(rows) == 1 else None
                selections.append({"role": role, "code": "9999" if self.invalid_account else code})
            result = {"selections": selections, "clarification": "Pilih akun aktif yang sesuai."}
        elif tool_name == "JournalDraftPayload":
            result = data["candidate"]
        else:
            raise AssertionError(f"Unexpected schema {tool_name}")
        return [(tool_name, result)]

    def openai(self, **request):
        name = request["tools"][0]["function"]["name"]
        calls = self.response(request, name)
        message = {"role": "assistant", "content": ""}
        if calls:
            message["tool_calls"] = [{"id": f"call-{len(self.calls)}-{index}", "type": "function",
                                       "function": {"name": name, "arguments": json.dumps(args)}}
                                      for index, (name, args) in enumerate(calls)]
        payload = {"id": "offline", "model": request["model"], "object": "chat.completion",
                   "choices": [{"index": 0, "finish_reason": "tool_calls" if calls else "stop", "message": message}]}
        return SimpleNamespace(parse=lambda: payload, headers={})

    def google(self, **request):
        from google.genai import types
        declarations = [row for row in _walk(request["config"]) if isinstance(row, dict) and "function_declarations" in row]
        name = declarations[0]["function_declarations"][0]["name"]
        calls = self.response(request, name)
        parts = [types.Part(function_call=types.FunctionCall(name=name, args=args, id=f"call-{len(self.calls)}-{index}"))
                 for index, (name, args) in enumerate(calls)] if calls else [types.Part(text="Hasil tool telah dibaca.")]
        return types.GenerateContentResponse(candidates=[types.Candidate(
            content=types.Content(role="model", parts=parts), finish_reason="STOP")])
