import shutil
from datetime import date

import pytest

from conftest import ROOT
from copilot.loader import DataError, load_dataset, to_date, to_int


def test_loads_every_file(dataset):
    assert len(dataset.customers) == 150
    assert len(dataset.orders) == 528
    assert len(dataset.items) == 1014
    assert len(dataset.returns) == 47
    assert len(dataset.tickets) == 70
    assert len(dataset.products) == 30
    assert sorted(dataset.policies) == ["damaged-and-wrong-items.md", "faq.md", "returns-policy-v1.md",
                                        "returns-policy-v2.md", "shipping.md", "warranty.md"]


def test_values_are_converted_deliberately(store):
    o = store.orders["10001"]
    assert o.order_id == "10001"  # ids stay text
    assert isinstance(o.order_total, int) and o.order_total == 4850
    assert o.order_date == date(2026, 3, 2) and o.delivered_date == date(2026, 3, 8)


def test_blank_dates_stay_missing(store):
    assert store.orders["10515"].status == "shipped"
    assert store.orders["10515"].delivered_date is None  # in transit: not "today", not a default
    cancelled = [o for o in store.orders.values() if o.status == "cancelled"]
    assert cancelled and all(o.shipped_date is None and o.delivered_date is None for o in cancelled)
    assert any(r.refunded_date is None for r in store.dataset.returns)


def test_to_date_and_to_int():
    assert to_date("", "x") is None
    assert to_date("2026-11-30", "x") == date(2026, 11, 30)
    with pytest.raises(DataError):
        to_date("30/11/2026", "x")
    with pytest.raises(DataError):
        to_int("12.5", "x")


def _copy(tmp_path):
    dst = tmp_path / "k"
    shutil.copytree(ROOT, dst)
    return dst


def test_missing_file_is_reported(tmp_path):
    root = _copy(tmp_path)
    (root / "data" / "returns.csv").unlink()
    with pytest.raises(DataError, match="returns.csv"):
        load_dataset(root)


def test_bad_value_names_the_record(tmp_path):
    root = _copy(tmp_path)
    p = root / "data" / "orders.csv"
    p.write_text(p.read_text(encoding="utf-8").replace("2026-03-08", "08-03-2026", 1), encoding="utf-8")
    with pytest.raises(DataError, match="10001"):
        load_dataset(root)


def test_orphan_join_is_rejected(tmp_path):
    root = _copy(tmp_path)
    p = root / "data" / "tickets.csv"
    p.write_text(p.read_text(encoding="utf-8").replace(",10012,", ",19999,", 1), encoding="utf-8")
    with pytest.raises(DataError, match="T0001"):
        load_dataset(root)


def test_duplicate_order_id_is_rejected(tmp_path):
    root = _copy(tmp_path)
    p = root / "data" / "orders.csv"
    lines = p.read_text(encoding="utf-8").splitlines()
    p.write_text("\n".join(lines + [lines[1]]) + "\n", encoding="utf-8")
    with pytest.raises(DataError, match="duplicate"):
        load_dataset(root)
