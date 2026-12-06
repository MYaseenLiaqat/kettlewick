# support_bot.py
import csv
import datetime

ORDERS = list(csv.DictReader(open("data/orders.csv")))


def find_order(order_id):
    # The CSV gives text ("10515"); callers may pass an int or a string, so compare as text.
    wanted = str(order_id).strip()
    for order in ORDERS:
        if order["order_id"] == wanted:
            return order


CUSTOMERS = {c["customer_id"]: c for c in csv.DictReader(open("data/customers.csv"))}
PRODUCTS = {p["sku"]: p for p in csv.DictReader(open("data/products.csv"))}
ITEMS = list(csv.DictReader(open("data/order_items.csv")))

TODAY = datetime.date(2026, 11, 30)  # the assignment's "today"; the old code used datetime.now()
V2_FROM = datetime.date(2026, 7, 1)  # returns-policy-v2.md applies to orders placed on or after this date


def _date(text):
    return datetime.date.fromisoformat(text)  # raises ValueError for blank or invalid text


def check_return(order, today=TODAY):
    """(decision, last_day). decision is 'yes', 'no' or 'review' (an agent must review); never 'yes' when a needed
    detail is missing. Rules from the policy files: v1 (orders before 2026-07-01) 14 days; v2 30 days, Gold 45; the
    delivery date is day 0; final-sale items cannot be returned unless damaged or wrong, so those go to an agent.
    """
    try:
        delivered = _date(order["delivered_date"])
        placed = _date(order["order_date"])
        tier = CUSTOMERS[order["customer_id"]]["tier"]
        if tier not in ("Standard", "Gold"):
            return "review", None
        days = 14 if placed < V2_FROM else (45 if tier == "Gold" else 30)
        if any(PRODUCTS[i["sku"]]["final_sale"] == "Y" for i in ITEMS if i["order_id"] == order["order_id"]):
            return "review", None
    except (KeyError, ValueError, TypeError):
        return "review", None
    last_day = delivered + datetime.timedelta(days=days)
    return ("yes" if today <= last_day else "no"), last_day


def can_return(order, today=TODAY):
    return check_return(order, today)[0]


def total_revenue():
    return sum(float(o["order_total"]) for o in ORDERS if o["status"] != "cancelled")


RETURN_WORDS = ("return", "refund", "send back", "send it back", "exchange")


def answer(question: str, order_id=None):
    """Return eligibility only. The decision and the wording both come from code. No model is used: a word check on a
    model's reword could not be trusted to keep a Yes/No decision (see review/REVIEW.md)."""
    if order_id in (None, ""):
        return "Please send me your order number so I can check it. An agent will follow up if needed."
    order = find_order(order_id)
    if order is None:
        return "Sorry, I could not find that order. Please check the order number."
    if not any(w in question.lower() for w in RETURN_WORDS):  # the question is only read here, in code
        return "I can only check return eligibility here. An agent will follow up on your other question."
    decision, last_day = check_return(order)
    if decision == "review":
        return (f"I cannot confirm from our records whether order {order['order_id']} can be returned, "
                "so an agent will review it and get back to you.")
    if decision == "yes":
        draft = f"Order {order['order_id']} can be returned. The last day to ask for a return is {last_day.isoformat()}."
    else:
        draft = (f"Order {order['order_id']} can no longer be returned. "
                 f"The last day to ask for a return was {last_day.isoformat()}.")
    return draft  # a code-written template: no model rewording, so nothing can change the decision
