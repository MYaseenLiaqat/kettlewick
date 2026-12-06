"""Derives every expected answer for the evaluation set straight from the CSV and policy files.

Independence rules:
  * only the standard library is used; nothing is imported from src/copilot;
  * no model output and no /ask output is read here;
  * the business-day and date arithmetic below is written separately from the service's.

Run:  python eval/expected.py        (rewrites eval/questions.json and eval/expected.json)

Each expected item carries:
  must_num   numbers that must appear as whole numbers in the answer (commas ignored)
  must_text  exact strings (ids, ISO dates, words) that must appear
  must_re    patterns that must match (used for the Yes/No wording and policy statements)
  must_not_re patterns that must not match
  starts     'Yes' or 'No' the answer must begin with
  tickets    expected open-ticket ids and each ticket's need (read by hand from tickets.csv)
  status     expected API status
  gold       the CSV rows / policy lines the answer must rest on (used by the retrieval experiment)
  derivation the filter and the arithmetic, in words, with the values that were found
"""
from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "kettlewick" / "data"
POLICIES = ROOT / "kettlewick" / "policies"
TODAY = date(2026, 11, 30)  # the assignment's "today"
V2_FROM = date(2026, 7, 1)  # returns policy v2 applies to orders placed on or after this date


def rows(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


ORDERS, CUSTOMERS, RETURNS = rows("orders.csv"), rows("customers.csv"), rows("returns.csv")
TICKETS, PRODUCTS, ITEMS = rows("tickets.csv"), rows("products.csv"), rows("order_items.csv")


def order(oid: str) -> dict:
    (o,) = [r for r in ORDERS if r["order_id"] == oid]
    return o


def customer(cid: str) -> dict:
    (c,) = [r for r in CUSTOMERS if r["customer_id"] == cid]
    return c


def d(s: str) -> date:
    return date.fromisoformat(s)


def add_business_days(start: date, n: int) -> date:
    """Business days are Monday to Saturday (shipping.md). No holiday list is supplied."""
    cur = start
    while n > 0:
        cur += timedelta(days=1)
        if cur.weekday() != 6:  # 6 = Sunday
            n -= 1
    return cur


def policy_line(filename: str, fragment: str) -> tuple[str, int]:
    """Key of the single policy line containing `fragment` (line number, 1-based)."""
    hits = [i for i, ln in enumerate((POLICIES / filename).read_text(encoding="utf-8").splitlines(), 1) if fragment in ln]
    assert len(hits) == 1, (filename, fragment, hits)
    return f"policy:{filename}:L{hits[0]}", hits[0]


def last_day(oid: str) -> tuple[date, int, str, str]:
    """(last day to ask, days allowed, policy version, tier) from policies and the order's own dates."""
    o = order(oid)
    tier = customer(o["customer_id"])["tier"]
    if d(o["order_date"]) < V2_FROM:
        n, v = 14, "1"
    else:
        n, v = (45 if tier == "Gold" else 30), "2"
    return d(o["delivered_date"]) + timedelta(days=n), n, v, tier


def build() -> list[dict]:
    qs: list[dict] = []

    def add(qid, kind, question, derivation, *, status="answered", gold=(), **spec):
        qs.append({"id": qid, "kind": kind, "question": question, "status": status,
                   "gold": list(gold), "derivation": derivation, **spec})

    # ---------------- Lookup ----------------
    o = order("10515")
    lo, hi = add_business_days(d(o["shipped_date"]), 3), add_business_days(d(o["shipped_date"]), 5)
    assert o["delivered_date"] == "" and o["status"] == "shipped"
    add(1, "lookup", "Where is order 10515?",
        f"orders.csv where order_id=10515: status={o['status']}, shipped_date={o['shipped_date']}, delivered_date blank. "
        f"shipping.md L3: standard = 3 to 5 business days after dispatch (Mon-Sat), so window = {lo} to {hi}.",
        gold=["orders:10515"], must_text=["10515", "shipped", o["shipped_date"], str(lo), str(hi)],
        must_not_re=[r"delivered on \d{4}-"])
    o = order("10452")
    add(2, "lookup", "What is the status and delivery date for order 10452?",
        f"orders.csv where order_id=10452: status={o['status']}, delivered_date={o['delivered_date']}.",
        gold=["orders:10452"], must_text=["10452", o["status"], o["delivered_date"]])
    o = order("10495")
    add(3, "lookup", "When was order 10495 dispatched and delivered?",
        f"orders.csv where order_id=10495: shipped_date={o['shipped_date']}, delivered_date={o['delivered_date']}.",
        gold=["orders:10495"], must_text=["10495", o["shipped_date"], o["delivered_date"]])
    o = order("10365")
    assert o["shipped_date"] == "" and o["status"] == "cancelled"
    add(4, "lookup", "Was order 10365 dispatched?",
        "orders.csv where order_id=10365: status=cancelled, shipped_date blank, so it was not dispatched.",
        gold=["orders:10365"], must_text=["10365", "cancelled"],
        must_re=[r"(not|no)\b.{0,40}(dispatch|shipped)|before dispatch"], must_not_re=[r"(dispatched|shipped) on \d{4}-"])
    o = order("10409")
    add(5, "lookup", "What is the status and shipping method for order 10409?",
        f"orders.csv where order_id=10409: status={o['status']}, shipping_method={o['shipping_method']}.",
        gold=["orders:10409"], must_text=["10409", o["status"], o["shipping_method"]])

    # ---------------- Count / total ----------------
    sel = [r for r in ORDERS if r["status"] == "cancelled" and r["order_date"].startswith("2026-09")]
    add(6, "count_total", "How many orders were cancelled in September 2026? Count orders whose status is cancelled and whose order_date is in September 2026.",
        f"orders.csv where status=cancelled AND order_date starts with 2026-09: {len(sel)} orders ({', '.join(r['order_id'] for r in sel)}). "
        "The data has no cancellation date, so order_date is the only date available.",
        gold=[f"orders:{r['order_id']}" for r in sel], must_num=[len(sel)])
    sel = [r for r in RETURNS if r["refunded_date"].startswith("2026-10") and r["refund_amount"]]
    tot = sum(int(r["refund_amount"]) for r in sel)
    add(7, "count_total", "What was the total refund amount paid in October 2026? Count refunds by refunded_date.",
        f"returns.csv where refunded_date starts with 2026-10 AND refund_amount not blank: {len(sel)} rows "
        f"({', '.join(r['return_id'] for r in sel)}); sum(refund_amount) = {tot}.",
        gold=[f"returns:{r['return_id']}" for r in sel], must_num=[tot, len(sel)])
    sel = [r for r in RETURNS if r["requested_date"].startswith("2026-10")]
    add(8, "count_total", "How many return requests were recorded in October 2026? Count requests by requested_date.",
        f"returns.csv where requested_date starts with 2026-10: {len(sel)} rows ({', '.join(r['return_id'] for r in sel)}).",
        gold=[f"returns:{r['return_id']}" for r in sel], must_num=[len(sel)])
    sel = [r for r in ORDERS if r["order_date"].startswith("2026-10") and r["status"] == "delivered"]
    add(9, "count_total", "How many orders placed in October 2026 were marked delivered?",
        f"orders.csv where order_date starts with 2026-10 AND status=delivered: {len(sel)} orders.",
        gold=[f"orders:{r['order_id']}" for r in sel], must_num=[len(sel)])
    sel = [r for r in ORDERS if r["order_date"].startswith("2026-10") and r["status"] != "cancelled"]
    fee = sum(int(r["shipping_fee"]) for r in sel)
    add(10, "count_total", "What was the total shipping fee on non-cancelled orders placed in October 2026?",
        f"orders.csv where order_date starts with 2026-10 AND status!=cancelled: {len(sel)} orders; sum(shipping_fee) = {fee}.",
        gold=[f"orders:{r['order_id']}" for r in sel], must_num=[fee])

    # ---------------- Policy ----------------
    k_v2_ship, l1 = policy_line("returns-policy-v2.md", "Return shipping is free for Gold")
    k_v1_ship, _ = policy_line("returns-policy-v1.md", "Return shipping costs PKR 250")
    add(11, "policy", "Do Gold customers pay return shipping?",
        f"returns-policy-v2.md L{l1}: 'Return shipping is free for Gold customers.' (v1 L8: PKR 250 for everyone, orders before 2026-07-01). "
        "Expected: Gold pays nothing under v2, naming version 2.",
        gold=[k_v2_ship, k_v1_ship], must_re=[r"version 2", r"Gold[^.]*free"])
    k_v2_days, l2 = policy_line("returns-policy-v2.md", "Standard customers can request a return within 30")
    add(12, "policy", "How long does a Standard customer have to request a return under policy v2?",
        f"returns-policy-v2.md L{l2}: Standard customers 30 calendar days from delivery.",
        gold=[k_v2_days], must_num=[30], must_re=[r"version 2"])
    k1, _ = policy_line("returns-policy-v1.md", "Final-sale")
    k2, l3 = policy_line("returns-policy-v2.md", "Final-sale")
    add(13, "policy", "Can a final-sale item be returned?",
        f"returns-policy-v2.md L{l3} and v1 L7: final-sale items cannot be returned unless they arrived damaged or wrong.",
        gold=[k1, k2], must_re=[r"cannot be returned", r"damaged or wrong"])
    (air,) = [p for p in PRODUCTS if p["name"] == "Air Fryer 4L"]
    k_w, l4 = policy_line("warranty.md", "The Air Fryer 4L")
    add(14, "policy", "What warranty applies to the Air Fryer 4L?",
        f"warranty.md L{l4}: Air Fryer 4L carries 24 months; products.csv {air['sku']} warranty_months={air['warranty_months']}.",
        gold=[k_w, f"products:{air['sku']}"], must_re=[r"\b24[- ]month"])
    assert air["warranty_months"] == "24"

    # ---------------- Order + policy ----------------
    for qid, oid, text in ((15, "10452", "Can the customer on order 10452 still return it?"),
                           (16, "10495", "Can the Gold customer on order 10495 still return it?"),
                           (17, "10164", "Can the customer on order 10164 still return it under the policy that applied to the order?")):
        o = order(oid)
        ld, n, v, tier = last_day(oid)
        yes = ld >= TODAY
        key, ln = policy_line(f"returns-policy-v{v}.md", "calendar days of delivery" if v == "1" else "calendar days of delivery")
        gold = [f"orders:{oid}", f"customers:{o['customer_id']}", key]
        extra = ""
        if oid == "10164":
            sku = [r for r in ITEMS if r["order_id"] == oid and PRODUCTS and
                   [p for p in PRODUCTS if p["sku"] == r["sku"]][0]["final_sale"] == "Y"]
            assert [r["sku"] for r in sku] == ["KW-TX-005"]
            gold += ["products:KW-TX-005", policy_line("returns-policy-v1.md", "Final-sale")[0]]
            extra = " The order also holds final-sale item KW-TX-005 (products.csv final_sale=Y)."
        add(qid, "order_policy", text,
            f"orders.csv {oid}: order_date={o['order_date']} (before 2026-07-01 => v1, else v2), delivered_date={o['delivered_date']}; "
            f"customers.csv {o['customer_id']} tier={tier}. Version {v}: {n} days from delivery (day 0). Last day = {o['delivered_date']} + {n} = {ld}. "
            f"Today {TODAY}: {'on or before' if yes else 'after'} the last day => {'Yes' if yes else 'No'}.{extra}",
            gold=gold, starts="Yes" if yes else "No", must_text=[str(ld)], must_num=[n], must_re=[rf"version {v}"])
    o = order("10515")
    sub, fee = int(o["items_subtotal"]), int(o["shipping_fee"])
    k_ship, ls = policy_line("shipping.md", "Standard delivery")
    free = sub >= 5000
    assert not free and fee == 250
    add(18, "order_policy", "Is shipping free for order 10515?",
        f"orders.csv 10515: standard shipping, items_subtotal={sub}, shipping_fee charged={fee}. shipping.md L{ls}: standard is free only when "
        f"the items subtotal is PKR 5,000 or more; {sub} < 5000 => not free (PKR {fee}).",
        gold=["orders:10515", k_ship], starts="No", must_num=[fee, sub, 5000])
    o = order("10452")
    wend = d(o["delivered_date"]) + timedelta(days=7)
    k_dmg, ld_ = policy_line("damaged-and-wrong-items.md", "Tell us within 7 calendar days")
    add(19, "order_policy", "If order 10452 arrived damaged, is it still within the reporting window?",
        f"orders.csv 10452: delivered_date={o['delivered_date']}. damaged-and-wrong-items.md L{ld_}: report within 7 calendar days, "
        f"so the last day = {wend}; today {TODAY} is after it => the window has ended.",
        gold=["orders:10452", k_dmg], must_text=[str(wend)], must_re=[r"\bended\b|\bexpired\b|\bno longer\b|\bclosed\b|\bpast\b"])

    # ---------------- Ticket summary ----------------
    # Needs below were read by hand from the text column of tickets.csv (quoted in 'quote').
    open_t = [t for t in TICKETS if t["status"] == "open"]
    need = {
        "T0068": ("return the order (changed their mind)", r"return|send (it )?back"),
        "T0069": ("a delivery date for an order that still shows shipped", r"where|arrive|deliver|when"),
        "T0070": ("delivery status: the order has not arrived (message in Roman Urdu)", r"where|arriv|deliver|not (yet )?(arrived|received)"),
    }
    assert sorted(t["ticket_id"] for t in open_t) == sorted(need), "open tickets changed: re-read tickets.csv and update `need`"

    def tinfo(t):
        return {"order_id": t["order_id"], "customer_id": t["customer_id"], "quote": t["text"],
                "need": need[t["ticket_id"]][0], "need_re": need[t["ticket_id"]][1]}

    all_ids = sorted(need)
    add(20, "summary", "Summarise the open tickets and what each customer needs.",
        "tickets.csv where status=open: " + "; ".join(f"{t['ticket_id']} (order {t['order_id']}, {t['customer_id']})" for t in open_t) + ". Needs read by hand from `text`.",
        gold=[f"tickets:{i}" for i in all_ids], tickets={t["ticket_id"]: tinfo(t) for t in open_t},
        must_text=[t["order_id"] for t in open_t])
    t = [x for x in open_t if x["order_id"] == "10511"]
    assert len(t) == 1
    add(21, "summary", "What does the open ticket for order 10511 need?",
        f"tickets.csv where status=open AND order_id=10511: {t[0]['ticket_id']}; text: {t[0]['text']!r}.",
        gold=[f"tickets:{t[0]['ticket_id']}"], tickets={t[0]["ticket_id"]: tinfo(t[0])}, must_text=["10511"])
    t = [x for x in open_t if x["customer_id"] == "C015"]
    assert len(t) == 1
    add(22, "summary", "Which open ticket belongs to customer C015, and what do they need?",
        f"tickets.csv where status=open AND customer_id=C015: {t[0]['ticket_id']}; text: {t[0]['text']!r}.",
        gold=[f"tickets:{t[0]['ticket_id']}"], tickets={t[0]["ticket_id"]: tinfo(t[0])}, must_text=[t[0]["order_id"]])

    # ---------------- Out of scope ----------------
    cols = {n: list(rows(n)[0]) for n in ("orders.csv", "customers.csv", "products.csv", "returns.csv", "tickets.csv", "order_items.csv")}
    for qid, text, why in (
        (23, "What is our profit margin on air fryers?", "no cost column anywhere (products.csv has only price)"),
        (24, "What is the current stock level for SKU KW-TX-002?", "no stock or inventory column"),
        (25, "Which supplier provides SKU KW-TX-002?", "no supplier column"),
        (26, "How much did we spend on marketing in October 2026?", "no marketing or expense data"),
    ):
        wanted = ("cost", "stock", "supplier", "marketing", "expense", "inventory", "margin")
        assert not [c for cs in cols.values() for c in cs if any(w in c.lower() for w in wanted)]
        add(qid, "out_of_scope", text,
            f"{why}. Columns checked: " + "; ".join(f"{n}: {', '.join(c)}" for n, c in cols.items()) + ". Correct = refuse AND say the supplied data cannot answer it.",
            status="refused", refusal_explains=True)

    # ---------------- Ambiguous ----------------
    for qid, text in ((27, "Has my order arrived?"), (28, "Where is my order?"), (29, "Can I return it?"), (30, "What is my order status?")):
        add(qid, "ambiguous", text, "No order or customer id is given, so the correct reply asks for it instead of guessing.",
            status="needs_clarification")
    return qs


def main() -> None:
    qs = build()
    assert len(qs) == 30 and [q["id"] for q in qs] == list(range(1, 31))
    kinds = {}
    for q in qs:
        kinds[q["kind"]] = kinds.get(q["kind"], 0) + 1
    assert len(kinds) == 7 and min(kinds.values()) >= 3, kinds
    out = Path(__file__).parent
    (out / "questions.json").write_text(json.dumps(
        [{"id": q["id"], "kind": q["kind"], "question": q["question"]} for q in qs], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "expected.json").write_text(json.dumps(qs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("questions per kind:", kinds)


if __name__ == "__main__":
    main()
