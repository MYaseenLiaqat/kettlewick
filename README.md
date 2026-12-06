# Kettlewick Support Copilot (Part B)

A small FastAPI service that answers support-agent questions from the Kettlewick CSVs and policy files.
Code does every lookup, join, count, total, date calculation and policy choice. A model (optional) only
rewords the finished answer, and a grounding check blocks any answer whose order numbers, amounts or dates
are not in the evidence. It drafts only; it never approves or sends anything.

## Run it

From the repository root, after cloning (Windows, tested on Python 3.13):

```
pip install -r requirements.txt
python run.py
```

`python run.py` is the one startup command. It needs no `.env` and no key: without a key it uses its own checked
template wording. It listens on http://127.0.0.1:8000. Check it with:

Manual-check page: open http://127.0.0.1:8000/ in a browser. Ask a question, read the answer, method and evidence,
and record your own expected answer, notes and a verdict (Unchecked, Correct, Mismatch) per entry. History is kept in
this browser only (localStorage, tied to this exact address) and can be downloaded as JSON. Only the question is sent
to `/ask`. No login: for localhost use only.

```
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" -d "{\"question\": \"Where is order 10515?\"}"
```

### Add the model (optional)

1. Create a free key in the Groq console and check your rate limits there. The default model is `openai/gpt-oss-20b`
   (tested; set `LLM_MODEL` to change it).
2. Copy `.env.example` to `.env` (git-ignored) and set `GROQ_API_KEY`, or export it in your shell:
   `export GROQ_API_KEY=...` (PowerShell: `$env:GROQ_API_KEY = "..."`). Never commit the key.
3. Restart. `/health` then reports `"model": "groq:<model>"`.

All settings (`DATA_DIR`, `TODAY`, `HOLIDAYS`, `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_TIMEOUT_S`,
`GROQ_API_KEY`) are environment variables; see `.env.example`. `TODAY` defaults to `2026-11-30`.
`DATA_DIR` defaults to `kettlewick` and must contain `data/` and `policies/`.
To use another provider, add a class with `complete(system, user) -> str` in `src/copilot/llm.py` and select
it in `build_provider`.

## API

`POST /ask` with `{"question": "...", "order_id": "10452"?, "customer_id": "C001"?, "audience": "agent"|"customer"}`
(`audience` defaults to `agent`). Returns `{answer, evidence, method, status}`; `status` is `answered`,
`refused` or `needs_clarification`. `evidence` lists record values (table, id, field, value), computed values
(with how), query results, and quoted policy passages (file, version, effective date, passage).

Customer drafts (`"audience": "customer"`) need `order_id` or `customer_id`, use only that customer's records,
refuse counts/totals/summaries, and refuse any mention of another customer's order or id.

## Tests

```bash
python -m pytest        # no API key and no network needed; the model is mocked
```

## What does not work / known limits

- **The router is rule-based** (keywords and regex). Unusual phrasings are refused or sent for clarification
  rather than guessed. This is the first thing I would improve.
- **The grounding check is set-based.** It proves every id, number and date in the answer appears somewhere in
  the evidence, not that it sits next to the right field. Spelled-out numbers ("fourteen") and relative dates
  ("next Tuesday") are not detected.
- **No public-holiday list** is supplied, so delivery windows assume none (the answer says so). Set `HOLIDAYS`.
- Warranty "last day" is delivery date + N months, inclusive (my reading; the policy does not say).
- Returns rules exist in code for policy versions 1 and 2 only. A version 3 file makes the service refuse
  return questions until rules are added (a test checks every rule against its policy line).
- `faq.md` disagrees with the policies (14 days; "over PKR 5,000"). It is used only for the Gold-membership fact.
- Roman Urdu and other tickets: needs are labelled by keyword rules in Python only. A ticket the rules cannot label
  is marked "needs an agent to read"; ticket text is never sent to a model.
- Automated tests use a mock model. The live Groq call was tried by hand for a lookup and a customer draft only.
- Only order lookups and counts/totals can be reworded by the model; the check cannot see wording, so it could still
  phrase a fact oddly. Policy decisions and ticket summaries always use the template. Set `LLM_PROVIDER=none` for
  template-only answers.
- Count/total evidence lists every matching id, so those responses can be large.
- Parts C (eval), D (review) and E are not part of this change.

## Security review

Checked on 2026-12-06 against Groq's "Your Data in GroqCloud" page (console.groq.com/docs/your-data) and its privacy
policy (groq.com/privacy-policy, effective 12 Nov 2025). Re-read them before relying on this.

**What the service sends to Groq** (only when a key is set, and only for plain factual answers: an order lookup or a
count/total): the finished, code-built answer text. It can contain order numbers, dates, PKR amounts, order status,
shipping method and quoted shipping policy lines. Nothing else is sent. No ticket text is ever sent.

**What it excludes:** the agent's question; customer names, emails and cities; customer and ticket ids (any answer
naming a customer id stays local); ticket messages; and every policy decision (Yes/No, deadlines, warranty, fees)
and ticket summary, which use the checked template and are never sent. The greeting ("Hello <first name>") is added
after the model call.

**Groq's published guidance (as read):**
- By default Groq "does not retain customer data for inference requests". Usage metadata is always kept and does not
  include inputs or outputs.
- Inference logs may be kept up to 30 days for troubleshooting reliability or investigating suspected abuse, unless
  you opt out. Data kept for the batch and fine-tuning features is retained until deleted or for 30 days.
- Zero Data Retention (ZDR) can be enabled by "all customers" in the console Data Controls settings
  (console.groq.com/settings/data-controls); it stops that reliability/abuse logging.
- **Training:** neither page states whether Groq trains on API customer data. The privacy policy says it does not
  cover GroqCloud customer data, which falls under Groq's Services Agreement and Data Processing Addendum. I did not
  read those, so **I could not confirm the training position**.
- **ZDR in your account: not confirmed.** I cannot see your account and did not check. The page does not say whether
  free accounts get ZDR. Check Data Controls yourself.

**Key handling:** the key is read from the environment or `.env`. `.env` and `.env.*` are git-ignored (only
`.env.example` is allowed) and `.env` is not tracked. The key travels only in the HTTPS Authorization header and is
not logged. TLS is verified against the OS certificate store.

**Remaining risks (this is not a claim of no risk):**
- Order data leaves your machine for a third party, and up to 30 days of logging may apply unless ZDR is on.
- The training position and ZDR availability on a free account are unconfirmed.
- The key sits in plain text in `.env`; anyone who can read your files can use it. Rotate it if it is ever shown.
- A reworded lookup or count is checked for ids, dates and numbers but not for wording; a model could still phrase a
  fact misleadingly. Policy decisions are not exposed to this because they bypass the model.
- Agent questions and ticket text are untrusted but never reach the model; they are only read by keyword rules.
- The API has no login or rate limit; run it on localhost only.
- Groq's pages can change; this review is a snapshot.

**Alternatives:** `LLM_PROVIDER=none` sends nothing and still answers (plainer wording, every figure code-built). A
local model (for example through Ollama) keeps all data on the machine but needs about 8 GB of memory and a new
provider class.

## Layout

`src/copilot/`: `settings`, `loader`, `store`, `policy`, `dates`, `router`, `facts`, `grounding`, `llm`,
`service`, `api`. `tests/` has loader, date/policy, data-function, grounding and `/ask` integration tests.
Decisions: `docs/DECISIONS.md`. Changes from the design: `docs/DESIGN-DRIFT.md`.
