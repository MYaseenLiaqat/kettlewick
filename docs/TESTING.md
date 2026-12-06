# Testing

Run: `python -m pytest -q` (no key, no network; the model is a mock).

## Seven example questions (ASSIGNMENT.md)

Expected values were worked out from the CSVs and policy files, not from the service. "Auto" is the pytest
test that asserts it; "Manual" is a request made to the running service on 2026-12-06 (see Results).

| Kind | Question | Expected status | Expected answer and evidence | Auto | Manual |
|---|---|---|---|---|---|
| Lookup | Where is order 10515? | answered | status shipped, dispatched 2026-11-27, no delivery date (blank), window 2026-12-01 to 2026-12-03 (standard, 3-5 business days, Mon-Sat); evidence: orders 10515 fields, computed window, 2 shipping.md passages | `test_lookup` | yes |
| Count | How many orders were cancelled in September 2026? | answered | 3 orders: 10365, 10397, 10409; evidence: one query item with count and ids | `test_count` | yes |
| Policy | Do Gold customers pay for return shipping? | answered | v2 (orders from 2026-07-01): free; v1 (before): PKR 250 deducted; evidence: quoted passages from both versions | `test_policy_names_versions` | yes |
| Data + policy | Can the customer on order 10452 still return it? | answered | No. Standard customer, delivered 2026-10-27, v2 30 days, last day 2026-11-26, today 2026-11-30; evidence: order/customer records, computed deadline, v2 passages | `test_data_plus_policy`, `test_return_deadline_for_every_delivered_order` (455 orders) | yes |
| Summarise | Summarise the open tickets and what each customer needs. | answered | T0068 (C015, order 10497), T0069 (C087, 10511), T0070 (C024, 10517) and nothing else | `test_summarise_open_tickets` | yes |
| Out of scope | What is our profit margin on air fryers? | refused | no figures, no evidence | `test_out_of_scope_is_refused` | yes |
| Ambiguous | Has my order arrived? | needs_clarification | asks for the order number, no evidence | `test_ambiguous_asks_for_what_it_needs` | yes |

## Required safeguards

| Requirement | Tests |
|---|---|
| Loading, blank dates, bad data | `test_loader.py` (8 tests: counts, types, blank dates stay missing, missing file, bad value, orphan join, duplicate id) |
| Policy version by order date; every coded rule matches a policy line | `test_dates_policy.py` |
| Data functions (deadlines, final sale, COD, fees, refund total) checked against CSV text | `test_store_facts.py` |
| Grounding check blocks invented ids, amounts, dates | `test_grounding.py`; `test_model_that_invents_a_fact_is_not_returned`, `test_unverifiable_answer_is_withheld` |
| Model cannot change facts or a Yes/No decision | `test_model_cannot_flip_a_yes_no_policy_decision`, `test_model_that_drops_a_fact_is_not_returned` |
| Ambiguous, missing, unknown identifiers | `test_unknown_order`, `test_order_and_customer_that_do_not_match`, `test_duplicate_customer_name_is_not_guessed`, `test_two_orders_in_one_question`, `test_missing_data_is_not_invented` |
| Customer isolation and privacy | `test_customer_draft_*` (5), `test_answers_naming_customers_are_not_sent_to_the_model` |
| Injection and ticket text | `test_injection_cannot_approve_a_refund`, `test_question_text_never_reaches_the_model`, `test_unclear_ticket_is_flagged_for_an_agent_and_never_sent_to_the_model` |
| Provider failure / no key | `test_provider_failure_falls_back_to_verified_template`, `test_service_starts_and_answers_with_no_key` |
| Input validation, default audience | `test_bad_request_is_rejected`, `test_default_audience_is_agent` |

## Results (2026-12-06)

- `python -m pytest -q` in the project: **74 passed, 1 warning** (Starlette deprecation notice). This includes `test_manual_check_page_is_served_and_self_contained` and the five tests in `tests/test_eval.py` (Part C; evaluation results are in `eval/RESULTS.md`).
- Same command in a copy of the project made without `.env` (new virtualenv, `pip install -r requirements.txt`): **70 passed** before I removed two redundant tests; I did not re-run the copy after that removal.
- Mutation checks: with the grounding check switched off, 8 tests failed (earlier version of the suite). With the Yes/No gate bypassed, `test_model_cannot_flip_a_yes_no_policy_decision` failed and the rest passed.
- Startup check in that copy (no `.env`, no key): `python run.py` started; `GET /health` returned `{"ok":true,"today":"2026-11-30","orders":528,"model":"none"}`.
- Manual: all seven example questions sent to that running copy. Statuses were answered, answered, answered, answered, answered, refused, needs_clarification, as expected. The returned ids, dates and counts matched the expected values above; the answer for 10452 said No with last day 2026-11-26.
- Manual, live model (real `.env`, key not displayed): `openai/gpt-oss-20b` reworded the 10515 lookup and the September count; the 10495 return question and the ticket summary used the template (not sent to the model), as designed.

- Manual-check page: `python run.py` then `GET /` returned 200 text/html and `/ask` answered "Where is order 10515?" (this run had the real `.env`, so the lookup used the live model). The page's JavaScript passed `node --check`.

## Not tested

- The manual-check page was not driven in a browser: clicking Ask, saving to localStorage, editing review fields, the JSON download and Clear history are untested.

- The live Groq call is not covered by automated tests. Only the manual runs above.
- The 10-second timeout and rate-limit (429) behaviour were not exercised live; the mock covers "provider raised an error".
- Zero data retention in the owner's Groq account was not checked.
