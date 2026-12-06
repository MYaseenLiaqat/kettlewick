"""Load the CSV files and policy documents.

Every CSV value arrives as text. Conversion to int/date happens in the small
functions below, so each conversion is explicit. A blank date becomes None
(the event has not happened); it is never replaced by a default.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path


class DataError(Exception):
    """The data folder is missing something or contains a value we cannot trust."""


def to_date(value: str, where: str) -> date | None:
    if value == "":
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DataError(f"{where}: bad date {value!r}") from None


def to_int(value: str, where: str) -> int:
    try:
        return int(value)
    except ValueError:
        raise DataError(f"{where}: expected a whole number, got {value!r}") from None


def to_int_or_none(value: str, where: str) -> int | None:
    return None if value == "" else to_int(value, where)


def _required_date(value: str, where: str) -> date:
    d = to_date(value, where)
    if d is None:
        raise DataError(f"{where}: date is required but blank")
    return d


def read_rows(path: Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.is_file():
        raise DataError(f"missing data file: {path}")
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            raise DataError(f"{path.name}: missing columns {missing}")
        rows = []
        for n, row in enumerate(reader, start=2):
            if None in row or None in row.values():
                raise DataError(f"{path.name} line {n}: wrong number of columns")
            rows.append({k: v.strip() for k, v in row.items()})
    return rows


@dataclass(frozen=True)
class Customer:
    customer_id: str
    name: str
    city: str
    tier: str
    email: str
    joined_date: date | None


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    category: str
    price: int
    final_sale: bool
    warranty_months: int


@dataclass(frozen=True)
class Order:
    order_id: str
    customer_id: str
    order_date: date
    status: str
    shipping_method: str
    payment_method: str
    items_subtotal: int
    shipping_fee: int
    order_total: int
    shipped_date: date | None
    delivered_date: date | None


@dataclass(frozen=True)
class OrderItem:
    order_id: str
    line_no: int
    sku: str
    quantity: int
    unit_price: int


@dataclass(frozen=True)
class Return:
    return_id: str
    order_id: str
    sku: str
    quantity: int
    reason: str
    requested_date: date
    received_date: date | None
    refunded_date: date | None
    refund_amount: int | None


@dataclass(frozen=True)
class Ticket:
    ticket_id: str
    created_date: date
    customer_id: str
    order_id: str
    channel: str
    status: str
    text: str


@dataclass(frozen=True)
class Dataset:
    customers: list[Customer]
    products: list[Product]
    orders: list[Order]
    items: list[OrderItem]
    returns: list[Return]
    tickets: list[Ticket]
    policies: dict[str, str]  # filename -> full text


def _unique(ids: list[str], what: str) -> set[str]:
    seen = set(ids)
    if len(seen) != len(ids):
        raise DataError(f"duplicate {what}")
    return seen


def load_dataset(root: Path) -> Dataset:
    """`root` contains data/ and policies/."""
    root = Path(root)
    data = root / "data"

    customers = []
    for r in read_rows(data / "customers.csv", ("customer_id", "name", "city", "tier", "email", "joined_date")):
        if r["tier"] not in ("Standard", "Gold"):
            raise DataError(f"customers.csv {r['customer_id']}: unknown tier {r['tier']!r}")
        customers.append(Customer(r["customer_id"], r["name"], r["city"], r["tier"], r["email"],
                                  to_date(r["joined_date"], f"customers.csv {r['customer_id']} joined_date")))

    products = []
    for r in read_rows(data / "products.csv", ("sku", "name", "category", "price", "final_sale", "warranty_months")):
        w = f"products.csv {r['sku']}"
        if r["final_sale"] not in ("Y", "N"):
            raise DataError(f"{w}: final_sale must be Y or N, got {r['final_sale']!r}")
        products.append(Product(r["sku"], r["name"], r["category"], to_int(r["price"], w + " price"),
                                r["final_sale"] == "Y", to_int(r["warranty_months"], w + " warranty_months")))

    orders = []
    for r in read_rows(data / "orders.csv", ("order_id", "customer_id", "order_date", "status", "shipping_method",
                                             "payment_method", "items_subtotal", "shipping_fee", "order_total",
                                             "shipped_date", "delivered_date")):
        w = f"orders.csv {r['order_id']}"
        orders.append(Order(
            r["order_id"], r["customer_id"], _required_date(r["order_date"], w + " order_date"), r["status"],
            r["shipping_method"], r["payment_method"],
            to_int(r["items_subtotal"], w + " items_subtotal"), to_int(r["shipping_fee"], w + " shipping_fee"),
            to_int(r["order_total"], w + " order_total"),
            to_date(r["shipped_date"], w + " shipped_date"), to_date(r["delivered_date"], w + " delivered_date")))

    items = []
    for r in read_rows(data / "order_items.csv", ("order_id", "line_no", "sku", "quantity", "unit_price")):
        w = f"order_items.csv order {r['order_id']} line {r['line_no']}"
        items.append(OrderItem(r["order_id"], to_int(r["line_no"], w), r["sku"],
                               to_int(r["quantity"], w + " quantity"), to_int(r["unit_price"], w + " unit_price")))

    returns = []
    for r in read_rows(data / "returns.csv", ("return_id", "order_id", "sku", "quantity", "reason", "requested_date",
                                              "received_date", "refunded_date", "refund_amount")):
        w = f"returns.csv {r['return_id']}"
        returns.append(Return(
            r["return_id"], r["order_id"], r["sku"], to_int(r["quantity"], w + " quantity"), r["reason"],
            _required_date(r["requested_date"], w + " requested_date"),
            to_date(r["received_date"], w + " received_date"), to_date(r["refunded_date"], w + " refunded_date"),
            to_int_or_none(r["refund_amount"], w + " refund_amount")))

    tickets = []
    for r in read_rows(data / "tickets.csv", ("ticket_id", "created_date", "customer_id", "order_id", "channel",
                                              "status", "text")):
        w = f"tickets.csv {r['ticket_id']}"
        tickets.append(Ticket(r["ticket_id"], _required_date(r["created_date"], w + " created_date"),
                              r["customer_id"], r["order_id"], r["channel"], r["status"], r["text"]))

    policy_dir = root / "policies"
    if not policy_dir.is_dir():
        raise DataError(f"missing policies folder: {policy_dir}")
    policies = {p.name: p.read_text(encoding="utf-8-sig") for p in sorted(policy_dir.glob("*.md"))}
    if not policies:
        raise DataError(f"no policy .md files in {policy_dir}")

    # Referential integrity: a broken join would silently give wrong answers later.
    _unique([c.customer_id for c in customers], "customer_id")
    _unique([p.sku for p in products], "sku")
    order_ids = _unique([o.order_id for o in orders], "order_id")
    _unique([r.return_id for r in returns], "return_id")
    _unique([t.ticket_id for t in tickets], "ticket_id")
    customer_ids = {c.customer_id for c in customers}
    skus = {p.sku for p in products}
    for o in orders:
        if o.customer_id not in customer_ids:
            raise DataError(f"order {o.order_id}: unknown customer {o.customer_id}")
    for i in items:
        if i.order_id not in order_ids or i.sku not in skus:
            raise DataError(f"order_items: order {i.order_id} line {i.line_no} references unknown order or sku")
    for r in returns:
        if r.order_id not in order_ids or r.sku not in skus:
            raise DataError(f"return {r.return_id} references unknown order or sku")
    for t in tickets:
        if t.order_id not in order_ids or t.customer_id not in customer_ids:
            raise DataError(f"ticket {t.ticket_id} references unknown order or customer")

    return Dataset(customers, products, orders, items, returns, tickets, policies)
