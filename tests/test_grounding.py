from copilot import evidence as ev
from copilot.grounding import check, extract

EVIDENCE = [ev.record("orders", "10452", "delivered_date", "2026-10-27"), ev.record("orders", "10452", "order_total", 9250),
            ev.computed("return_last_day", "2026-11-26", "delivered_date + 30 days"),
            {"source": "policy", "document": "returns-policy-v2.md", "version": "2", "passage": "Return shipping costs PKR 250."}]


def test_grounded_answer_passes():
    assert check("Order 10452 was delivered on 2026-10-27; last day 26 November 2026; total PKR 9,250.", EVIDENCE) == []


def test_invented_order_number_is_caught():
    assert any("10453" in p for p in check("Order 10453 was delivered.", EVIDENCE))


def test_wrong_amount_is_caught():
    assert any("9520" in p for p in check("The total was PKR 9,520.", EVIDENCE))


def test_wrong_date_is_caught_in_any_format():
    assert any("2026-11-27" in p for p in check("The last day was 27 November 2026.", EVIDENCE))
    assert any("2026-11-27" in p for p in check("The last day was November 27, 2026.", EVIDENCE))
    assert any("2026-11-27" in p for p in check("The last day was 2026-11-27.", EVIDENCE))


def test_other_identifiers_are_checked():
    assert any("C002" in p for p in check("Customer C002 asked.", EVIDENCE))
    assert any("T0001" in p for p in check("Ticket T0001 says.", EVIDENCE))


def test_policy_numbers_allowed_only_if_quoted():
    assert check("Return shipping costs PKR 250.", EVIDENCE) == []
    assert any("600" in p for p in check("Return shipping costs PKR 600.", EVIDENCE))


def test_forbidden_text_is_caught():
    assert check("Contact sara@example.com", EVIDENCE, forbidden_text=["sara@example.com"])


def test_extract_normalises():
    f = extract("PKR 10,100 on 3rd March 2026 for KW-SA-002 and R0001")
    assert f.numbers == {"10100"} and f.ids == {"KW-SA-002", "R0001"}
    assert any(d.isoformat() == "2026-03-03" for d in f.dates)
