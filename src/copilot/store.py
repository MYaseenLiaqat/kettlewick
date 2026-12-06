"""In-memory indexes and data functions. Nothing here touches a model."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .loader import Customer, Dataset, Order, OrderItem, Product, Return, Ticket


@dataclass(frozen=True)
class Period:
    year: int
    month: int | None = None  # None = the whole year

    def label(self) -> str:
        if self.month is None:
            return str(self.year)
        names = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                 "October", "November", "December"]
        return f"{names[self.month - 1]} {self.year}"

    def contains(self, d) -> bool:
        return d is not None and d.year == self.year and (self.month is None or d.month == self.month)


class Store:
    def __init__(self, ds: Dataset):
        self.dataset = ds
        self.customers: dict[str, Customer] = {c.customer_id: c for c in ds.customers}
        self.products: dict[str, Product] = {p.sku: p for p in ds.products}
        self.orders: dict[str, Order] = {o.order_id: o for o in ds.orders}
        self._items: dict[str, list[OrderItem]] = defaultdict(list)
        for i in ds.items:
            self._items[i.order_id].append(i)
        self._returns: dict[str, list[Return]] = defaultdict(list)
        for r in ds.returns:
            self._returns[r.order_id].append(r)

    # lookups -------------------------------------------------------------
    def order(self, order_id: str) -> Order | None:
        return self.orders.get(order_id)

    def customer(self, customer_id: str) -> Customer | None:
        return self.customers.get(customer_id)

    def items(self, order_id: str) -> list[OrderItem]:
        return sorted(self._items.get(order_id, []), key=lambda i: i.line_no)

    def returns_for(self, order_id: str) -> list[Return]:
        return list(self._returns.get(order_id, []))

    def orders_of(self, customer_id: str) -> list[Order]:
        return sorted((o for o in self.orders.values() if o.customer_id == customer_id),
                      key=lambda o: (o.order_date, o.order_id))

    def customers_named(self, name: str) -> list[Customer]:
        return [c for c in self.customers.values() if c.name.lower() == name.lower()]

    def tickets(self, status: str | None = None, customer_id: str | None = None) -> list[Ticket]:
        return [t for t in self.dataset.tickets
                if (status is None or t.status == status) and (customer_id is None or t.customer_id == customer_id)]

    # counts and totals ----------------------------------------------------
    def filter_orders(self, *, status=None, period: Period | None = None, shipping_method=None,
                      payment_method=None, customer_id=None) -> list[Order]:
        """Orders matching every given filter. The period applies to order_date."""
        return [o for o in self.dataset.orders
                if (status is None or o.status == status)
                and (period is None or period.contains(o.order_date))
                and (shipping_method is None or o.shipping_method == shipping_method)
                and (payment_method is None or o.payment_method == payment_method)
                and (customer_id is None or o.customer_id == customer_id)]

    def filter_returns(self, *, period: Period | None = None, by: str = "requested_date",
                       customer_id=None) -> list[Return]:
        """Return records whose `by` date ('requested_date' or 'refunded_date') falls in the period."""
        if by not in ("requested_date", "refunded_date"):
            raise ValueError(by)
        out = []
        for r in self.dataset.returns:
            if period is not None and not period.contains(getattr(r, by)):
                continue
            if customer_id is not None and self.orders[r.order_id].customer_id != customer_id:
                continue
            out.append(r)
        return out
