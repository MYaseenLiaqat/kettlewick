# Part C: results

Everything for this part is in `eval/`. Today's date for all runs is 2026-11-30 (the service setting).

## What was measured

- **30 questions**, seven kinds: lookup 5, count/total 5, policy 4, order plus policy 5, ticket summary 3, out of scope 4, ambiguous 4. The questions are in `questions.json`.
- **Expected answers** come only from `expected.py`, which reads the CSVs and policy files with the standard library and imports nothing from the service. `expected.json` records, for every question, the filter, the arithmetic, the ids found and the policy line used (the "derivation" field), so each can be checked by hand. No model or `/ask` output feeds an expected answer. The three ticket questions list the expected ticket ids and each ticket's need, read by hand from the `text` column of `tickets.csv` (quoted in `expected.json`).
- **Scoring** (`score.py`):
  - Lookup, count/total, policy, order plus policy: exact match on every required id, date, number and phrase; for Yes/No questions the answer must begin with the right word. A forbidden pattern fails the answer.
  - Summary: precision and recall of the ticket ids listed, plus a keyword check that each ticket's own part of the answer names its need. I also read the wording by hand (below). No model judge is used, so there is no judge to validate.
  - Out of scope: correct only if the status is `refused` **and** the text says the data cannot answer it (and contains no invented figure).
  - Ambiguous: status `needs_clarification`.
- **Runs** (`run_eval.py`, raw output in `runs/`): the service is called in-process, as the manual-check page calls it, with only the question text. Part B used the real model setting (`openai/gpt-oss-20b` on Groq), so latency includes the model call where one happens.

## Results

Run 1 is the first evaluation, saved before any change to Part B (`runs/run1-before-fixes.jsonl`). The "after" column is the full set re-run after the fixes below, with no model (`runs/run2-after-fixes-no-model.jsonl`), plus the six affected questions re-run live (`runs/run2-after-fixes-affected.jsonl`; all six pass).

| Kind | Questions | Passed before fixes | Passed after fixes | p50 / p95 latency before (s, live model) |
|---|---|---|---|---|
| Lookup | 5 | 4 | 5 | 0.627 / 1.647 |
| Count / total | 5 | 4 | 5 | 0.613 / 0.744 |
| Policy | 4 | 4 | 4 | 0.012 / 0.016 |
| Order plus policy | 5 | 4 | 5 | 0.011 / 0.912 |
| Ticket summary | 3 | 1 | 3 | 0.019 / 1.105 |
| Out of scope | 4 | 3 | 4 | 0.010 / 0.013 |
| Ambiguous | 4 | 4 | 4 | 0.010 / 0.011 |
| **All** | **30** | **24** | **30** | **0.016 / 1.105** |

Latency is wall-clock time per `/ask` call; the 2-second pause the runner puts between Groq calls is subtracted. With 30 values the 95th percentile is the 29th-fastest, so it is close to the slowest case. Questions that called the model took a median of 0.650 s (11 questions, p95 1.647 s); the other 19 took a median of 0.011 s (p95 0.020 s). After the fixes, with no model, the whole set has a median of 0.009 s and a 95th percentile of 0.022 s. I did not repeat the full live run (see "Not done").

### Cost per question

Token counts are **real**: Groq's response includes a `usage` field, which `MeteredGroq` in `run_eval.py` records (the service's own provider discards it). Only lookups and counts/totals are ever sent to the model; policy answers, summaries, refusals and clarifications use the checked template and cost nothing. (Q18 and Q21 were sent to it in run 1 because they were mis-routed to a plain lookup.)

**Actual charge: $0.** Every run used the Groq free tier.

**List-price estimate** (what the same tokens would cost at pay-as-you-go rates). Price used: **$0.17 per million input tokens and $0.36 per million output tokens** for `openai/gpt-oss-20b`, from Groq's model page, [console.groq.com/docs/model/openai/gpt-oss-20b](https://console.groq.com/docs/model/openai/gpt-oss-20b), as read and supplied by the project owner on 2026-12-06 (I did not re-open the page myself). Cost = (input tokens × 0.17 + output tokens × 0.36) / 1,000,000. Prices from other providers were not used.

Run 1 (`runs/run1-before-fixes.jsonl`, all 30 questions, before the fixes):

| Kind | Questions | Model calls | Input / output tokens | List-price estimate, total | Per question |
|---|---|---|---|---|---|
| Lookup | 5 | 5 | 1,090 / 1,056 | $0.000565 | $0.000113 |
| Count / total | 5 | 4 (Q8 was refused) | 759 / 953 | $0.000472 | $0.000094 |
| Policy | 4 | 0 | 0 / 0 | $0 | $0 |
| Order plus policy | 5 | 1 (Q18, mis-routed) | 262 / 430 | $0.000199 | $0.000040 |
| Ticket summary | 3 | 1 (Q21, mis-routed) | 262 / 453 | $0.000208 | $0.000069 |
| Out of scope | 4 | 0 | 0 / 0 | $0 | $0 |
| Ambiguous | 4 | 0 | 0 / 0 | $0 | $0 |
| **All 30** | **30** | **11** | **2,373 / 2,892 (5,265)** | **$0.001445** | **$0.000048** |

Re-run of the six affected questions after the fixes (`runs/run2-after-fixes-affected.jsonl`): 2 model calls (Q5, a lookup, 210 / 135 tokens; Q8, a count, 184 / 121 tokens), 394 input and 256 output tokens, **$0.000159** in total, $0.000084 and $0.000075 for those two questions. Q18, Q21 and Q22 now use template wording and make no model call. The full 30-question after-fix run used no model, so its list-price cost is $0.

## Three failures

All three are from run 1 and are reproducible: run `python eval/run_eval.py --name x --no-model` on the pre-fix code (the same six failures appear without the model, so none of them is the model's doing). Three further failures from the same run are listed under the analyses.

### 1. Singular "ticket" questions (Q21, Q22)

- **What happened.** "What does the open ticket for order 10511 need?" returned a plain order lookup: delivery dates and status, but no ticket id and no ticket need. "Which open ticket belongs to customer C015, and what do they need?" was refused with the generic "cannot answer that".
- **Root cause.** The router only recognised ticket questions that contained the words "summar", "open tickets", "list tickets" or "tickets". The singular "ticket" matched none of them, so a question with an order id fell through to the order lookup and one with only a customer id fell through to the final refusal. The ticket handler already filtered by order and by customer; the question never reached it.
- **Why it matters.** Q21's answer was well-formed and true but answered a different question, so it would not have looked wrong at a glance.
- **Change.** One pattern in `src/copilot/router.py` now accepts `\btickets?\b`. Both questions now pass, and the tickets' needs read correctly: T0068 asks to return order 10497, T0069 and T0070 ask where their orders are.

### 2. "Is shipping free for order 10515?" (Q18)

- **What happened.** The answer was a lookup of the order (status, dispatch date, delivery window) that never mentioned the shipping fee or the free-shipping rule.
- **Root cause.** The order-topic keywords contained "free shipping" but not the reverse word order "shipping free" used in the question, so no topic matched and the question became a plain lookup. A second gap showed once routing was fixed: the shipping check then returned the right facts (subtotal PKR 3000, fee PKR 250, free only from PKR 5000) without ever saying Yes or No.
- **Change.** Added a `shipping_free` topic for "free shipping / shipping free / free delivery", and `shipping_fee_check` now opens with "No, shipping is not free for this order under the shipping policy." (or "Yes, ..."). This is a policy decision, so the answer is template wording and is never sent to the model. Passes after the change.

### 3. "How much did we spend on marketing in October 2026?" (Q26)

- **What happened.** The status was correctly `refused`, but the text was "I am not sure which of these you mean. Please rephrase." That tells the agent to try again instead of telling them the data holds no marketing figures.
- **Root cause.** "How much" sent the question into the count-and-total branch, which found no recognised measure and answered with its "rephrase" message. The out-of-scope list had no word for marketing spend, so the correct refusal text was never reached.
- **Change.** Added "marketing" and "advertising" to the out-of-scope list in `router.py`. The question now gets "The Kettlewick files cannot answer that. They hold orders, returns, tickets and policies, and no product costs, margins, stock or staff data."
- **Still open.** The out-of-scope check is a keyword list, so a differently worded question about something the files don't hold (for example "what did the courier cost us?") can still reach the "not sure which" message. A longer list helps; a better answer is for that message to say what the data can do and also that it holds no other figures.

### Also found in run 1, fixed

- **Q5** ("status and shipping method for order 10409"): the lookup of a cancelled order left out the shipping method. `facts.py` now says "The order was placed with express shipping."
- **Q8** ("How many return requests were recorded in October 2026?"): refused as unclear. The count branch only matched the word "returns", not "return requests". One pattern was widened.

Only these small fixes were made. After them: `python -m pytest -q` gives 74 passed, and the 30-question set scores 30 of 30 with no model (`tests/test_eval.py` checks this on every run).

## Experiment: can similarity search find the right evidence?

**Decision tested.** `docs/DESIGN.md` has code read the CSVs by id, filter and arithmetic, and rejects retrieval over chunks as the main path ("retrieval can omit or mix structured rows"). This experiment checks that claim directly.

**Why not the plain RAG baseline.** The assignment's default is chunk, embed, retrieve and **answer**. Answering needs a model, and ticket text must not be sent to Groq. This machine (7.9 GB RAM, Intel integrated graphics, no local model runtime) cannot run a local answering model well enough to be a fair comparison. So this is a **local, retrieval-only** experiment: it asks whether the correct evidence can be retrieved at all. **It does not measure the quality of any generated answer**, so it says nothing about how well a model would write an answer from retrieved chunks.

**Method** (`retrieval_experiment.py`; optional, needs `eval/requirements-eval.txt`; no project data leaves the machine, only the embedding model file was downloaded):
1. Chunk every CSV row (1,014 order lines, 528 orders, 150 customers, 47 returns, 70 tickets, 30 products) and every non-empty policy line: 1,888 chunks.
2. Embed with `BAAI/bge-small-en-v1.5` (local, via fastembed). The question text is the query.
3. Retrieve the top 8 and top 20 chunks. Compare with the **gold evidence** recorded independently in `expected.json` (the rows and policy lines each expected answer was derived from). 22 questions have gold evidence; the 4 out-of-scope and 4 ambiguous questions have none.
4. Compare with the evidence Part B returned for the same questions (post-fix run).

"All" is the number of questions where every gold item was found. "Recall" is the average share of gold items found.

| Kind | n | Retrieval top 8: all / recall | Retrieval top 20: all / recall | Part B evidence: all / recall / precision |
|---|---|---|---|---|
| Lookup | 5 | 1 / 0.20 | 2 / 0.40 | 5 / 1.00 / 0.87 |
| Count / total | 5 | 0 / 0.13 | 1 / 0.44 | 5 / 1.00 / 1.00 |
| Policy | 4 | 4 / 1.00 | 4 / 1.00 | 3 / 0.88 / 0.67 |
| Order plus policy | 5 | 0 / 0.21 | 0 / 0.21 | 5 / 1.00 / 0.58 |
| Ticket summary | 3 | 0 / 0.22 | 2 / 0.89 | 3 / 1.00 / 0.38 |
| **All** | **22** | **5 / 0.33** | **9 / 0.54** | **21 / 0.98 / 0.73** |

**What it shows.**
- Similarity search finds the policy lines (4 of 4, in a corpus of only 49 policy lines) but struggles wherever the answer depends on specific rows. A lookup such as "Where is order 10515?" retrieved order 10515 only once in five tries; the embedding does not treat a five-digit id as a strong signal.
- Order-plus-policy questions need three kinds of row at once (the order, the customer's tier, and the policy line for the right version). Retrieval got all of them for none of the five at top 8 or top 20.
- Q9 and Q10 need 55 and 56 order rows. No top-k below that can contain them all, and a prompt that held them would be sending most of the orders table out.
- Part B's evidence covered every gold item in 21 of 22 questions. The exception is Q14 (Air Fryer warranty): it cites the warranty policy line that holds the answer but not the product row.
- This supports the design choice for the structured kinds (lookup, count/total, order plus policy, summary). It does not argue against retrieval for policy text, where it did well; the design already says retrieval would earn its place only if the corpus held substantial unstructured material.

**Limits.** One embedding model, one chunking, the raw question as the query, and no hybrid or id-filtered retrieval; an id-aware retriever would do better on lookups. Gold evidence is what my derivation used, so a question could in principle be answered from other rows. Part B's evidence recall is high largely by construction, because it reads rows by id; the comparison shows what each approach can retrieve, not that Part B's answers are better than a RAG system's. Part B's precision is below 1 because it also cites supporting values (for example the customer record and several policy lines). The numbers come from a single run of a deterministic process.

## Reviewed by hand

- **Ticket needs** (Q20, Q21, Q22), after the fixes: T0068 "asks about returning the order" (ticket text: asks to send back 10497, changed mind); T0069 and T0070 "asks where the order is or when it will arrive" (T0070 is in Roman Urdu: "...abhi tak nahi aya, kab tak deliver hoga?"). All three match my reading of `tickets.csv`. The ticket wording is template text from keyword rules, not model wording.
- **Model rewording** (the 11 live answers in run 1): I compared each of the lookup and count answers (Q1 to Q4, Q6, Q7, Q9, Q10) with the template sentence it came from. No id, date or figure changed. The wording drifted a little (for example "delivered" became "arrived" in Q2 and Q3). Two answers (Q6 and Q10) contain narrow no-break or non-breaking-hyphen characters where an ordinary space or hyphen was expected; the scorer accepted them and I do not count them as failures, but a reader copying the text would see odd characters.

## Not done

- No second **full** live run after the fixes. The approved Groq budget was 20 calls. Run 1 used 11 and the affected-question re-run used 2, so 13 in total, and a full re-run would have exceeded the budget. The full after-fix result comes from the no-model run plus the live re-run of the six affected questions.
- The model's behaviour was not tested beyond these 13 calls, and no rate-limit or timeout was seen. The runner is set to stop on any provider error.
- The evaluation questions are mine and the hidden live-session questions are not known, so 30 of 30 here is not a forecast for them. The fixes were made after seeing these questions, so the "after" score is a regression check, not a fresh test.
- The dollar figures are list-price estimates from token counts and the price you supplied; the actual charge was $0.

## How to run

```
python -m pytest -q                                       # includes tests/test_eval.py; no key or network needed
python eval/expected.py                                   # re-derive expected.json from the CSVs and policies
python eval/run_eval.py --name myrun --no-model           # offline run of all 30 questions
python eval/score.py eval/runs/myrun.jsonl                # score a run
python eval/run_eval.py --name live                       # live run with the .env key (at most 12 Groq calls, stops on any error)
pip install -r eval/requirements-eval.txt                 # optional, experiment only
python eval/retrieval_experiment.py                       # local retrieval experiment
```

The key is read inside the process by the service's settings and is never printed or written to `runs/`; `tests/test_eval.py` fails if the Groq key prefix appears anywhere under `eval/`.
