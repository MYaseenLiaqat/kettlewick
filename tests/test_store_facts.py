"""Data functions, checked against numbers recomputed straight from the CSV text (no loader involved)."""
import csv
from datetime import date, timedelta

import pytest

from conftest import ROOT
from copilot import facts
from copilot.facts import Ctx
from copilot.store import Period

TODAY = date(2026, 11, 30)


def rows(name):
    with open(ROOT / "data" / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def ctx(store, policies):
    return Ctx(store, policies, TODAY, frozenset())


def value(res, name):
    return next(e["value"] for e in res.evidence if e.get("name") == name)


def test_refund_total_matches_csv(store):
    expected = sum(int(r["refund_amount"]) for r in rows("returns") if r["refunded_date"].startswith("2026-10"))
    got = sum(r.refund_amount for r in store.filter_returns(period=Period(2026, 10), by="refunded_date")
              if r.refund_amount is not None)
    assert got == expected == 53400


def test_return_deadline_for_every_delivered_order(ctx, store):
    """Independent oracle: v1 = 14 days; v2 = 30 days (Standard) or 45 (Gold); delivery date is day 0."""
    tiers = {c["customer_id"]: c["tier"] for c in rows("customers")}
    checked = 0
    for r in rows("orders"):
        if r["status"] == "cancelled" or not r["delivered_date"]:
            continue
        o = store.orders[r["order_id"]]
        if all(store.products[i.sku].final_sale for i in store.items(o.order_id)):
            continue
        days = 14 if r["order_date"] < "2026-07-01" else 45 if tiers[r["customer_id"]] == "Gold" else 30
        expected = date.fromisoformat(r["delivered_date"]) + timedelta(days=days)
        res = facts.return_check(o.order_id, ctx)
        assert value(res, "return_last_day") == expected.isoformat(), r["order_id"]
        assert res.answer.startswith("Yes") == (TODAY <= expected), r["order_id"]
        checked += 1
    assert checked > 400


def test_v2_gold_gets_45_days(ctx):
    res = facts.return_check("10495", ctx)  # Gold, delivered 2026-11-18
    assert value(res, "return_last_day") == "2027-01-02"  # 2026-11-18 + 45 days
    assert res.answer.startswith("Yes") and "free" in res.answer


def test_last_day_is_inclusive_and_delivery_day_is_day_zero(ctx):
    res = facts.return_check("10514", ctx)  # delivered today, Standard -> 2026-12-30
    assert value(res, "return_last_day") == "2026-12-30" and res.answer.startswith("Yes")


def test_all_final_sale_order_cannot_be_returned(ctx):
    res = facts.return_check("10006", ctx)
    assert res.answer.startswith("No") and "final sale" in res.answer
    assert any(e["source"] == "policy" and "Final-sale" in e["passage"] for e in res.evidence)


def test_mixed_order_names_the_final_sale_item(ctx):
    res = facts.return_check("10232", ctx)
    assert "Final-sale items cannot be returned" in res.answer


def test_undelivered_order_has_no_deadline(ctx):
    res = facts.return_check("10515", ctx)
    assert "no delivery date recorded" in res.answer and not any(e.get("name") == "return_last_day" for e in res.evidence)


def test_cod_refund_is_bank_transfer_under_v2(ctx):
    assert "bank transfer" in facts.return_check("10497", ctx).answer


def test_shipping_fee_rule(ctx, store):
    for o in list(store.orders.values())[:60]:
        expected = (0 if o.items_subtotal >= 5000 else 250) if o.shipping_method == "standard" else 600
        assert value(facts.shipping_fee_check(o.order_id, ctx), "expected_shipping_fee") == expected


def test_summary_labels_roman_urdu_without_a_model():
    from copilot.router import keyword_label
    assert keyword_label("Order 10012 mein jo cheez aayi hai woh tooti hui hai. Replace kar dein please.") == "damaged_item"
    assert keyword_label("Mera order 10517 abhi tak nahi aya, kab tak deliver hoga?") == "delivery_status"
