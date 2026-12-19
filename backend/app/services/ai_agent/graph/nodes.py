from copy import deepcopy
from decimal import Decimal
import logging
import re
from time import perf_counter
from uuid import UUID, uuid5

from langgraph.types import interrupt
from pydantic import ValidationError

from app.services.ai_agent.graph.state import AgentState, active_transactions, ready_for_approval, review_status
from app.services.ai_agent.graph.revision import (
    UnrecognizedRevision, preserve_confirmed_facts, replacement_description, resolve_target,
    review_reply, revise_proposal, target_only, target_positions, verified_revision_text,
)
from app.services.ai_agent.graph.review_actions import ReviewCommand, pending_instruction, resolve_review_command
from app.services.ai_agent.schemas import TRANSACTION_ACTIONS, ResumeAction, ReviewSnapshot, TransactionFacts, ValidationIssue
from app.services.ai_agent.tools import AccountLookup, JournalValidator, ThreadStore
from app.services.ai_agent.journal_references import JournalReferenceLookup, rank_role_candidates
from app.services.ai_agent.llm import ProviderLLM
from app.services.journals import service as journal_service
from app.services.journals.schemas import JournalDraftPayload
from app.services.ai_agent.graph.planning import make_proposal

logger = logging.getLogger(f"uvicorn.error.{__name__}")
_GENERAL_CASH_NAMES = {"kas tunai", "kas", "tunai"}
_GENERAL_CASH_PURPOSES = _GENERAL_CASH_NAMES | {"pembayaran tunai", "penerimaan tunai"}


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
        self.references = references

    def _review_message(self, state: AgentState, messages: list, answer: str, reply: str, **updates) -> AgentState:
        return {
            "messages": [*messages, {"role": "user", "content": answer}, {"role": "assistant", "content": reply}],
            "route": "human_review", "waiting_for_parse": False, "pending_action": None,
            "affected_transaction_ids": [],
            **updates,
        }

    def _validated_revision(self, original: dict, facts: dict, request: str) -> tuple[dict, dict] | str:
        try:
            proposal, facts = revise_proposal(original, facts, request, self.accounts)
        except UnrecognizedRevision:
            intent = self.llm.interpret_revision(request, facts, original)
            if intent.operation in {"question", "out_of_scope"}:
                prompt = "Jelaskan" if intent.operation == "question" else "prompt internal"
                return review_reply(prompt, original)
            proposal, facts = revise_proposal(
                original, facts, verified_revision_text(intent, request), self.accounts,
            )
        self.journals.validate_journal_proposal(proposal)
        return proposal.model_dump(mode="json"), facts

    @staticmethod
    def _apply_revision(target: dict, proposal: dict, facts: dict) -> bool:
        changed = target.get("proposal") != proposal or target["facts"] != facts or target["status"] != "VALID"
        if changed:
            target.update(description=proposal["description"], facts=facts, proposal=proposal,
                          last_valid_proposal=proposal, status="VALID", issues=[], edit_issues=[],
                          question=None, reference_ids=[])
        return changed

    def _revise_review(self, state: AgentState, items: list[dict], target: dict,
                       messages: list, answer: str, request: str) -> AgentState:
        original = target.get("proposal") or target["last_valid_proposal"]
        was_valid = target.get("status") == "VALID"
        if not was_valid and request.casefold().strip(" .") in {"iya", "ya", "benar", "sudah benar"}:
            return self._review_message(state, messages, answer, "Sebutkan koreksi yang diminta agar usulan bisa diperiksa.",
                                        pending_instruction=None, pending_review_text=None)
        try:
            revision = self._validated_revision(original, target["facts"], request)
            if isinstance(revision, str):
                return self._review_message(state, messages, answer, revision,
                                            pending_instruction=None, pending_review_text=None)
            proposal, facts = revision
        except (ValueError, journal_service.JournalValidationError) as exc:
            target.update(proposal=None, issues=[_issue(target, str(exc))],
                          last_valid_proposal=original, status="NEEDS_CORRECTION")
            version = state["proposal_version"] + int(state["status"] != "NEEDS_CORRECTION" or was_valid)
            self.store.sync(state["thread_id"], "NEEDS_CORRECTION", version)
            return self._review_message(
                state, messages, answer, str(exc), transactions=items, proposal_version=version,
                status="NEEDS_CORRECTION", can_approve=False, review_target_id=target["transaction_id"],
                pending_review_text=None, pending_instruction=None,
            )
        changed = self._apply_revision(target, proposal, facts)
        status = review_status(items)
        version = state["proposal_version"] + int(changed)
        self.store.sync(state["thread_id"], status, version)
        return self._review_message(
            state, messages, answer,
            "Usulan transaksi diperbarui. Silakan tinjau kembali." if changed else "Usulan transaksi tetap sama.",
            transactions=items, proposal_version=version, status=status,
            can_approve=status == "READY_FOR_REVIEW" and self.store.can_approve(),
            review_target_id=None, pending_review_text=None, pending_instruction=None,
            affected_transaction_ids=[target["transaction_id"]] if changed else [],
        )

    def _restore_transaction(self, thread_id: str, item: dict) -> None:
        prior = item.pop("status_before_cancellation", "NEEDS_CORRECTION")
        proposal = item.get("proposal") or item.get("last_valid_proposal")
        try:
            if proposal:
                self.journals.validate_journal_proposal(JournalDraftPayload.model_validate(proposal))
            else:
                facts = TransactionFacts.model_validate(item["facts"])
                missing = _missing(facts)
                if missing or prior == "NEEDS_CLARIFICATION":
                    item["status"] = "NEEDS_CLARIFICATION"
                    question = item.get("question") or (_question(missing, facts) if missing else None)
                    item["issues"] = item.get("issues") or [_issue(item, question or "Perjelas fakta transaksi.")]
                    return
                result = self.lookup_and_classify_accounts({"thread_id": thread_id, "transactions": [
                    {**item, "status": "PARSED"},
                ]})["transactions"][0]
                item["candidates"] = result["candidates"]
                item["issues"] = result["issues"] or [_issue(item, "Periksa atau lengkapi usulan sebelum menyetujui.")]
        except (ValueError, journal_service.JournalValidationError) as exc:
            item.update(status="NEEDS_CORRECTION", last_valid_proposal=proposal, proposal=None,
                        issues=[_issue(item, str(exc))])
        else:
            item["status"] = "VALID" if prior == "VALID" and item.get("proposal") else (
                "NEEDS_CLARIFICATION" if prior == "NEEDS_CLARIFICATION" else "NEEDS_CORRECTION")

    def _apply_review_command(self, state: AgentState, items: list[dict], messages: list,
                              answer: str, command: ReviewCommand) -> AgentState:
        if command.question:
            return self._review_message(state, messages, answer, command.question,
                                        pending_instruction=command.pending, pending_review_text=None)
        positions = {item["transaction_id"]: index for index, item in enumerate(items, start=1)}
        indexed = {item["transaction_id"]: item for item in items}
        changes: dict[str, list[str]] = {"cancel_transaction": [], "restore_transaction": [], "revise": []}
        replan = []
        try:
            for operation in command.operations:
                for target_id in operation.transaction_ids:
                    item = indexed[target_id]
                    if operation.action == "cancel_transaction" and item["status"] != "CANCELLED":
                        item.update(status_before_cancellation=item["status"], status="CANCELLED")
                    elif operation.action == "restore_transaction" and item["status"] == "CANCELLED":
                        self._restore_transaction(state["thread_id"], item)
                    elif operation.action == "revise":
                        original = item.get("proposal") or item.get("last_valid_proposal")
                        if item["status"] == "CANCELLED":
                            raise ValueError(f"Pulihkan transaksi {positions[target_id]} sebelum mengubah usulan.")
                        replacement = replacement_description(operation.text)
                        if replacement or not original:
                            if not self._reparse_target(item, operation.text, replacement):
                                raise ValueError(f"Perjelas revisi transaksi {positions[target_id]}.")
                            self._prepare_for_lookup(item)
                            if item["status"] != "PARSED":
                                raise ValueError(item["issues"][0]["message"])
                            replan.append(target_id)
                        else:
                            result = self._validated_revision(original, item["facts"], operation.text)
                            if isinstance(result, str):
                                raise ValueError(result)
                            if not self._apply_revision(item, *result):
                                continue
                    elif operation.action == "continue" and item["status"] == "CANCELLED":
                        raise ValueError(f"Pulihkan transaksi {positions[target_id]} sebelum melanjutkannya.")
                    else:
                        continue
                    changes[operation.action].append(target_id)
        except (ValueError, journal_service.JournalValidationError) as exc:
            # Nothing from the working copy has been published to the checkpoint.
            return self._review_message(state, messages, answer, str(exc),
                                        pending_instruction=None, pending_review_text=None)

        if replan:
            # Keep the accepted batch readable while existing nodes process the working copy.
            return {"review_batch": {"items": items, "changes": changes, "replan": replan, "answer": answer},
                    "route": "lookup_and_classify_accounts", "pending_action": None, "waiting_for_parse": False}
        return self._commit_review_command(state, items, changes, messages, answer)

    def _commit_review_command(self, state: AgentState, items: list[dict], changes: dict[str, list[str]],
                               messages: list, answer: str) -> AgentState:
        positions = {item["transaction_id"]: index for index, item in enumerate(items, start=1)}
        affected = [item["transaction_id"] for item in items
                    if any(item["transaction_id"] in ids for ids in changes.values())]
        status = review_status(items)
        version = state["proposal_version"] + bool(affected)
        replies = []
        for name, label in (("cancel_transaction", "Dibatalkan"), ("restore_transaction", "Dipulihkan"),
                            ("revise", "Diperbarui")):
            if changes[name]:
                numbers = ", ".join(str(positions[target]) for target in changes[name])
                replies.append(f"{label}: transaksi {numbers}.")
        if not affected:
            replies.append("Status transaksi tetap sama.")
        active = active_transactions(items)
        for item in active:
            if item["status"] in {"NEEDS_CLARIFICATION", "NEEDS_CORRECTION"}:
                details = " ".join(issue["message"] for issue in item.get("issues", []))
                if details:
                    replies.append(f"Transaksi {positions[item['transaction_id']]}: {details}")
        if not active:
            replies.append("Semua transaksi dibatalkan. Pulihkan transaksi untuk melanjutkan.")
        elif ready_for_approval(active):
            replies.append("Usulan aktif siap ditinjau.")
        return self._review_message(
            state, messages, answer, " ".join(replies), transactions=items,
            proposal_version=version, status=status,
            can_approve=ready_for_approval(active) and self.store.can_approve(),
            review_target_id=None, pending_instruction=None, pending_review_text=None, review_batch=None,
            affected_transaction_ids=affected,
            review_commit_version=version if affected else None,
        )

    def _reparse_target(self, target: dict, request: str, replacement: str | None = None) -> bool:
        context = {
            "confirmed_facts": target["facts"], "question": target.get("question"),
            "answer": request, "account_roles": target.get("account_roles", []),
        }
        if replacement:
            context = {"confirmed_facts": {"transaction_date": target["facts"].get("transaction_date")},
                       "answer": request}
        parsed = self.llm.parse_transactions(replacement or target["description"], context)
        if parsed.status == "OUT_OF_SCOPE":
            raise ValueError("Saya dapat membantu pencatatan dan revisi jurnal.")
        if len(parsed.transactions) != 1:
            raise ValueError("Perjelas jawaban untuk satu transaksi.")
        revised = parsed.transactions[0]
        facts = preserve_confirmed_facts(context["confirmed_facts"], revised.facts, request)
        roles = [role.model_dump(mode="json") for role in revised.account_roles]
        if (not replacement and facts == target["facts"] and roles == target.get("account_roles", [])
                and revised.status == target.get("parse_status") and revised.question == target.get("question")):
            return False
        if replacement:
            target["description"] = replacement
        if target["proposal"] is not None:
            target["last_valid_proposal"] = deepcopy(target["proposal"])
        target.update(facts=facts, account_roles=roles, question=revised.question, parse_status=revised.status,
                      proposal=None, accounts={}, candidates={}, reference_ids=[],
                      llm_origins=[*target.get("llm_origins", []), dict(self.llm.origin)])
        return True

    @staticmethod
    def _prepare_for_lookup(item: dict) -> None:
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
        target_id = None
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
                return {"status": "CANCELLED", "route": "end", "can_approve": False, "waiting_for_parse": False,
                        "pending_instruction": None, "pending_review_text": None, "affected_transaction_ids": []}
            if action.action not in {"clarify", *TRANSACTION_ACTIONS} or action.proposal_version != state.get("proposal_version", 0):
                raise ValueError("Klarifikasi transaksi atau versinya tidak valid.")
            self.store.verify_action(state["thread_id"], action.proposal_version, action.action)
            pending = state.get("pending_instruction")
            answer = action.answer or ("Batalkan transaksi yang dipilih." if action.action == "cancel_transaction"
                                       else "Pulihkan transaksi yang dipilih.")
            command = resolve_review_command(items, action, pending)
            if command is not None:
                return self._apply_review_command(state, items, messages, answer, command)
            if items and not active_transactions(items):
                return self._review_message(state, messages, answer, "Pulihkan transaksi terlebih dahulu untuk melanjutkan.")
            choosing_target = target_only(answer)
            request = answer
            if choosing_target and pending and pending["proposal_version"] == action.proposal_version:
                request = pending["text"]
            elif choosing_target and state.get("pending_review_text"):
                request = state["pending_review_text"]
            if choosing_target:
                numbers, _ = target_positions(answer, len(items), bare=True)
                if len(numbers) == 1 and 1 <= numbers[0] <= len(items):
                    candidate_id = items[numbers[0] - 1]["transaction_id"]
                    if action.transaction_id in (None, candidate_id):
                        target_id = candidate_id
            else:
                target_id = resolve_target(items, answer, action.transaction_id, state.get("review_target_id"))
            target = next((item for item in items if item["transaction_id"] == target_id), None)
            if target and target["status"] == "CANCELLED":
                return self._review_message(state, messages, answer, "Pulihkan transaksi itu sebelum mengubah usulannya.")
            original = (target.get("proposal") or target.get("last_valid_proposal")) if target else None
            if items and (reply := review_reply(answer, original)):
                return self._review_message(state, messages, answer, reply, pending_instruction=None, pending_review_text=None)
            if target is None and items:
                return self._review_message(
                    state, messages, answer, "Pilih satu transaksi yang ingin diubah, misalnya ‘transaksi kedua’.",
                    pending_review_text=None, review_target_id=None,
                    pending_instruction=pending_instruction(request, action.proposal_version, "revise", [], "target"),
                )
            if target is None:
                parsed = self.llm.parse_transactions(action.answer or "", {"original_text": state["input_text"]})
                state = {**state, "input_text": action.answer or "", "waiting_for_parse": False,
                         "pending_action": None}
                items = []
            else:
                replacement = replacement_description(request)
                if original and not replacement and (request != answer or not choosing_target):
                    return self._revise_review(state, items, target, messages, answer, request)
                if choosing_target and request == answer:
                    issues = target.get("issues", [])
                    prompt = issues[0]["message"] if issues else "Perubahan apa yang ingin Anda terapkan?"
                    return self._review_message(state, messages, answer, prompt, review_target_id=target_id,
                                                pending_instruction=None, pending_review_text=None)
                try:
                    changed_facts = self._reparse_target(target, request, replacement)
                except ValueError as exc:
                    return self._review_message(state, messages, answer, str(exc),
                                                pending_instruction=None, pending_review_text=None)
            messages = [*messages, {"role": "user", "content": answer}]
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
                    "sequence": index + 1,
                    "description": item.description,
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
        for item in active_transactions(items):
            if item["proposal"] is None and (target_id is None or item["transaction_id"] == target_id):
                self._prepare_for_lookup(item)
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
                "pending_review_text": None, "pending_instruction": None, "review_target_id": None,
                "status": "NEEDS_CLARIFICATION", "can_approve": False,
                "affected_transaction_ids": [target_id] if changed_facts else [],
                "proposal_version": version,
                "route": "parse_and_clarify",
            }
        return {
            "transactions": items, "messages": messages,
            "waiting_for_parse": False, "pending_action": None,
            "domain_question": None,
            "target_transaction_id": None,
            "pending_review_text": None, "pending_instruction": None, "review_target_id": None,
            "affected_transaction_ids": [target_id] if changed_facts else [],
            "status": "PROCESSING", "can_approve": False,
            "revision_pending": changed_facts, "route": "lookup_and_classify_accounts",
        }

    def lookup_and_classify_accounts(self, state: AgentState) -> AgentState:
        started = perf_counter()
        batch = state.get("review_batch")
        items = deepcopy(batch["items"] if batch else state["transactions"])
        cache: dict[tuple[str, str], list[dict]] = {}

        def search(query: str, category: str) -> list[dict]:
            query = " ".join(query.casefold().split())
            key = (category, query)
            if key not in cache:
                scoped_search = getattr(self.accounts, "search_role_accounts", None)
                rows = scoped_search(query, category) if scoped_search else self.accounts.search_active_accounts(query)
                data = [row.model_dump(mode="json", exclude_none=True) if hasattr(row, "model_dump") else row
                        for row in rows]
                cache[key] = [row for row in data if row["category"] == category]
            return cache[key]

        for item in items:
            if item["status"] != "PARSED" or batch and item["transaction_id"] not in batch["replan"]:
                continue
            candidates = {}
            issues = []
            facts = item["facts"]
            general_cash = facts.get("payment") == "CASH" and not facts.get("bank_name") and all(
                not (value := facts.get(field)) or value.casefold().strip() in _GENERAL_CASH_NAMES
                for field in ("source_account", "destination_account")
            )
            for role in item["account_roles"]:
                purpose = role["purpose"]
                explicit = re.search(r"\b(?:kode(?:\s+akun)?|akun)\s+#?([0-9][\w.-]{0,19})\b", purpose, re.I)
                if explicit:
                    code = explicit[1]
                    rows = [row for row in search(code, role["category"]) if row["code"].casefold() == code.casefold()]
                    candidates[role["role_id"]] = rows
                    if not rows:
                        issues.append("Kode akun yang disebutkan tidak aktif atau tidak sesuai dengan peran transaksi.")
                    continue
                if general_cash and role["category"] == "ASSET" and " ".join(purpose.casefold().split()) in _GENERAL_CASH_PURPOSES:
                    for label in ("kas tunai", "kas"):
                        rows = [row for row in search(label, "ASSET") if " ".join(row["name"].casefold().split()) == label]
                        if rows:
                            candidates[role["role_id"]] = rows[:8]
                            break
                    if rows:
                        continue
                queries = [purpose]
                if role["category"] == "EXPENSE":
                    queries += [role["purpose"].replace("biaya", "beban"), role["purpose"].replace("beban", "biaya")]
                for field in ("bank_name", "source_account", "destination_account"):
                    value = item["facts"].get(field)
                    if value and value.lower() in role["purpose"].lower():
                        queries.append(value)
                found = {}
                for query in dict.fromkeys(queries):
                    for data in search(query, role["category"]):
                        found.setdefault(data["code"], data)
                if not found:
                    for token in role["purpose"].split()[:8]:
                        if len(token) < 4:
                            continue
                        for data in search(token, role["category"]):
                            found.setdefault(data["code"], data)
                candidates[role["role_id"]] = list(found.values())[:8]
                if not found:
                    issues.append(f"Akun aktif untuk {role['purpose']} tidak ditemukan; periksa CoA atau perjelas akun.")
            item["candidates"] = candidates
            logger.info("AI CoA transaction=%s roles=%d candidates=%d",
                        item["transaction_id"], len(item["account_roles"]),
                        sum(len(rows) for rows in candidates.values()))
            item["issues"] = [_issue(item, message) for message in issues]
            item["status"] = "NEEDS_CORRECTION" if issues else "CLASSIFIED"
        logger.info("AI phase=account_lookup thread=%s transactions=%d searches=%d duration_ms=%.2f",
                    state["thread_id"], len(items), len(cache), (perf_counter() - started) * 1000)
        return {"review_batch": {**batch, "items": items}} if batch else {"transactions": items}

    def form_and_validate_journals(self, state: AgentState) -> AgentState:
        batch = state.get("review_batch")
        items = deepcopy(batch["items"] if batch else state["transactions"])
        action_data = state.get("pending_action")
        changed = bool(state.get("revision_pending"))
        affected = state.get("affected_transaction_ids", [])
        if action_data and action_data["action"] == "edit":
            action = ResumeAction.model_validate(action_data)
            target = next((item for item in items if item["transaction_id"] == action.transaction_id), None)
            if target is None or target["status"] == "CANCELLED":
                raise ValueError("transaction_id tidak dikenal.")
            try:
                # An explicit user edit may replace the AI's account choice. The
                # Journal service still checks active accounts and balance.
                self.journals.validate_journal_proposal(action.proposal)
            except (ValueError, ValidationError, journal_service.JournalValidationError) as exc:
                target["edit_issues"] = [_issue(target, str(exc))]
            else:
                proposal = action.proposal.model_dump(mode="json")
                changed = changed or proposal != target["proposal"] or target["status"] != "VALID"
                affected = [action.transaction_id] if changed else []
                facts = TransactionFacts.model_validate(target["facts"]).model_dump(mode="json")
                corrected_total = sum((Decimal(line.debit) for line in action.proposal.lines), Decimal(0))
                if facts.get("amount") != format(corrected_total, ".2f"):
                    facts["amount"] = format(corrected_total, ".2f")
                    facts["cash_amount"] = None
                facts["transaction_date"] = action.proposal.transaction_date.isoformat()
                target["facts"] = facts
                target["description"] = action.proposal.description
                target["proposal"] = proposal
                target["last_valid_proposal"] = deepcopy(proposal)
                target["issues"] = []
                target["edit_issues"] = []
                target["reference_ids"] = []
                target["status"] = "VALID"
        else:
            for item in items:
                if item["status"] != "CLASSIFIED" or batch and item["transaction_id"] not in batch["replan"]:
                    continue
                proposal = None
                try:
                    item.pop("references", None)  # Older checkpoints can contain examples from the legacy adapter.
                    matches = self.references.find(
                        item["description"], item["facts"], item["account_roles"], item["candidates"],
                    ) if self.references is not None else []
                    examples = [example for _, example in matches]
                    item["reference_ids"] = [str(reference_id) for reference_id, _ in matches]
                    ranked_candidates = rank_role_candidates(item["candidates"], item["account_roles"], examples)
                    plan = self.llm.plan_journal(item["description"], TransactionFacts.model_validate(item["facts"]),
                                                 item["account_roles"], ranked_candidates, examples)
                    item["llm_origins"] = [*item.get("llm_origins", []), dict(self.llm.origin)]
                    if plan.clarification:
                        item["issues"] = [_issue(item, plan.clarification)]
                        item["status"] = "NEEDS_CLARIFICATION"
                        break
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
                break
            planning = [item for item in items if item["status"] == "CLASSIFIED"
                        and (not batch or item["transaction_id"] in batch["replan"])]
            if batch:
                failed = next((item for item in items if item["transaction_id"] in batch["replan"]
                               and item["status"] not in {"CLASSIFIED", "VALID"}), None)
                if failed:
                    details = " ".join(issue["message"] for issue in failed.get("issues", []))
                    return self._review_message(
                        state, state.get("messages", []), batch["answer"],
                        details or "Perjelas revisi agar semua aksi dapat diterapkan.",
                        review_batch=None, pending_instruction=None, pending_review_text=None,
                    )
                if planning:
                    return {"review_batch": {**batch, "items": items}, "route": "form_and_validate_journals"}
                return self._commit_review_command(state, items, batch["changes"], state.get("messages", []), batch["answer"])
            if planning:
                return {"transactions": items, "revision_pending": changed,
                        "route": "form_and_validate_journals"}
        version = state.get("proposal_version", 0)
        if version == 0 or changed:
            version += 1
        status = review_status(items)
        self.store.sync(state["thread_id"], status, version)
        waiting_ids = [item["transaction_id"] for item in items if item["status"] == "NEEDS_CLARIFICATION"]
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
            "review_target_id": waiting_ids[0] if len(waiting_ids) == 1 else None,
            "pending_review_text": None, "pending_instruction": None,
            "affected_transaction_ids": affected,
            "route": "human_review",
        }

    def human_review(self, state: AgentState) -> AgentState:
        items = state["transactions"]
        can_approve = ready_for_approval(active_transactions(items)) and self.store.can_approve()
        snapshot = ReviewSnapshot(
            thread_id=state["thread_id"], proposal_version=state["proposal_version"],
            status=state["status"], can_approve=can_approve,
            transactions=items, messages=state.get("messages", []),
        )
        raw = interrupt({"type": "review", "snapshot": snapshot.model_dump(mode="json")})
        action = ResumeAction.model_validate(raw)
        if action.proposal_version != state["proposal_version"]:
            raise ValueError("Versi usulan sudah berubah.")
        if (action.action == "edit" or action.transaction_id is not None) and not any(
            item["transaction_id"] == action.transaction_id for item in items
        ):
            raise ValueError("transaction_id tidak dikenal.")
        self.store.verify_action(state["thread_id"], action.proposal_version, action.action)
        if action.action == "approve" and not can_approve:
            raise ValueError("Batch belum valid atau pengguna tidak berhak menyetujui.")
        if action.action == "cancel":
            self.store.sync(state["thread_id"], "CANCELLED", state["proposal_version"])
            return {"status": "CANCELLED", "route": "end", "can_approve": False,
                    "pending_instruction": None, "pending_review_text": None, "affected_transaction_ids": [],
                    "review_commit_version": None}
        route = {
            "clarify": "parse_and_clarify",
            "cancel_transaction": "parse_and_clarify",
            "restore_transaction": "parse_and_clarify",
            "edit": "form_and_validate_journals",
            "approve": "save_drafts_and_confirm",
        }[action.action]
        return {
            "pending_action": action.model_dump(mode="json"),
            "target_transaction_id": action.transaction_id,
            "route": route,
            "can_approve": can_approve,
            "affected_transaction_ids": [],
            "review_commit_version": None,
        }

    def save_drafts_and_confirm(self, state: AgentState) -> AgentState:
        approval = ResumeAction.model_validate(state.get("pending_action"))
        if approval.action != "approve" or approval.proposal_version != state["proposal_version"]:
            raise ValueError("Simpan memerlukan persetujuan atas versi usulan terkini.")
        items = state["transactions"]
        active = active_transactions(items)
        if not ready_for_approval(active):
            raise ValueError("Batch belum valid atau tidak memiliki transaksi aktif.")
        ids = [item["transaction_id"] for item in active]
        proposals = [JournalDraftPayload.model_validate(item["proposal"]) for item in active]
        try:
            saved = self.store.save(state["thread_id"], state["proposal_version"], ids, proposals)
        except (ValueError, journal_service.JournalValidationError) as exc:
            updated = deepcopy(items)
            match = re.search(r"Jurnal (\d+)", str(exc))
            index = int(match.group(1)) - 1 if match else 0
            index = max(0, min(index, len(ids) - 1))
            rejected = next(item for item in updated if item["transaction_id"] == ids[index])
            rejected["issues"] = [_issue(rejected, str(exc))]
            rejected["status"] = "NEEDS_CORRECTION"
            version = state["proposal_version"] + 1
            self.store.sync(state["thread_id"], "NEEDS_CORRECTION", version)
            return {
                "transactions": updated, "proposal_version": version,
                "status": "NEEDS_CORRECTION", "can_approve": False,
                "affected_transaction_ids": [rejected["transaction_id"]],
                "route": "human_review",
            }
        return {
            "saved_journals": saved, "status": "DRAFT_SAVED",
            "messages": _message(state, "assistant", "Draf jurnal berhasil disimpan."),
            "route": "end", "can_approve": False,
            "pending_instruction": None, "pending_review_text": None,
            "affected_transaction_ids": ids,
        }
