# support_bot.py
import csv
import datetime
from llm import complete  # sends a prompt, returns the model's text reply

ORDERS = list(csv.DictReader(open("data/orders.csv")))
POLICIES = "\n\n".join(open(f"policies/{name}").read() for name in [
    "returns-policy-v1.md", "returns-policy-v2.md", "faq.md"])


def find_order(order_id: int):
    for order in ORDERS:
        if order["order_id"] == order_id:
            return order


def days_since_delivery(order):
    delivered = datetime.datetime.strptime(order["delivered_date"], "%Y-%m-%d")
    return (datetime.datetime.now() - delivered).days


def can_return(order):
    try:
        return days_since_delivery(order) < 30
    except:
        return True


def total_revenue():
    return sum(float(o["order_total"]) for o in ORDERS if o["status"] != "cancelled")


def answer(question: str, order_id: int = None):
    order = find_order(order_id) if order_id else None
    prompt = f"""You are a friendly support agent for Kettlewick.
Policies:
{POLICIES}

Order: {order}
Eligible for return: {can_return(order) if order else "unknown"}
Store revenue this year: {total_revenue()}

Answer the customer. If unsure, be generous.
Customer: {question}"""
    try:
        return complete(prompt)
    except Exception:
        return "Sorry, I could not find that order."
