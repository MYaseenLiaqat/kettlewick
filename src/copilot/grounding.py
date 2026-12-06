"""The grounding check: every id, number and date in an answer must appear in the evidence.

It is deliberately strict and one-directional: anything the answer says that the evidence
does not contain is reported. Known limits (see README): spelled-out numbers ("fourteen")
and relative dates ("next Tuesday") are not detected.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable

_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]
_MONTH_RE = "|".join(m + r"\w*" for m in _MONTHS)
_MONTH_NUM = {m[:3]: i for i, m in enumerate(_MONTHS, start=1)}

ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DAY_MONTH_YEAR = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_RE})\s*,?\s+(\d{{4}})\b", re.I)
MONTH_DAY_YEAR = re.compile(rf"\b({_MONTH_RE})\s+(\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s+(\d{{4}})\b", re.I)
IDENTIFIER = re.compile(r"\b(?:[CTR]\d{3,4}|KW-[A-Z]{2}-\d{3})\b")
NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?![\w])")


@dataclass
class Found:
    ids: set[str] = field(default_factory=set)
    dates: set[date] = field(default_factory=set)
    numbers: set[str] = field(default_factory=set)  # normalised: no thousands commas


def _month(name: str) -> int | None:
    return _MONTH_NUM.get(name.lower()[:3])


def extract(text: str) -> Found:
    found = Found()

    def take_date(y: int, m: int, d: int) -> None:
        try:
            found.dates.add(date(y, m, d))
        except ValueError:
            found.numbers.update({str(y), str(d)})  # impossible date: fall back to checking its numbers

    def cut(pattern: re.Pattern, handler) -> None:
        nonlocal text
        for m in pattern.finditer(text):
            handler(m)
        text = pattern.sub(" ", text)

    cut(ISO_DATE, lambda m: take_date(int(m[1]), int(m[2]), int(m[3])))
    cut(DAY_MONTH_YEAR, lambda m: take_date(int(m[3]), _month(m[2]) or 0, int(m[1])))
    cut(MONTH_DAY_YEAR, lambda m: take_date(int(m[3]), _month(m[1]) or 0, int(m[2])))
    found.ids.update(IDENTIFIER.findall(text))
    text = IDENTIFIER.sub(" ", text)
    for m in NUMBER.finditer(text):
        found.numbers.add(m[1].replace(",", "") + (m[2] or ""))
    return found


def flatten(evidence: Iterable[Any]) -> str:
    """All scalar values in the evidence (except the 'source' tag) as one text blob."""
    parts: list[str] = []

    def walk(v: Any, key: str = "") -> None:
        if v is None or key == "source":
            return
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)
        elif isinstance(v, (list, tuple, set)):
            for x in v:
                walk(x, key)
        else:
            parts.append(str(v))

    for item in evidence:
        walk(item)
    return "\n".join(parts)


def check(answer: str, evidence: list[dict], *, forbidden_text: Iterable[str] = ()) -> list[str]:
    """Return a list of problems; an empty list means every claim is backed by the evidence."""
    allowed = extract(flatten(evidence))
    got = extract(answer)
    problems = [f"identifier {i} is not in the evidence" for i in sorted(got.ids - allowed.ids)]
    problems += [f"date {d.isoformat()} is not in the evidence" for d in sorted(got.dates - allowed.dates)]
    problems += [f"number {n} is not in the evidence" for n in sorted(got.numbers - allowed.numbers)]
    low = answer.lower()
    problems += [f"contains text that must not appear: {t}" for t in forbidden_text if t and t.lower() in low]
    return problems
