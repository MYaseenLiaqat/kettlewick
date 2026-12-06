from datetime import date

import pytest

from copilot.dates import add_business_days, add_months, is_business_day
from copilot.policy import RETURN_RULES, PolicyBook, PolicyError, return_rules


def test_business_days_skip_sunday_only():
    fri = date(2026, 11, 27)
    assert add_business_days(fri, 1) == date(2026, 11, 28)  # Saturday counts
    assert add_business_days(fri, 2) == date(2026, 11, 30)  # Sunday skipped
    assert not is_business_day(date(2026, 11, 29))


def test_holidays_are_skipped():
    assert add_business_days(date(2026, 11, 27), 2, frozenset({date(2026, 11, 30)})) == date(2026, 12, 1)


def test_add_months_clamps_to_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 3, 8), 12) == date(2027, 3, 8)


def test_policy_version_follows_order_date_not_today(policies):
    assert policies.returns_for(date(2026, 6, 30)).version == "1"
    assert policies.returns_for(date(2026, 7, 1)).version == "2"
    assert policies.returns_for(date(2026, 11, 29)).version == "2"


def test_no_policy_before_first_effective_date(policies):
    with pytest.raises(PolicyError):
        policies.returns_for(date(2025, 12, 31))


def test_unknown_version_has_no_rules():
    book = PolicyBook({"returns-policy-v3.md": "# v3\nEffective 1 January 2027."})
    with pytest.raises(PolicyError):
        return_rules(book.returns_for(date(2027, 1, 2)))


@pytest.mark.parametrize("version", ["1", "2"])
def test_every_coded_rule_is_backed_by_a_line_in_the_policy_file(policies, version):
    """If someone edits a policy file, this fails instead of the code silently drifting."""
    rules, doc = RETURN_RULES[version], policies.docs[f"returns-policy-v{version}.md"]
    for needle in (rules.window_needle, rules.day0_needle, rules.fee_needle, rules.refund_needle, rules.final_sale_needle,
                   rules.cod_needle):
        if needle:
            assert policies.quote(doc.filename, needle).passage


def test_quote_must_match_exactly_one_line(policies):
    with pytest.raises(PolicyError):
        policies.quote("shipping.md", "this sentence is not in the file")
    with pytest.raises(PolicyError):
        policies.quote("shipping.md", "business days")  # appears on several lines


def test_applies_to_is_derived_from_files(policies):
    assert "2026-01-01 to before 2026-07-01" in policies.applies_to(policies.docs["returns-policy-v1.md"])
    assert "on or after 2026-07-01" in policies.applies_to(policies.docs["returns-policy-v2.md"])
