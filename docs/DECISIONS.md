# Part B decision log

"Approved" means you approved it in chat (you said "Yes" to the plan, which included these). "Default" means I
chose it while building and it was not separately approved: please challenge any of them.

| # | Decision | Options considered | Chosen | Why this fits the requirements (ASSIGNMENT.md Part B item) | Decided by | Where |
|---|---|---|---|---|---|---|
| 1 | Data loader | pandas; stdlib `csv` + dataclasses | `csv` + typed dataclasses, explicit conversion, `DataError` on bad rows/joins | Item 1: values are text, blank dates must stay missing; pandas would infer types silently | Approved | `loader.py` |
| 2 | Data store | SQLite/Postgres; in-memory dicts | in-memory indexes | 528 orders, read-only; matches DESIGN.md 3.2 | Approved (per design) | `store.py` |
| 3 | Framework | LangChain-style; plain FastAPI | plain FastAPI, no agent framework | Item 3; keeps the grounding path visible and small | Approved | `api.py` |
| 4 | Question routing | model classifies intent; text-to-SQL; rule-based router | rules (keywords/regex) | The raw question never reaches a model (item 6), routing is unit-testable. Cost: odd phrasings get refused | Approved | `router.py` |
| 5 | Policy version | by today's date; by order date | by order date; latest `effective_from` <= order_date | Item 2: "the version in force for that order" | Approved | `policy.py` |
| 6 | Where policy numbers live | parse from text; hard-code | hard-code in `ReturnRules`, each tied to a quoted line; a test fails if a line changes | Evidence must quote the passage; protects against silent drift | Approved (design) / details: Default | `policy.py`, `tests/test_dates_policy.py` |
| 7 | Audience | one mode; explicit field | `audience` = agent (default) or customer; customer must bind via `order_id`/`customer_id` | Item 5 | Approved | `router.py`, `api.py` |
| 8 | Customer-mode scope | allow aggregates with filtering; refuse | refuse counts/totals/summaries and any other customer's id/order | Item 5: no internal figures or other customers' details | Default | `router.py` |
| 9 | Grounding check | model judge; regex on ids/amounts/dates | regex over all ids, numbers and dates vs evidence; reworded text must also keep every fact | Item 4; deterministic. Limits in README | Approved (design) | `grounding.py`, `service.py` |
| 10 | On grounding failure | return anyway with warning; template; refuse | try template (also checked), else `refused` with no answer text | Item 4: never return an unverified answer | Approved | `service.py` |
| 11 | Model role | model writes answers; model rewords everything; model rewords only plain facts | template first; the model may reword only order lookups and counts/totals, result re-checked; policy decisions (Yes/No, deadlines, warranty, fees) and ticket summaries always use the template; the model never sees the raw question | Items 4 and 6; stops a model flipping a policy decision | Approved (scope); narrowed at your request in the close-out | `service.py` (`REWORDABLE`), `llm.py` |
| 12 | Provider and model | local Ollama; Gemini free; Groq free | Groq free plan via OpenAI-compatible API (plain httpx) behind a `complete()` interface; no key means template only. Model `openai/gpt-oss-20b` (tested live; `llama-3.3-70b-versatile` returned an HTTP error). TLS checked against the OS certificate store (`truststore`) | You asked for a free hosted API; Groq limits fit ~15 questions (unverified) | Provider approved; model and TLS change: Default | `llm.py`, `settings.py` |
| 13 | Data sent to provider | whole record; facts only | finished lookup/count answer text only; no names, emails, ticket text or raw question; answers containing a customer id are not sent | You asked to minimise personal data | Approved; narrowed at your request | `service.py` |
| 14 | Ticket classification | send ticket text to the model; keywords first then model; keywords only | keyword rules in Python only (English and Roman Urdu); a ticket they cannot label is marked for an agent to read; no ticket text goes to Groq | Items 4 and 6; you asked for classification to stay in Python | Approved at your request (replaces an earlier plan to send redacted leftovers) | `router.py`, `facts.py` |
| 15 | Holidays | invent a list; assume none | none by default; `HOLIDAYS` setting; stated in the answer | No list supplied | Approved | `settings.py`, `facts.py` |
| 16 | Provider failure / no key | HTTP error; template | verified template answer, method says why | DESIGN.md allowed this if checks still pass | Approved | `service.py` |
| 17 | Unknown order / customer id | refuse; ask | `needs_clarification` (likely a typo) | Item 3 statuses | Default | `router.py` |
| 18 | Refund action wording | ignore; refuse; answer + note | "approve/issue/process refund" with no order is `refused`; with an order the facts are returned plus a no-approval note | Item 6 | Default | `router.py`, `service.py` |
| 19 | "Orders cancelled in <month>" | by cancel date; by order date | by order date, with a note that no cancel date exists | Data has no cancellation date | Default | `facts.py` |
| 20 | Revenue/total definition | any; stated | sum of `order_total` over non-cancelled orders, noted as before refunds | "say what was counted" | Default | `facts.py` |
| 21 | Warranty end | exclusive; inclusive | delivery date + N months, last covered day inclusive | Policy silent | Default | `facts.py` |
| 22 | Design file name | keep `docs/design.md`; rename | renamed to `docs/DESIGN.md` (staged with `git mv`, not committed) | You asked for the tracked path to be `docs/DESIGN.md` | Approved | `docs/DESIGN.md` |
