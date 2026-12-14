from copy import deepcopy
import logging
import re
from uuid import UUID, uuid5

from langgraph.types import interrupt
from pydantic import ValidationError

from app.services.ai_agent.graph.state import AgentState
from app.services.ai_agent.schemas import ResumeAction, ReviewSnapshot, TransactionFacts, ValidationIssue
from app.services.ai_agent.tools import AccountLookup, JournalValidator, ThreadStore
from app.services.ai_agent.journal_references import JournalReferenceLookup
from app.services.ai_agent.llm import ProviderLLM
from app.services.journals import service as journal_service
from app.services.journals.schemas import JournalDraftPayload
from app.services.ai_agent.graph.planning import make_proposal

logger = logging.getLogger(__name__)


def _message(state: AgentState, role: str, content: str) -> list[dict[str, str]]:
    return [*state.get("messages", []), {"role": role, "content": content}]


def _missing(facts: TransactionFacts) -> list[str]:
    missing = []
    if facts.transaction_date is None:
        missing.append("tanggal transaksi")
    if facts.amount is None:
        missing.append("nominal")
    return missing


def _question(missing: list[str], facts: TransactionFacts) -> str:
    questions = {
        "tanggal transaksi": "Tanggal transaksi atau tanggal pembayaran/penerimaan ini kapan?",
        "nominal": "Berapa total nilai transaksinya?",
    }
    return " ".join(questions[field] for field in missing)


def _issue(item: dict, message: str) -> dict:
    match = re.search(r"baris (\d+)", message, re.IGNORECASE)
    return ValidationIssue(
        transaction_id=item["transaction_id"],
        message=message,
        line_index=int(match.group(1)) if match else None,
    ).model_dump(mode="json")


class AgentNodes:
    def __init__(self, llm: ProviderLLM | None, accounts: AccountLookup, journals: JournalValidator, store: ThreadStore, references: JournalReferenceLookup | None = None):
        self.llm = llm
        self.accounts = accounts
        self.journals = journals
        self.store = store
        self.references = references or JournalReferenceLookup()

    def input_domain_guard(self, state: AgentState) -> AgentState:
        thread_id = state["thread_id"]
        self.store.ensure(thread_id, state["input_text"])
        if state.get("waiting_for_domain"):
            raw = interrupt({
                "type": "domain_clarification",
                "question": state["domain_question"],
                "proposal_version": state.get("proposal_version", 0),
            })
            action = ResumeAction.model_validate(raw)
            if action.action == "cancel" and action.proposal_version == state.get("proposal_version", 0):
                self.store.verify_action(thread_id, action.proposal_version, action.action)
                self.store.sync(thread_id, "CANCELLED", action.proposal_version)
                return {"status": "CANCELLED", "route": "end", "can_approve": False, "waiting_for_domain": False}
            if action.action != "clarify" or action.transaction_id or action.proposal_version != state.get("proposal_version", 0):
                raise ValueError("Klarifikasi sesi atau versinya tidak valid.")
            self.store.verify_action(thread_id, action.proposal_version, action.action)
            text = action.answer or ""
            messages = _message(state, "user", action.answer or "")
        else:
            text = state["input_text"]
            messages = _message(state, "user", text)
        decision = self.llm.classify_domain(text)
        if decision.outcome == "AMBIGUOUS":
            question = decision.response or "Transaksi apa yang ingin dicatat?"
            self.store.sync(thread_id, "NEEDS_CLARIFICATION", state.get("proposal_version", 0))
            return {
                "messages": [*messages, {"role": "assistant", "content": question}],
                "domain_question": question,
                "waiting_for_domain": True,
                "status": "NEEDS_CLARIFICATION",
                "can_approve": False,
                "route": "input_domain_guard",
            }
        if decision.outcome == "OUT_OF_SCOPE":
            response = decision.response or "Permintaan di luar cakupan pencatatan transaksi."
            self.store.sync(thread_id, "CANCELLED", state.get("proposal_version", 0))
            return {
                "messages": [*messages, {"role": "assistant", "content": response}],
                "closure_reason": "OUT_OF_SCOPE",
                "status": "CANCELLED",
                "can_approve": False,
                "waiting_for_domain": False,
                "route": "end",
            }
        self.store.sync(thread_id, "PROCESSING", state.get("proposal_version", 0))
        return {
            "input_text": text,
            "messages": messages,
            "waiting_for_domain": False,
            "domain_question": None,
            "status": "PROCESSING",
            "route": "parse_and_clarify",
        }

    def parse_and_clarify(self, state: AgentState) -> AgentState:
        items = deepcopy(state.get("transactions", []))
        messages = state.get("messages", []) or _message(state, "user", state["input_text"])
        action_data = state.get("pending_action")
        changed_facts = False
        if state.get("waiting_for_parse"):
            raw = interrupt({
                "type": "transaction_clarification",
                "transactions": items,
                "proposal_version": state.get("proposal_version", 0),
            })
            action_data = ResumeAction.model_validate(raw).model_dump(mode="json")
        if action_data:
            action = ResumeAction.model_validate(action_data)
            if action.action == "cancel" and action.proposal_version == state.get("proposal_version", 0):
                self.store.verify_action(state["thread_id"], action.proposal_version, action.action)
                self.store.sync(state["thread_id"], "CANCELLED", action.proposal_version)
                return {"status": "CANCELLED", "route": "end", "can_approve": False, "waiting_for_parse": False}
            if action.action != "clarify" or action.proposal_version != state.get("proposal_version", 0):
                raise ValueError("Klarifikasi transaksi atau versinya tidak valid.")
            self.store.verify_action(state["thread_id"], action.proposal_version, action.action)
            target = next((item for item in items if item["transaction_id"] == action.transaction_id), None)
            if target is None and items:
                raise ValueError("transaction_id tidak dikenal.")
            if target is None:
                parsed = self.llm.parse_transactions(action.answer or "", {"original_text": state["input_text"]})
                state = {**state, "input_text": action.answer or "", "waiting_for_parse": False,
                         "pending_action": None}
                items = []
            else:
                parsed = self.llm.parse_transactions(target.get("source_description", target["description"]), {
                "confirmed_facts": target["facts"], "question": target.get("question"),
                "answer": action.answer, "account_roles": target.get("account_roles", []),
                })
                if len(parsed.transactions) != 1:
                    raise ValueError("Klarifikasi harus menghasilkan tepat satu transaksi.")
                revised = parsed.transactions[0]
                revised_facts = revised.facts.model_dump(mode="json")
                target["last_clarification"] = action.answer or ""
                changed_facts = (revised_facts != target["facts"] or
                                 [role.model_dump() for role in revised.account_roles] != target.get("account_roles", []) or
                                 revised.status != target.get("parse_status"))
                if changed_facts:
                    target["facts"] = revised_facts
                    target["account_roles"] = [role.model_dump(mode="json") for role in revised.account_roles]
                    target["question"] = revised.question
                    target["parse_status"] = revised.status
                    if target["proposal"] is not None:
                        target["last_valid_proposal"] = deepcopy(target["proposal"])
                    target["proposal"] = None
                    target["accounts"] = {}
                    target["candidates"] = {}
                    target["llm_origins"] = [*target.get("llm_origins", []), dict(self.llm.origin)]
            messages = [*messages, {"role": "user", "content": action.answer or ""}]
        if not items:
            parsed = parsed if action_data else self.llm.parse_transactions(state["input_text"])
            if parsed.status == "OUT_OF_SCOPE":
                response = parsed.response or "Permintaan di luar cakupan penyusunan jurnal."
                self.store.sync(state["thread_id"], "CANCELLED", state.get("proposal_version", 0))
                return {"messages": [*messages, {"role": "assistant", "content": response}],
                        "closure_reason": "OUT_OF_SCOPE", "status": "CANCELLED", "route": "end", "can_approve": False}
            if not parsed.transactions:
                question = parsed.response or "Transaksi apa yang ingin dicatat?"
                self.store.sync(state["thread_id"], "NEEDS_CLARIFICATION", 0)
                return {"messages": [*messages, {"role": "assistant", "content": question}],
                        "domain_question": question, "status": "NEEDS_CLARIFICATION",
                        "waiting_for_parse": True, "route": "parse_and_clarify", "can_approve": False}
            items = [
                {
                    "transaction_id": str(uuid5(UUID(state["thread_id"]), f"transaction-{index}")),
                    "description": item.description,
                    "source_description": item.description,
                    "facts": item.facts.model_dump(mode="json"),
                    "account_roles": [role.model_dump(mode="json") for role in item.account_roles],
                    "parse_status": item.status,
                    "question": item.question,
                    "status": "PARSED",
                    "accounts": {},
                    "candidates": {},
                    "proposal": None,
                    "last_valid_proposal": None,
                    "issues": [],
                    "edit_issues": [],
                    "llm_origins": [dict(self.llm.origin)],
                }
                for index, item in enumerate(parsed.transactions)
            ]
            logger.info("AI parse status=%s transactions=%d roles=%d provider=%s",
                        parsed.status, len(items), sum(len(item["account_roles"]) for item in items),
                        getattr(self.llm, "origin", None))
        for item in items:
            if item["proposal"] is None:
                facts = TransactionFacts.model_validate(item["facts"])
                missing = _missing(facts)
                question = item.get("question") or (_question(missing, facts) if missing else None)
                if item.get("parse_status") == "NEEDS_CLARIFICATION" or missing:
                    item["issues"] = [_issue(item, question or "Perjelas fakta transaksi yang menentukan jurnal.")]
                    item["status"] = "NEEDS_CLARIFICATION"
                elif not item.get("account_roles"):
                    item["issues"] = [_issue(item, "Fakta cukup, tetapi rencana peran akun kosong.")]
                    item["status"] = "NEEDS_CORRECTION"
                else:
                    item["issues"] = []
                    item["status"] = "PARSED"
        questions = [
            (f"Transaksi {index} ({' '.join(item['description'].split())[:120]}): " if len(items) > 1 else "")
            + item["issues"][0]["message"]
            for index, item in enumerate(items, 1) if item["status"] == "NEEDS_CLARIFICATION"
        ]
        if questions:
            messages = [*messages, {"role": "assistant", "content": "\n".join(questions)}]
        ready = any(
            item["status"] in {"PARSED", "CLASSIFIED", "VALID", "NEEDS_CORRECTION"}
            for item in items
        )
        if not ready:
            version = state.get("proposal_version", 0) + int(changed_facts)
            self.store.sync(state["thread_id"], "NEEDS_CLARIFICATION", version)
            return {
                "transactions": items, "messages": messages,
                "waiting_for_parse": True, "pending_action": None,
                "status": "NEEDS_CLARIFICATION", "can_approve": False,
                "proposal_version": version,
                "route": "parse_and_clarify",
            }
        return {
            "transactions": items, "messages": messages,
            "waiting_for_parse": False, "pending_action": None,
            "target_transaction_id": None,
            "status": "PROCESSING", "can_approve": False,
            "revision_pending": changed_facts, "route": "lookup_and_classify_accounts",
        }

    def lookup_and_classify_accounts(self, state: AgentState) -> AgentState:
        items = deepcopy(state["transactions"])
        for item in items:
            if item["status"] != "PARSED":
                continue
            references = self.references.find(item["description"], self.accounts)
            item["references"] = references
            candidates = {}
            issues = []
            for role in item["account_roles"]:
                queries = [role["purpose"]]
                if role["category"] == "EXPENSE":
                    queries += [role["purpose"].replace("biaya", "beban"), role["purpose"].replace("beban", "biaya")]
                for field in ("bank_name", "source_account", "destination_account"):
                    value = item["facts"].get(field)
                    if value and value.lower() in role["purpose"].lower():
                        queries.append(value)
                found = {}
                for query in dict.fromkeys(queries):
                    for row in self.accounts.search_active_accounts(query):
                        data = row.model_dump(mode="json") if hasattr(row, "model_dump") else row
                        if data["category"] == role["category"]:
                            found[data["code"]] = data
                if not found:
                    for token in role["purpose"].split():
                        if len(token) < 4:
                            continue
                        for row in self.accounts.search_active_accounts(token):
                            data = row.model_dump(mode="json") if hasattr(row, "model_dump") else row
                            if data["category"] == role["category"]:
                                found[data["code"]] = data
                candidates[role["role_id"]] = list(found.values())
                if not found:
                    issues.append(f"Akun aktif untuk {role['purpose']} tidak ditemukan; periksa CoA atau perjelas akun.")
            item["candidates"] = candidates
            logger.info("AI CoA transaction=%s roles=%d candidates=%d",
                        item["transaction_id"], len(item["account_roles"]),
                        sum(len(rows) for rows in candidates.values()))
            item["issues"] = [_issue(item, message) for message in issues]
            item["status"] = "NEEDS_CORRECTION" if issues else "CLASSIFIED"
        return {"transactions": items}

    def form_and_validate_journals(self, state: AgentState) -> AgentState:
        items = deepcopy(state["transactions"])
        action_data = state.get("pending_action")
        changed = bool(state.get("revision_pending"))
        if action_data and action_data["action"] == "edit":
            action = ResumeAction.model_validate(action_data)
            target = next((item for item in items if item["transaction_id"] == action.transaction_id), None)
            if target is None:
                raise ValueError("transaction_id tidak dikenal.")
            try:
                # An explicit user edit may replace the AI's account choice. The
                # Journal service still checks active accounts and balance.
                self.journals.validate_journal_proposal(action.proposal)
            except (ValueError, ValidationError, journal_service.JournalValidationError) as exc:
                target["edit_issues"] = [_issue(target, str(exc))]
            else:
                proposal = action.proposal.model_dump(mode="json")
                changed = changed or proposal != target["proposal"]
                from decimal import Decimal
                facts = TransactionFacts.model_validate(target["facts"]).model_dump(mode="json")
                corrected_total = sum((Decimal(line.debit) for line in action.proposal.lines), Decimal(0))
                if facts.get("amount") != format(corrected_total, ".2f"):
                    facts["amount"] = format(corrected_total, ".2f")
                    facts["cash_amount"] = None
                facts["transaction_date"] = action.proposal.transaction_date.isoformat()
                target["facts"] = facts
                target["proposal"] = proposal
                target["last_valid_proposal"] = deepcopy(proposal)
                target["issues"] = []
                target["edit_issues"] = []
                target["status"] = "VALID"
        else:
            for item in items:
                if item["status"] != "CLASSIFIED":
                    continue
                proposal = None
                try:
                    plan = self.llm.plan_journal(item["description"], TransactionFacts.model_validate(item["facts"]),
                                                 item["account_roles"], item["candidates"], item.get("references", []))
                    item["llm_origins"] = [*item.get("llm_origins", []), dict(self.llm.origin)]
                    if plan.clarification:
                        item["issues"] = [_issue(item, plan.clarification)]
                        item["status"] = "NEEDS_CLARIFICATION"
                        continue
                    proposal = make_proposal(item, plan)
                    item["reasoning"] = plan.reasoning
                    self.journals.validate_journal_proposal(proposal)
                    logger.info("AI validation transaction=%s result=valid", item["transaction_id"])
                except (ValueError, ValidationError, KeyError, journal_service.JournalValidationError) as exc:
                    logger.info("AI validation transaction=%s result=invalid", item["transaction_id"])
                    item["issues"] = [_issue(item, str(exc))]
                    item["status"] = "NEEDS_CORRECTION"
                else:
                    data = proposal.model_dump(mode="json")
                    changed = changed or data != item["proposal"]
                    item["proposal"] = data
                    item["last_valid_proposal"] = deepcopy(data)
                    item["issues"] = []
                    item["status"] = "VALID"
        version = state.get("proposal_version", 0)
        if version == 0 or changed:
            version += 1
        status = (
            "READY_FOR_REVIEW" if items and all(item["status"] == "VALID" for item in items)
            else "NEEDS_CLARIFICATION" if any(item["status"] == "NEEDS_CLARIFICATION" for item in items)
            else "NEEDS_CORRECTION"
        )
        self.store.sync(state["thread_id"], status, version)
        return {
            "transactions": items, "proposal_version": version,
            "status": status, "pending_action": None,
            "can_approve": status == "READY_FOR_REVIEW" and self.store.can_approve(),
            "messages": _message(
                state, "assistant",
                "Usulan jurnal siap ditinjau." if status == "READY_FOR_REVIEW"
                else "Beberapa transaksi masih memerlukan klarifikasi atau koreksi.",
            ),
            "revision_pending": False, "retry_count": 0,
            "target_transaction_id": None,
            "route": "human_review",
        }

    def human_review(self, state: AgentState) -> AgentState:
        items = state["transactions"]
        can_approve = bool(items) and all(item["status"] == "VALID" and item["proposal"] for item in items) and self.store.can_approve()
        snapshot = ReviewSnapshot(
            thread_id=state["thread_id"], proposal_version=state["proposal_version"],
            status=state["status"], can_approve=can_approve,
            transactions=items, messages=state.get("messages", []),
        )
        raw = interrupt({"type": "review", "snapshot": snapshot.model_dump(mode="json")})
        action = ResumeAction.model_validate(raw)
        if action.proposal_version != state["proposal_version"]:
            raise ValueError("Versi usulan sudah berubah.")
        if action.action in {"clarify", "edit"} and not any(
            item["transaction_id"] == action.transaction_id for item in items
        ):
            raise ValueError("transaction_id tidak dikenal.")
        if action.action == "clarify" and not action.transaction_id:
            raise ValueError("Klarifikasi review memerlukan transaction_id.")
        self.store.verify_action(state["thread_id"], action.proposal_version, action.action)
        if action.action == "approve" and not can_approve:
            raise ValueError("Batch belum valid atau pengguna tidak berhak menyetujui.")
        if action.action == "cancel":
            self.store.sync(state["thread_id"], "CANCELLED", state["proposal_version"])
            return {"status": "CANCELLED", "route": "end", "can_approve": False}
        route = {
            "clarify": "parse_and_clarify",
            "edit": "form_and_validate_journals",
            "approve": "save_drafts_and_confirm",
        }[action.action]
        return {
            "pending_action": action.model_dump(mode="json"),
            "target_transaction_id": action.transaction_id,
            "route": route,
            "can_approve": can_approve,
        }

    def save_drafts_and_confirm(self, state: AgentState) -> AgentState:
        items = state["transactions"]
        ids = [item["transaction_id"] for item in items]
        proposals = [JournalDraftPayload.model_validate(item["proposal"]) for item in items]
        try:
            saved = self.store.save(state["thread_id"], state["proposal_version"], ids, proposals)
        except (ValueError, journal_service.JournalValidationError) as exc:
            updated = deepcopy(items)
            match = re.search(r"Jurnal (\d+)", str(exc))
            index = int(match.group(1)) - 1 if match else 0
            index = max(0, min(index, len(updated) - 1))
            updated[index]["issues"] = [_issue(updated[index], str(exc))]
            updated[index]["status"] = "NEEDS_CORRECTION"
            version = state["proposal_version"] + 1
            self.store.sync(state["thread_id"], "NEEDS_CORRECTION", version)
            return {
                "transactions": updated, "proposal_version": version,
                "status": "NEEDS_CORRECTION", "can_approve": False,
                "route": "human_review",
            }
        return {
            "saved_journals": saved, "status": "DRAFT_SAVED",
            "messages": _message(state, "assistant", "Draf jurnal berhasil disimpan."),
            "route": "end", "can_approve": False,
        }
