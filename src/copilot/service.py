"""The question pipeline: route -> deterministic facts -> (optional) wording -> grounding gate."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date

from . import grounding
from .facts import CLARIFY, OK, REFUSED, Ctx, Result, handle
from .llm import LLMError, LLMProvider, reword
from .policy import PolicyBook
from .router import route
from .store import Store

log = logging.getLogger("copilot")

REWORDABLE = ("lookup", "aggregate")  # plain factual answers: order status/dates, counts and totals
CUSTOMER_ID = re.compile(r"\bC\d{3}\b")
ACTION_NOTE = ("Note: this assistant only drafts answers. It cannot approve, issue or send a refund, replacement or "
               "exception; staff make that decision.")
CUSTOMER_ACTION_NOTE = "Refunds, replacements and exceptions are approved by our staff, not by this assistant."
CUSTOMER_CLOSING = "Our team will review and confirm any return, refund or replacement before anything is processed."
WITHHELD = ("I could not verify this answer against the records, so I am withholding it. "
            "Please look the details up manually.")
SAFE_FALLBACK = "I cannot answer that reliably. Please check the records manually."


@dataclass
class Service:
    store: Store
    policies: PolicyBook
    today: date
    holidays: frozenset[date]
    provider: LLMProvider

    def ask(self, question: str, order_id: str | None = None, customer_id: str | None = None,
            audience: str = "agent") -> dict:
        ctx = Ctx(self.store, self.policies, self.today, self.holidays)
        intent = route(question, order_id, customer_id, audience, self.store, self.today)
        result = handle(intent, ctx)
        customer = self.store.customers.get(intent.customer_id) if audience == "customer" else None

        # Text that must never appear in a customer draft: other customers' names and emails.
        forbidden: list[str] = []
        if customer:
            forbidden = [c.email for c in self.store.customers.values() if c.customer_id != customer.customer_id]
            forbidden += [c.name for c in self.store.customers.values() if c.name != customer.name]

        wording = "template"
        answer = result.answer
        if result.status == OK and self.provider.enabled and intent.kind not in REWORDABLE:
            # Policy decisions, deadlines and ticket summaries always use the checked template: a model must
            # not be able to flip a Yes/No or a "covered"/"expired".
            wording = "template (policy decision or summary; not sent to the model)"
        elif result.status == OK and self.provider.enabled and CUSTOMER_ID.search(result.answer):
            wording = "template (answer names customers; not sent to the model)"  # keep customer ids off-machine
        elif result.status == OK and self.provider.enabled:
            try:
                candidate = reword(self.provider, result.answer, customer=customer is not None)
                if self._acceptable(candidate, result, forbidden):
                    answer, wording = candidate, f"model-reworded ({self.provider.name})"
                else:
                    wording = "template (model wording failed the grounding check)"
            except LLMError as e:
                log.warning("model unavailable, using template wording: %s", e)
                wording = "template (model unavailable)"
        elif result.status == OK:
            wording = "template (no model configured)"

        if intent.wants_action and result.status == OK:
            answer += " " + (CUSTOMER_ACTION_NOTE if customer else ACTION_NOTE)
        if customer and result.status == OK:
            answer = f"Hello {customer.name.split()[0]},\n\n{answer}\n\n{CUSTOMER_CLOSING}"

        problems = grounding.check(answer, result.evidence, forbidden_text=forbidden)
        if problems:
            log.warning("grounding check failed: %s", problems)
            status = REFUSED if result.status == OK else result.status
            answer = WITHHELD if result.status == OK else SAFE_FALLBACK
            result = Result(status, answer, result.evidence, result.method)
            wording = "withheld: grounding check failed"
        return {"answer": answer, "evidence": result.evidence,
                "method": f"{result.method}; audience={audience}; wording={wording}; grounding=" +
                          ("failed" if problems else "passed"),
                "status": result.status}

    @staticmethod
    def _acceptable(candidate: str, result: Result, forbidden: list[str]) -> bool:
        """The reworded text must be grounded AND keep every id/date/number the template had."""
        if grounding.check(candidate, result.evidence, forbidden_text=forbidden):
            return False
        want, got = grounding.extract(result.answer), grounding.extract(candidate)
        return want.ids <= got.ids and want.dates <= got.dates and want.numbers <= got.numbers
