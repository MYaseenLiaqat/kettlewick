"""Deterministic handlers: one per kind of question. They read the data, apply the policy that
fits the order, calculate dates and totals, and return text plus the evidence behind it.
No model is called to find or calculate any fact (only, optionally, to label an unclear ticket)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from . import evidence as ev
from . import policy as pol
from .dates import add_business_days, add_months
from .loader import Order
from .policy import PolicyBook, PolicyError
from .router import Intent, keyword_label
from .store import Period, Store

OK, REFUSED, CLARIFY = "answered", "refused", "needs_clarification"


@dataclass
class Ctx:
    store: Store
    policies: PolicyBook
    today: date
    holidays: frozenset[date]


@dataclass
class Result:
    status: str
    answer: str
    evidence: list[dict] = field(default_factory=list)
    method: str = ""


def handle(intent: Intent, ctx: Ctx) -> Result:
    try:
        if intent.kind == "clarify":
            return Result(CLARIFY, intent.message, intent.evidence, "routing: identifier missing, unknown or ambiguous")
        if intent.kind == "refuse":
            return Result(REFUSED, intent.message, intent.evidence, "routing: not answerable from the data/policies")
        if intent.kind == "lookup":
            return lookup(intent.order_id, ctx)
        if intent.kind == "order_policy":
            return {"return": return_check, "warranty": warranty_check, "damage": damage_check,
                    "shipping_fee": shipping_fee_check,
                    "shipping_free": lambda o, c: shipping_fee_check(o, c, asks_free=True)}[intent.topics[0]](intent.order_id, ctx)
        if intent.kind == "policy":
            return policy_answer(intent, ctx)
        if intent.kind == "aggregate":
            return aggregate(intent, ctx)
        if intent.kind == "summarise":
            return summarise(intent, ctx)
    except PolicyError as e:
        return Result(REFUSED, f"I cannot apply the policy reliably for this question ({e}). Please have an agent check it.",
                      [], "policy selection failed")
    raise ValueError(f"unknown intent {intent.kind}")


# ---------------------------------------------------------------------------------------------
# lookup
# ---------------------------------------------------------------------------------------------
def _order_ev(o: Order, *fields: str) -> list[dict]:
    return [ev.record("orders", o.order_id, f, getattr(o, f)) for f in fields]


def delivery_window(o: Order, ctx: Ctx) -> tuple[str, list[dict]]:
    """Expected delivery window for an order that has not been delivered, from the shipping policy."""
    standard = o.shipping_method == "standard"
    low, high = pol.STANDARD_DAYS if standard else pol.EXPRESS_DAYS
    e = _order_ev(o, "order_date", "shipping_method", "shipped_date")
    if o.shipped_date:
        dispatch, basis = o.shipped_date, f"recorded dispatch date {o.shipped_date}"
    else:
        dispatch = add_business_days(o.order_date, 1, ctx.holidays)
        basis = f"no dispatch recorded; policy dispatches on the next business day after {o.order_date}"
    start, end = add_business_days(dispatch, low, ctx.holidays), add_business_days(dispatch, high, ctx.holidays)
    held = "; holidays excluded: " + ", ".join(map(str, sorted(ctx.holidays))) if ctx.holidays else \
        "; no public holidays are configured, so none were excluded"
    detail = f"dispatch + {low} to {high} business days (Monday to Saturday{held}); {basis}"
    e += [ev.computed("expected_delivery_from", start, detail), ev.computed("expected_delivery_to", end, detail),
          ev.computed("today", ctx.today, "configured assessment date")]
    q = ctx.policies.quote
    e.append(ev.policy(q(pol.SHIPPING, "Standard delivery:" if standard else "Express delivery:")))
    e.append(ev.policy(q(pol.SHIPPING, "Orders are dispatched the next business day")))
    text = (f"Expected delivery window: {start} to {end} ({low} to {high} business days after dispatch, counting "
            f"Monday to Saturday; {held[2:]}).")
    if ctx.today > end:
        text += f" That window ended before today ({ctx.today}) and no delivery is recorded, so the courier status should be checked."
    return text, e


def lookup(order_id: str, ctx: Ctx) -> Result:
    o = ctx.store.orders[order_id]
    e = _order_ev(o, "status", "order_date", "shipping_method", "shipped_date", "delivered_date")
    parts = [f"Order {o.order_id} was placed on {o.order_date} and its status is {o.status}."]
    if o.shipped_date:
        parts.append(f"It was dispatched on {o.shipped_date} ({o.shipping_method} shipping).")
    elif o.status == "cancelled":
        parts.append(f"It was cancelled before dispatch; no dispatch date is recorded. The order was placed with {o.shipping_method} shipping.")
    else:
        parts.append("No dispatch date is recorded.")
    if o.delivered_date:
        parts.append(f"It was delivered on {o.delivered_date}.")
    elif o.status == "cancelled":
        parts.append("It was not delivered.")
    else:
        parts.append("No delivery date is recorded, so it has not been delivered according to the data.")
    if o.status == "shipped" and not o.delivered_date:
        text, extra = delivery_window(o, ctx)
        parts.append(text)
        e += extra
    for r in ctx.store.returns_for(order_id):
        e += [ev.record("returns", r.return_id, f, getattr(r, f)) for f in ("sku", "requested_date", "refunded_date", "refund_amount")]
        refund = f"refunded PKR {r.refund_amount} on {r.refunded_date}" if r.refunded_date and r.refund_amount is not None \
            else "no refund is recorded yet"
        parts.append(f"Return {r.return_id} ({r.sku}) was requested on {r.requested_date}; {refund}.")
    return Result(OK, " ".join(parts), ev.dedupe(e), f"lookup orders[{order_id}]; delivery window from shipping.md if in transit")


# ---------------------------------------------------------------------------------------------
# order + policy: returns, damage, warranty, shipping fee
# ---------------------------------------------------------------------------------------------
def _tier(o: Order, ctx: Ctx) -> tuple[str, list[dict]]:
    c = ctx.store.customers[o.customer_id]
    return c.tier, [ev.record("customers", c.customer_id, "tier", c.tier)]


def _status_early_exit(o: Order, what: str) -> Result | None:
    if o.status == "cancelled":
        return Result(OK, f"Order {o.order_id} was cancelled and nothing was delivered, so there is nothing to {what}.",
                      _order_ev(o, "status", "delivered_date"), f"order_policy.{what}: cancelled order")
    if o.delivered_date is None:
        return Result(OK, f"Order {o.order_id} has no delivery date recorded (status {o.status}). The {what} period "
                      "starts on delivery, so no deadline can be calculated yet.",
                      _order_ev(o, "status", "delivered_date"), f"order_policy.{what}: no delivery date")
    return None


def return_check(order_id: str, ctx: Ctx) -> Result:
    o = ctx.store.orders[order_id]
    if (early := _status_early_exit(o, "return")):
        return early
    tier, tier_ev = _tier(o, ctx)
    doc = ctx.policies.returns_for(o.order_date)  # chosen by ORDER date, not today
    rules = pol.return_rules(doc)
    q = ctx.policies.quote
    days = rules.window_days[tier]
    deadline = o.delivered_date + timedelta(days=days)
    e = _order_ev(o, "order_date", "status", "delivered_date", "payment_method") + tier_ev
    e += [ev.computed("returns_policy_version", doc.version, f"{doc.filename} is in force for orders placed on {o.order_date}"),
          ev.computed("return_window_days", days, f"{tier} customer under version {doc.version}"),
          ev.computed("return_last_day", deadline, f"delivered_date + {days} days (delivery date is day 0)"),
          ev.computed("today", ctx.today, "configured assessment date")]
    e += [ev.policy(q(doc.filename, rules.window_needle)), ev.policy(q(doc.filename, rules.day0_needle))]

    final_items, ok_items = [], []
    for it in ctx.store.items(order_id):
        p = ctx.store.products[it.sku]
        e.append(ev.record("products", p.sku, "final_sale", "Y" if p.final_sale else "N"))
        (final_items if p.final_sale else ok_items).append(p)
    parts = []
    in_time = ctx.today <= deadline
    if not ok_items:
        parts.append(f"No. Every item on order {o.order_id} is final sale (clearance), and final-sale items cannot be returned "
                     "unless they arrived damaged or wrong.")
        e.append(ev.policy(q(doc.filename, rules.final_sale_needle)))
    elif in_time:
        parts.append(f"Yes, by policy. Order {o.order_id} (placed {o.order_date}, {tier} customer) falls under returns policy "
                     f"version {doc.version}, which allows {days} calendar days from delivery on {o.delivered_date}. "
                     f"The last day to ask for a return is {deadline}; today is {ctx.today}.")
    else:
        parts.append(f"No. Order {o.order_id} (placed {o.order_date}, {tier} customer) falls under returns policy version "
                     f"{doc.version}, which allows {days} calendar days from delivery on {o.delivered_date}. "
                     f"The last day to ask was {deadline}, and today is {ctx.today}.")
    if final_items and ok_items:
        names = ", ".join(f"{p.name} ({p.sku})" for p in final_items)
        parts.append(f"Final-sale items cannot be returned: {names}.")
        e.append(ev.policy(q(doc.filename, rules.final_sale_needle)))
    if ok_items and in_time:
        fee = rules.fee[tier]
        parts.append("Return shipping is free for this customer." if fee == 0 else
                     f"Return shipping costs PKR {fee}, deducted from the refund.")
        e += [ev.policy(q(doc.filename, rules.fee_needle)), ev.computed("return_shipping_fee_pkr", rules.fee[tier], f"{tier}, version {doc.version}"),
              ev.policy(q(doc.filename, rules.refund_needle)),
              ev.computed("refund_business_days", rules.refund_business_days, f"version {doc.version}")]
        parts.append(f"A refund goes to the original payment method within {rules.refund_business_days} business days "
                     "of the item reaching our warehouse.")
        if rules.cod_needle and o.payment_method == "cash_on_delivery":
            parts.append("Because this was a cash-on-delivery order, the refund is made by bank transfer.")
            e.append(ev.policy(q(doc.filename, rules.cod_needle)))
    if not ok_items or not in_time:
        report_by = o.delivered_date + timedelta(days=pol.DAMAGE_REPORT_DAYS)
        e += [ev.policy(q(pol.DAMAGED, "Tell us within 7 calendar days")), ev.policy(q(pol.DAMAGED, "This applies to every item")),
              ev.computed("damage_report_last_day", report_by, f"delivered_date + {pol.DAMAGE_REPORT_DAYS} days")]
        state = "is still open" if ctx.today <= report_by else "has passed"
        parts.append(f"If the item arrived damaged or wrong, the Damaged and Wrong Items policy applies to every item: report it "
                     f"within {pol.DAMAGE_REPORT_DAYS} calendar days of delivery (until {report_by}). That deadline {state}.")
    for r in ctx.store.returns_for(order_id):
        e += [ev.record("returns", r.return_id, f, getattr(r, f)) for f in ("sku", "requested_date", "refunded_date", "refund_amount")]
        parts.append(f"A return is already recorded on this order: {r.return_id} ({r.sku}, requested {r.requested_date}).")
    parts.append("This is a policy check only. Staff decide whether a return or refund is approved.")
    return Result(OK, " ".join(parts), ev.dedupe(e),
                  f"order_policy.return: policy version by order_date -> {doc.filename}; deadline = delivered_date + {days} days")


def damage_check(order_id: str, ctx: Ctx) -> Result:
    o = ctx.store.orders[order_id]
    if (early := _status_early_exit(o, "report as damaged")):
        return early
    q = ctx.policies.quote
    last = o.delivered_date + timedelta(days=pol.DAMAGE_REPORT_DAYS)
    e = _order_ev(o, "status", "delivered_date") + [
        ev.computed("damage_report_last_day", last, f"delivered_date + {pol.DAMAGE_REPORT_DAYS} days"),
        ev.computed("today", ctx.today, "configured assessment date"),
        ev.policy(q(pol.DAMAGED, "Tell us within 7 calendar days")), ev.policy(q(pol.DAMAGED, "We send a replacement")),
        ev.policy(q(pol.DAMAGED, "After 7 days"))]
    if ctx.today <= last:
        text = (f"Order {o.order_id} was delivered on {o.delivered_date}. A damaged or wrong item must be reported within "
                f"{pol.DAMAGE_REPORT_DAYS} calendar days of delivery, with a photo of the item and the packaging, so the "
                f"last day is {last} and it is still open today ({ctx.today}). The policy then offers a replacement or a full "
                "refund at the customer's choice, with no return shipping charged, including for final-sale items.")
    else:
        text = (f"Order {o.order_id} was delivered on {o.delivered_date}. The {pol.DAMAGE_REPORT_DAYS}-day window to report a "
                f"damaged or wrong item ended on {last}, before today ({ctx.today}). After that, a fault is handled under the "
                "Warranty policy (appliances) or the normal returns policy.")
    text += " This is a policy check only. Staff decide the outcome."
    return Result(OK, text, e, "order_policy.damage: damaged-and-wrong-items.md; deadline = delivered_date + 7 days")


def warranty_check(order_id: str, ctx: Ctx) -> Result:
    o = ctx.store.orders[order_id]
    if (early := _status_early_exit(o, "claim under warranty")):
        return early
    q = ctx.policies.quote
    e = _order_ev(o, "status", "delivered_date") + [ev.computed("today", ctx.today, "configured assessment date"),
                                                      ev.policy(q(pol.WARRANTY, "The warranty covers manufacturing defects")),
                                                      ev.policy(q(pol.WARRANTY, "To claim, send the order number"))]
    parts, covered_any, none_any = [], False, False
    for it in ctx.store.items(order_id):
        p = ctx.store.products[it.sku]
        e.append(ev.record("products", p.sku, "warranty_months", p.warranty_months))
        if p.warranty_months == 0:
            none_any = True
            continue
        end = add_months(o.delivered_date, p.warranty_months)
        e.append(ev.computed(f"warranty_last_day_{p.sku}", end, f"delivered_date + {p.warranty_months} months"))
        state = "is still covered" if ctx.today <= end else "has expired"
        covered_any |= ctx.today <= end
        parts.append(f"{p.name} ({p.sku}) has a {p.warranty_months}-month warranty from delivery on {o.delivered_date}, running "
                     f"to {end}; it {state} today ({ctx.today}).")
    if none_any:
        e.append(ev.policy(q(pol.WARRANTY, "Cookware, tableware, textiles")))
        parts.append("Cookware, tableware, textiles and storage items have no warranty beyond the returns policy.")
    if not parts:
        parts.append("There are no items on this order.")
    parts.append("The warranty covers manufacturing defects, not misuse, drops, power surges or normal wear. To claim, send "
                 "the order number and a photo or short video of the fault. Staff decide each claim.")
    return Result(OK, f"Order {o.order_id}: " + " ".join(parts), ev.dedupe(e),
                  "order_policy.warranty: products.warranty_months + delivered_date; warranty.md")


def shipping_fee_check(order_id: str, ctx: Ctx, asks_free: bool = False) -> Result:
    o = ctx.store.orders[order_id]
    q = ctx.policies.quote
    standard = o.shipping_method == "standard"
    expected = (0 if o.items_subtotal >= pol.FREE_SHIPPING_FROM else pol.STANDARD_FEE) if standard else pol.EXPRESS_FEE
    e = _order_ev(o, "shipping_method", "items_subtotal", "shipping_fee") + [
        ev.computed("expected_shipping_fee", expected, "shipping.md rule applied to shipping_method and items_subtotal"),
        ev.policy(q(pol.SHIPPING, "Standard delivery:" if standard else "Express delivery:"))]
    rule = (f"Standard shipping costs PKR {pol.STANDARD_FEE} and is free when the items subtotal is PKR {pol.FREE_SHIPPING_FROM} or more."
            if standard else f"Express shipping costs PKR {pol.EXPRESS_FEE} and is never free.")
    verdict = "matches" if expected == o.shipping_fee else "does not match"
    recorded = (f"the fee recorded on the order is PKR {o.shipping_fee}" if o.shipping_fee else
                "no shipping fee is recorded on the order (PKR 0)")
    lead = (("Yes, shipping is free" if expected == 0 else "No, shipping is not free") + " for this order under the shipping policy. ") if asks_free else ""
    text = (lead + f"Order {o.order_id} used {o.shipping_method} shipping with an items subtotal of PKR {o.items_subtotal}. {rule} "
            f"The policy fee is therefore PKR {expected}; {recorded}, which {verdict} the policy.")
    if verdict == "does not match":
        text += " An agent should review this charge."
    return Result(OK, text, e, "order_policy.shipping_fee: shipping.md rule vs orders.shipping_fee")


# ---------------------------------------------------------------------------------------------
# policy questions with no order
# ---------------------------------------------------------------------------------------------
def _return_topic(topic: str, doc, tier: str | None, ctx: Ctx) -> tuple[str, list[dict]]:
    rules = pol.return_rules(doc)
    q = ctx.policies.quote
    tiers = [tier] if tier else ["Standard", "Gold"]
    scope = f"{tier} customers" if tier else "customers"

    def by_tier(values: dict[str, int], fmt) -> str:
        vals = {t: values[t] for t in tiers}
        if len(set(vals.values())) == 1:
            return fmt(next(iter(vals.values())), scope.capitalize())
        return "; ".join(fmt(v, f"{t} customers") for t, v in vals.items())

    if topic == "return_window":
        text = by_tier(rules.window_days, lambda v, who: f"{who} can request a return within {v} calendar days of delivery (the delivery date is day 0)")
        quotes = [q(doc.filename, rules.window_needle), q(doc.filename, rules.day0_needle)]
        extra = [ev.computed(f"return_window_days_{t}", rules.window_days[t], f"version {doc.version}") for t in tiers]
    elif topic == "return_shipping":
        text = by_tier(rules.fee, lambda v, who: f"{who}: return shipping is free" if v == 0 else
                       f"{who}: return shipping costs PKR {v}, deducted from the refund")
        quotes = [q(doc.filename, rules.fee_needle)]
        extra = [ev.computed(f"return_shipping_fee_{t}", rules.fee[t], f"version {doc.version}") for t in tiers]
    elif topic == "final_sale":
        text = "Final-sale (clearance) items cannot be returned unless they arrived damaged or wrong"
        quotes, extra = [q(doc.filename, rules.final_sale_needle)], []
    elif topic == "refund_timing":
        text = f"Refunds go to the original payment method within {rules.refund_business_days} business days of the item reaching our warehouse"
        quotes = [q(doc.filename, rules.refund_needle)]
        extra = [ev.computed("refund_business_days", rules.refund_business_days, f"version {doc.version}")]
        if rules.cod_needle:
            text += "; cash-on-delivery orders are refunded by bank transfer"
            quotes.append(q(doc.filename, rules.cod_needle))
    else:
        raise ValueError(topic)
    return text, [ev.policy(x) for x in quotes] + extra


RETURN_TOPICS = ("return_window", "return_shipping", "final_sale", "refund_timing")


def policy_answer(intent: Intent, ctx: Ctx) -> Result:
    q = ctx.policies.quote
    e: list[dict] = []
    parts: list[str] = []
    tier = intent.filters.get("tier")
    if intent.customer_id and not tier:
        c = ctx.store.customers[intent.customer_id]
        tier = c.tier
        e.append(ev.record("customers", c.customer_id, "tier", c.tier))
    order = ctx.store.orders.get(intent.order_id) if intent.order_id else None
    for topic in intent.topics:
        if topic in RETURN_TOPICS:
            if order:
                docs = [ctx.policies.returns_for(order.order_date)]
                e.append(ev.record("orders", order.order_id, "order_date", order.order_date))
            else:
                docs = [d for d in ctx.policies.returns_docs() if d.effective_from <= ctx.today][::-1]
            for doc in docs:
                text, items = _return_topic(topic, doc, tier, ctx)
                label = f"Returns policy version {doc.version} ({ctx.policies.applies_to(doc)})"
                parts.append(f"{label}: {text}.")
                e += items
            continue
        if topic == "damaged":
            parts.append("Damaged or wrong items: tell us within 7 calendar days of delivery with a photo of the item and the "
                         "packaging. We send a replacement or give a full refund, the customer's choice, with no return shipping "
                         "charged. This applies to every item, including final-sale items. After 7 days, a fault is handled under "
                         "the Warranty policy (appliances) or the normal returns policy.")
            e += [ev.policy(q(pol.DAMAGED, n)) for n in ("Tell us within 7", "We send a replacement", "This applies to every item", "After 7 days")]
        elif topic == "warranty":
            parts.append("Small appliances carry a 12-month warranty from the delivery date; the Air Fryer 4L and the Coffee Maker "
                         "carry 24 months. It covers manufacturing defects, not misuse, drops, power surges or normal wear. "
                         "Cookware, tableware, textiles and storage items have no warranty beyond the returns policy.")
            e += [ev.policy(q(pol.WARRANTY, n)) for n in ("Small appliances carry", "The warranty covers", "Cookware, tableware")]
        elif topic == "shipping_fee":
            parts.append(f"Standard delivery costs PKR {pol.STANDARD_FEE}, and is free when the items subtotal is PKR "
                         f"{pol.FREE_SHIPPING_FROM} or more. Express delivery costs PKR {pol.EXPRESS_FEE} and is never free.")
            e += [ev.policy(q(pol.SHIPPING, "Standard delivery:")), ev.policy(q(pol.SHIPPING, "Express delivery:"))]
        elif topic == "delivery_time":
            parts.append("Standard delivery takes 3 to 5 business days after dispatch and express delivery 1 to 2. Orders are "
                         "dispatched the next business day. Business days are Monday to Saturday, excluding public holidays.")
            e += [ev.policy(q(pol.SHIPPING, n)) for n in ("Standard delivery:", "Express delivery:", "Orders are dispatched")]
        elif topic == "cancellation":
            parts.append("An order can be cancelled free of charge until it is dispatched.")
            e.append(ev.policy(q(pol.SHIPPING, "You can cancel an order")))
        elif topic == "cod":
            parts.append(f"Cash on delivery is available for orders up to PKR 25,000.")
            e.append(ev.policy(q(pol.SHIPPING, "Cash on delivery is available")))
        elif topic == "international":
            parts.append("We deliver within Pakistan only.")
            e.append(ev.policy(q(pol.SHIPPING, "We deliver within Pakistan only")))
        elif topic == "gold":
            parts.append("Gold membership is by invitation for our most loyal customers.")
            e.append(ev.policy(q(pol.FAQ, "Gold membership is by invitation")))
    parts.append("This describes the policy only. Staff decide any individual refund or exception.")
    return Result(OK, " ".join(parts), ev.dedupe(e), "policy: quoted from policy files; returns version chosen by order date "
                  "(all versions in force shown when no order is given)")


# ---------------------------------------------------------------------------------------------
# counts and totals
# ---------------------------------------------------------------------------------------------
def _describe(f: dict) -> str:
    bits = []
    if f.get("status"):
        bits.append(f"status {f['status']}")
    if f.get("shipping_method"):
        bits.append(f"{f['shipping_method']} shipping")
    if f.get("payment_method"):
        bits.append(f"payment {f['payment_method']}")
    if f.get("customer_id"):
        bits.append(f"customer {f['customer_id']}")
    return ", ".join(bits)


def aggregate(intent: Intent, ctx: Ctx) -> Result:
    f, store = dict(intent.filters), ctx.store
    period: Period | None = f.get("period")
    when = f" in {period.label()}" if period else ""
    who = f" for customer {f['customer_id']}" if f.get("customer_id") else ""
    m = intent.metric

    if m == "orders_count":
        orders = store.filter_orders(status=f.get("status"), period=period, shipping_method=f.get("shipping_method"),
                                     payment_method=f.get("payment_method"), customer_id=f.get("customer_id"))
        crit = _describe(f)
        e = [ev.query("orders", "orders matching: " + (crit or "no filter") + (f"; order_date in {period.label()}" if period else ""),
                      count=len(orders), order_ids=[o.order_id for o in orders])]
        text = f"{len(orders)} order(s) matched{when}" + (f" ({crit})" if crit else "") + "."
        if period:
            text += " Orders are counted by order date"
            text += "; the data has no cancellation date." if f.get("status") == "cancelled" else "."
        return Result(OK, text, e, "aggregate: count orders (code), filters from the question")

    if m in ("order_value_total", "shipping_fee_total"):
        field_name = "order_total" if m == "order_value_total" else "shipping_fee"
        orders = [o for o in store.filter_orders(period=period, customer_id=f.get("customer_id")) if o.status != "cancelled"]
        total = sum(getattr(o, field_name) for o in orders)
        e = [ev.query("orders", f"sum of {field_name} over non-cancelled orders" + (f"; order_date in {period.label()}" if period else ""),
                      count=len(orders), total=total, amounts={o.order_id: getattr(o, field_name) for o in orders})]
        note = " (order_total includes shipping and is before any refunds)" if m == "order_value_total" else ""
        text = f"The total {field_name} across {len(orders)} non-cancelled orders{when}{who} is PKR {total}{note}."
        return Result(OK, text, e, f"aggregate: sum {field_name} (code)")

    if m in ("refund_total", "returns_count"):
        by = "refunded_date" if m == "refund_total" else "requested_date"
        rows = store.filter_returns(period=period, by=by, customer_id=f.get("customer_id"))
        rows = [r for r in rows if getattr(r, by) is not None]
        if m == "refund_total":
            rows = [r for r in rows if r.refund_amount is not None]
            total = sum(r.refund_amount for r in rows)
            e = [ev.query("returns", f"refund_amount summed over returns with {by}" + (f" in {period.label()}" if period else ""),
                          count=len(rows), total=total, amounts={r.return_id: r.refund_amount for r in rows})]
            text = f"{len(rows)} refund(s) were paid{when}{who}, totalling PKR {total} (counted by refunded date)."
            return Result(OK, text, e, "aggregate: sum returns.refund_amount (code)")
        e = [ev.query("returns", f"returns with requested_date" + (f" in {period.label()}" if period else ""),
                      count=len(rows), return_ids=[r.return_id for r in rows])]
        return Result(OK, f"{len(rows)} return request(s) were recorded{when}{who} (counted by requested date).", e,
                      "aggregate: count returns (code)")

    if m == "tickets":
        rows = [t for t in store.tickets(status=f.get("status"), customer_id=f.get("customer_id"))
                if period is None or period.contains(t.created_date)]
        status = f" {f['status']}" if f.get("status") else ""
        e = [ev.query("tickets", f"{status.strip() or 'all'} tickets" + (f"; created_date in {period.label()}" if period else ""),
                      count=len(rows), ticket_ids=[t.ticket_id for t in rows])]
        return Result(OK, f"{len(rows)}{status} ticket(s) were found{when}{who}.", e, "aggregate: count tickets (code)")
    raise ValueError(f"unknown metric {m}")


# ---------------------------------------------------------------------------------------------
# ticket summary
# ---------------------------------------------------------------------------------------------
NEED_TEXT = {
    "return_request": "asks about returning the order",
    "damaged_item": "reports a damaged or wrong item",
    "shipping_fee": "questions the shipping fee charged",
    "delivery_status": "asks where the order is or when it will arrive",
    "warranty": "asks about warranty cover for an appliance",
    "other": "needs an agent to read the message (it could not be categorised automatically)",
}


def summarise(intent: Intent, ctx: Ctx) -> Result:
    store = ctx.store
    tickets = store.tickets(status=intent.ticket_status, customer_id=intent.customer_id)
    if intent.order_id:
        tickets = [t for t in tickets if t.order_id == intent.order_id]
    label = intent.ticket_status or "all"
    scope = f" for order {intent.order_id}" if intent.order_id else f" for customer {intent.customer_id}" if intent.customer_id else ""
    e = [ev.query("tickets", f"{label} tickets{scope}", count=len(tickets), ticket_ids=[t.ticket_id for t in tickets])]
    if not tickets:
        return Result(OK, f"There are no {label} tickets{scope}.", e, "summarise: filter tickets (code)")
    lines = []
    for t in tickets:
        need = keyword_label(t.text)
        e += [ev.record("tickets", t.ticket_id, f, getattr(t, f)) for f in ("created_date", "customer_id", "order_id", "channel", "status", "text")]
        line = (f"{t.ticket_id} ({t.created_date}, {t.channel}, customer {t.customer_id}, order {t.order_id}): "
                f"the customer {NEED_TEXT[need]}.")
        o = store.orders[t.order_id]
        e += _order_ev(o, "status", "shipped_date", "delivered_date")
        if need == "delivery_status":
            line += f" Order {o.order_id} is {o.status}"
            line += f", dispatched {o.shipped_date}." if o.shipped_date else "."
            if o.status == "shipped" and not o.delivered_date:
                text, extra = delivery_window(o, ctx)
                line += " " + text
                e += extra
        elif need == "return_request" and o.delivered_date:
            line += f" Order {o.order_id} was delivered on {o.delivered_date}; ask for a return eligibility check on that order."
        lines.append(line)
    text = f"{len(tickets)} {label} ticket(s){scope}: " + " ".join(lines)
    return Result(OK, text, ev.dedupe(e), "summarise: filter tickets (code); needs labelled by keyword rules; "
                  "unlabelled tickets are marked for an agent to read")
