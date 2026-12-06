"""Policy versions, the rules we apply, and the passages we quote.

The numbers (14/30/45 days, PKR 250 ...) are written in code as `Rule` objects. Each
rule points at the exact policy line that states it. `quote()` fails loudly if that line is
not in the file, so an edited policy cannot silently drift away from the code.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

RETURNS_GLOB = re.compile(r"^returns-policy-v(\d+)\.md$")
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], start=1)}

SHIPPING = "shipping.md"
DAMAGED = "damaged-and-wrong-items.md"
WARRANTY = "warranty.md"
FAQ = "faq.md"


class PolicyError(Exception):
    """No policy applies, or we have no coded rule for the version that does."""


@dataclass(frozen=True)
class PolicyDoc:
    filename: str
    version: str | None
    effective_from: date | None
    text: str

    def lines(self) -> list[str]:
        return [ln.strip().lstrip("-").strip() for ln in self.text.splitlines() if ln.strip()]


@dataclass(frozen=True)
class Quote:
    filename: str
    version: str | None
    effective_from: date | None
    passage: str


def _effective(text: str) -> date | None:
    m = re.search(r"Effective\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if not m or m.group(2).lower() not in MONTHS:
        return None
    return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))


class PolicyBook:
    def __init__(self, texts: dict[str, str]):
        self.docs: dict[str, PolicyDoc] = {}
        for name, text in texts.items():
            m = RETURNS_GLOB.match(name)
            self.docs[name] = PolicyDoc(name, m.group(1) if m else None, _effective(text), text)

    def doc(self, filename: str) -> PolicyDoc:
        if filename not in self.docs:
            raise PolicyError(f"policy file {filename} is not loaded")
        return self.docs[filename]

    def returns_docs(self) -> list[PolicyDoc]:
        """Returns-policy versions, oldest first."""
        docs = [d for d in self.docs.values() if d.version is not None and d.effective_from is not None]
        return sorted(docs, key=lambda d: d.effective_from)

    def returns_for(self, order_date: date) -> PolicyDoc:
        """The returns version in force for an order placed on `order_date` (not today's date)."""
        in_force = [d for d in self.returns_docs() if d.effective_from <= order_date]
        if not in_force:
            raise PolicyError(f"no returns policy was in force on {order_date}")
        return in_force[-1]

    def applies_to(self, doc: PolicyDoc) -> str:
        """Human description of which orders a returns version covers, derived from the files."""
        docs = self.returns_docs()
        later = [d for d in docs if d.effective_from > doc.effective_from]
        if later:
            return f"orders placed from {doc.effective_from} to before {later[0].effective_from}"
        return f"orders placed on or after {doc.effective_from}"

    def quote(self, filename: str, needle: str) -> Quote:
        doc = self.doc(filename)
        hits = [ln for ln in doc.lines() if needle in ln]
        if len(hits) != 1:
            raise PolicyError(f"{filename}: expected exactly one line containing {needle!r}, found {len(hits)}")
        return Quote(filename, doc.version, doc.effective_from, hits[0])


@dataclass(frozen=True)
class ReturnRules:
    """What one returns-policy version says, with the line that says it."""
    window_days: dict[str, int]  # tier -> days
    fee: dict[str, int]  # tier -> PKR deducted from the refund
    refund_business_days: int
    window_needle: str
    day0_needle: str
    fee_needle: str
    refund_needle: str
    final_sale_needle: str = "Final-sale (clearance) items cannot be returned"
    cod_needle: str | None = None


RETURN_RULES: dict[str, ReturnRules] = {
    "1": ReturnRules(
        window_days={"Standard": 14, "Gold": 14}, fee={"Standard": 250, "Gold": 250}, refund_business_days=10,
        window_needle="You can request a return within 14 calendar days",
        day0_needle="The delivery date is day 0",
        fee_needle="Return shipping costs PKR 250",
        refund_needle="We refund to the original payment method within 10 business days"),
    "2": ReturnRules(
        window_days={"Standard": 30, "Gold": 45}, fee={"Standard": 250, "Gold": 0}, refund_business_days=5,
        window_needle="Standard customers can request a return within 30 calendar days",
        day0_needle="The delivery date is day 0",
        fee_needle="Return shipping is free for Gold customers",
        refund_needle="We refund to the original payment method within 5 business days",
        cod_needle="Cash-on-delivery orders are refunded by bank transfer"),
}


def return_rules(doc: PolicyDoc) -> ReturnRules:
    rules = RETURN_RULES.get(doc.version or "")
    if rules is None:
        raise PolicyError(f"returns policy version {doc.version} has no coded rules; needs a human review")
    return rules


# Shipping rules (shipping.md)
STANDARD_DAYS = (3, 5)
EXPRESS_DAYS = (1, 2)
STANDARD_FEE = 250
EXPRESS_FEE = 600
FREE_SHIPPING_FROM = 5000
DAMAGE_REPORT_DAYS = 7
