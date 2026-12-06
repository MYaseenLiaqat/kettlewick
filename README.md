# Kettlewick Support Copilot

A small FastAPI service that answers support-agent questions from the Kettlewick CSV files and policy documents. Python does every lookup, join, count, total, date calculation and policy choice. A model is optional and only rewords two kinds of finished answer. A grounding check blocks any answer whose order numbers, amounts or dates are not in the evidence. It drafts only. It never approves or sends anything.

## Status

| Part | State |
|---|---|
| A. Design | Done: `docs/DESIGN.md` |
| B. Service | Done: `src/`, tests in `tests/` |
| C. Evaluation | Done: `eval/` (30 questions, results in `eval/RESULTS.md`) |
| D. Review of AI code | Done: `review/support_bot.py`, `review/REVIEW.md`, tests in `tests/test_review_support_bot.py` (work is on the `part-d-review` branch) |
| E. Live session | Not done yet. It happens after submission. |

What changed from the design, and why: `docs/DESIGN-DRIFT.md`. Decision log: `docs/DECISIONS.md`. AI use: `AI_LOG.md`.

## How to run it

From the repository root (Windows, tested on Python 3.13):

```
pip install -r requirements.txt
python run.py
```

`python run.py` is the one startup command. It needs no `.env` and no key: without a key the service uses its own checked template wording. It listens on http://127.0.0.1:8000.

```
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" -d "{\"question\": \"Where is order 10515?\"}"
```

**Manual-check page:** open http://127.0.0.1:8000/ in a browser. Ask a question, read the answer, method and evidence, and record your own expected answer, notes and a verdict (Unchecked, Correct, Mismatch) for each entry. History stays in that browser (localStorage, tied to the exact address) and can be downloaded as JSON. Only the question is sent to `/ask`. There is no login, so use it on localhost only.

### Add the model (optional)

1. Create a free key in the Groq console and check your rate limits there. The default model is `openai/gpt-oss-20b` (set `LLM_MODEL` to change it).
2. Copy `.env.example` to `.env` (git-ignored) and set `GROQ_API_KEY`, or set it in your shell (PowerShell: `$env:GROQ_API_KEY = "..."`). Never commit the key.
3. Restart. `/health` then reports `"model": "groq:<model>"`.

All settings (`DATA_DIR`, `TODAY`, `HOLIDAYS`, `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_TIMEOUT_S`, `GROQ_API_KEY`) are environment variables; `.env.example` lists each one with a placeholder. `TODAY` defaults to `2026-11-30`. `DATA_DIR` defaults to `kettlewick` and must contain `data/` and `policies/`. To use another provider, add a class with `complete(system, user) -> str` in `src/copilot/llm.py` and select it in `build_provider`.

### API

`POST /ask` with `{"question": "...", "order_id": "10452"?, "customer_id": "C001"?, "audience": "agent"|"customer"}` (`audience` defaults to `agent`). It returns `{answer, evidence, method, status}`, where `status` is `answered`, `refused` or `needs_clarification`. `evidence` lists record values (table, id, field, value), computed values (with how), query results, and quoted policy passages (file, version, effective date, passage).

Customer drafts (`"audience": "customer"`) need `order_id` or `customer_id`, use only that customer's records, refuse counts, totals and summaries, and refuse any mention of another customer's order or id.

### Tests and evaluation

```
python -m pytest -q                     # no key and no network needed; the model is mocked
python eval/run_eval.py --name check --no-model && python eval/score.py eval/runs/check.jsonl   # offline, 30 questions
```

- `python -m pytest -q` covers the service (Part B), the evaluation set and scorer (Part C) and the review fixes (Part D). The exact result is in `docs/TESTING.md`.
- `eval/RESULTS.md` has the results by question kind, cost and latency, three failure analyses and the experiment. The first run scored 24 of 30; after six small fixes the offline run scores 30 of 30. The 30 are my own questions and I fixed the service after seeing them, so that is a regression check, not a forecast for new questions.
- The retrieval experiment needs an extra, optional install: `pip install -r eval/requirements-eval.txt`, then `python eval/retrieval_experiment.py`. It downloads a small embedding model once into `eval/.model_cache/` (git-ignored) and sends no project data anywhere.

## What works

- All seven question kinds are answered from the CSVs and policies, with evidence: lookup, count/total, policy, order plus policy, ticket summary, out of scope (refused) and ambiguous (asks for the order). In a clean copy with no `.env` or key, the seven example questions from the assignment returned the expected status (`docs/TESTING.md`).
- The policy version is chosen by the order date and the customer's tier. A test recomputes the return deadline for 455 delivered orders from the raw CSV text.
- The grounding check blocks any answer with an id, number or date that is not in the evidence. Customer drafts use only that customer's records, and ticket text cannot change what the service does.
- The service starts and answers with no key (template wording). With a Groq key, the model may reword order lookups and counts/totals only.
- My evaluation (`eval/RESULTS.md`): 24 of 30 questions passed on the first run, and 30 of 30 offline after six small fixes. The 30 are my own questions and I fixed the service after seeing them, so that is a regression check, not a forecast for new questions.
- The Part D module is fixed with tests that failed on the original code (`review/REVIEW.md`).
- `python -m pytest -q`: 78 passed, no key and no network.

## What does not work

- **Unusual phrasings.** The router is rule-based (keywords and patterns), so an unfamiliar way of asking is refused or sent for clarification, not guessed. This is the first thing I would improve. The first evaluation run found six such gaps, which are fixed; there will be others.
- **Live model behaviour is barely tested.** The automated tests use a mock model. The live Groq call was tried by hand and in the Part C runs (13 calls). Timeout and rate-limit (429) behaviour were not exercised live.
- **The manual-check page** was never driven in a browser; only its JavaScript syntax and its HTTP responses were checked.
- **Part D module** (`review/support_bot.py`): it still reads `data/` relative to the working folder and does not check who is asking about an order. See `review/REVIEW.md`.
- **Part E** (the live session) is still to do.

## Known limits

- The grounding check is set-based. It proves every id, number and date in the answer appears somewhere in the evidence, not that it sits next to the right field. Spelled-out numbers ("fourteen") and relative dates ("next Tuesday") are not detected.
- No public-holiday list is supplied, so delivery windows assume none (the answer says so). Set `HOLIDAYS` to change that.
- A warranty's "last day" is the delivery date plus N months, inclusive. That is my reading; the policy does not say.
- Return rules exist in code for policy versions 1 and 2 only. A version 3 file would make the service refuse return questions until rules are added (a test checks every rule against its policy line).
- `faq.md` disagrees with the policies (14 days; "over PKR 5,000"). It is used only for the Gold-membership fact.
- Tickets are labelled by keyword rules (English and Roman Urdu). A ticket the rules cannot label is marked "needs an agent to read". Ticket text is never sent to a model.
- The model can only reword order lookups and counts/totals, and the check cannot judge wording, so a fact could be phrased oddly. Policy decisions and ticket summaries always use the template. Set `LLM_PROVIDER=none` for template-only answers.
- Count and total answers list every matching id, so those responses can be large.
- The API has no login or rate limit. Run it on localhost only.

## Security review

Checked on 2026-12-06 against Groq's "Your Data in GroqCloud" page (console.groq.com/docs/your-data) and its privacy policy (groq.com/privacy-policy, effective 12 Nov 2025). Re-read them before relying on this.

**Sent to Groq** (only when a key is set, and only for an order lookup or a count/total): the finished, code-built answer text. It can contain order numbers, dates, PKR amounts, order status, shipping method and quoted shipping policy lines. Nothing else. No ticket text is ever sent.

**Not sent:** the agent's question; customer names, emails and cities; customer and ticket ids (any answer naming a customer id stays local); ticket messages; every policy decision (Yes/No, deadlines, warranty, fees); and ticket summaries. The greeting ("Hello <first name>") is added after the model call.

**Groq's published guidance, as I read it:**
- By default Groq "does not retain customer data for inference requests". Usage metadata is always kept and does not include inputs or outputs.
- Inference logs may be kept up to 30 days for reliability or abuse investigation unless you opt out. Data kept for the batch and fine-tuning features is retained until deleted or for 30 days.
- Zero Data Retention (ZDR) can be enabled by "all customers" in the console Data Controls settings (console.groq.com/settings/data-controls).
- **Training:** neither page says whether Groq trains on API customer data. That falls under Groq's Services Agreement and Data Processing Addendum, which I did not read, so **I could not confirm the training position**.
- **ZDR in the account is not confirmed.** The page does not say whether free accounts get it. Check Data Controls.

**Key handling:** the key is read from the environment or `.env`. `.env` and `.env.*` are git-ignored (only `.env.example` is allowed) and `.env` is not tracked. The key travels only in the HTTPS Authorization header and is not logged. TLS is verified against the operating system's certificate store.

**Remaining risks (this is not a claim of no risk):**
- Order data leaves the machine for a third party, and up to 30 days of logging may apply unless ZDR is on.
- The training position and ZDR on a free account are unconfirmed.
- The key sits in plain text in `.env`; anyone who can read your files can use it. Rotate it if it is ever shown.
- A reworded lookup or count is checked for ids, dates and numbers, not for wording, so a model could still phrase a fact misleadingly.
- The API has no login or rate limit; run it on localhost only.
- Groq's pages can change; this review is a snapshot.

**Alternatives:** `LLM_PROVIDER=none` sends nothing and still answers (plainer wording, every figure built by code). A local model (for example through Ollama) keeps all data on the machine but needs about 8 GB of memory and a new provider class.

## Layout

```
README.md             this file
docs/DESIGN.md        Part A design
docs/DESIGN-DRIFT.md  what changed from the design, and why
docs/DECISIONS.md     decision log     docs/TESTING.md  test results and checks
src/copilot/          the service: settings, loader, store, policy, dates, router, facts, grounding, llm, service, api,
                      static/index.html (manual-check page)
tests/                unit and integration tests (service, evaluation, review fixes)
eval/                 questions, expected answers, scorer, runs, retrieval experiment, RESULTS.md
review/               support_bot.py (fixed) and REVIEW.md
AI_LOG.md             AI-use log
.env.example          every setting, placeholders only
kettlewick/           the supplied data/ and policies/
requirements.txt, run.py, pytest.ini, .gitignore, CLAUDE.md
```
