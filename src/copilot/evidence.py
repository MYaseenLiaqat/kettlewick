"""Evidence items. Every fact in an answer must trace to one of these."""
from __future__ import annotations

from datetime import date
from typing import Any

from .policy import Quote


def iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, date) else v


def record(table: str, record_id: str, field: str, value: Any) -> dict:
    """A value read straight from a CSV record. A blank date is shown as null (not recorded)."""
    return {"source": "record", "table": table, "id": record_id, "field": field, "value": iso(value)}


def computed(name: str, value: Any, detail: str) -> dict:
    """A value our code calculated, with how."""
    return {"source": "computed", "name": name, "value": iso(value), "detail": detail}


def query(table: str, description: str, **values: Any) -> dict:
    """The result of a filter/aggregate over a table, with the matching ids."""
    return {"source": "query", "table": table, "description": description,
            **{k: iso(v) for k, v in values.items()}}


def request(field: str, value: Any) -> dict:
    """A value the caller supplied (echoed so a reply can mention it)."""
    return {"source": "request", "field": field, "value": value}


def policy(q: Quote) -> dict:
    return {"source": "policy", "document": q.filename, "version": q.version,
            "effective_from": iso(q.effective_from), "passage": q.passage}


def dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in items:
        key = repr(sorted(it.items(), key=lambda kv: kv[0]))
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out
