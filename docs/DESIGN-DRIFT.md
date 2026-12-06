# Design drift: what changed from the design, and why

Decisions and who approved each are in `docs/DECISIONS.md`.

## 1. The design files

- **Root `design.md`** was my first draft. It was committed in `70ec57b` ("Initial project design draft"). I have removed it from the current tree because the assignment wants the design at `docs/DESIGN.md`. It is still in Git history: `git show 70ec57b:design.md`.
- **`f265068`** ("AI reviewed and Updated design file") added a longer version at `docs/design.md`, reviewed with Codex. Both of these commits came before any code in `src/`. The Part B commit renamed that file to `docs/DESIGN.md`.
- **The current `docs/DESIGN.md`** is a rewrite of the first draft in plainer words, with every Part A item covered. It keeps the Part A decisions, including Qwen3 8B on Ollama. I did not change a decision to match what I built later. Because I rewrote the text after Part B, its last commit date is later than the code; the decisions themselves were already committed in `70ec57b` and `f265068`.

## 2. From the first draft to the full design

When I wrote the first draft up in full, I changed these things:

- **Who the answer is for.** Agents can see internal figures. A draft for a customer may use only that customer's records and no internal figures.
- **The refund rule.** My first draft said "never promise about a refund". That is too wide, because the assistant should still be able to explain what the policy says. The rule became: it may explain the policy, but it never approves or issues a refund.
- **The checks.** "Checks for response" was too vague. Every order number, amount and date in an answer must match the evidence, and an answer that cannot be checked is withheld.
- **Which policy applies.** It depends on the order date, the customer's tier and what happened to the item.
- **More failure modes.** Missing data, unclear orders, conflicting policies and the model being down.

## 3. What changed when the service was built

1. **Model provider.** The design chose Qwen3 8B through Ollama. The service uses a small provider interface with a hosted free-tier provider (Groq, model `openai/gpt-oss-20b`) behind it, because I asked for a free hosted API. With no key it uses a no-model provider and still works. I never ran Qwen on this machine, which has about 8 GB of RAM and no real GPU, so I cannot say how it would have performed. Python's own certificate list failed on this machine, so the Groq call checks TLS against the operating system's certificate store (the `truststore` package); verification is not turned off.
2. **What the model does.** The design had the model help with question phrasing and wording. In the service, a rule-based router (keywords and patterns in Python) decides the question kind. The model never sees the question. It may only reword two kinds of finished answer: an order lookup and a count or total. It never sees ticket text, customer names or emails, and an answer that contains a customer id is not sent. Policy decisions (Yes/No, deadlines, warranty, fees) and ticket summaries always use the checked template, because the grounding check cannot see a flipped Yes/No. Tickets are labelled by keyword rules (English and Roman Urdu); a ticket the rules cannot label is marked for an agent to read.
3. **Provider failure.** The design said to return a clear error, or a template answer if it passes the same checks. The service uses the checked template as the normal fallback when the model fails, times out, is missing, or returns text that fails the check, and it says why in `method`. It returns `refused` only when even the template fails the check.
4. **What the grounding check covers.** The design said order number, amount and date. The check covers every id (order, ticket, customer, return, SKU), every number and every date, and also blocks other customers' names and emails in customer drafts. It is a set check against the evidence, so it does not prove a number is attached to the right field.
5. **Policy rules.** The numbers (14, 30 and 45 days, fees, refund times) are written in code, each tied to the policy line that states it, and a test fails if that line changes. A new policy version needs new code; until then return questions are refused.
6. **Customer mode.** The design only said customer drafts use that customer's evidence. It is now an `audience` field (default `agent`). Customer mode needs `order_id` or `customer_id`, refuses counts, totals and summaries, and refuses a question that names another customer's order or id. The greeting and closing line are added by code, not by the model.
7. **Assumptions the design did not state.** There is no public-holiday list, so delivery windows assume none and say so. "Orders cancelled in a month" is counted by order date, because the data has no cancellation date. Revenue means the sum of `order_total` over non-cancelled orders, before refunds. A warranty's last day is the delivery date plus N months, inclusive.
8. **A manual-check page** at `GET /` (`src/copilot/static/index.html`) was added after the build. The design has no frontend. It sends only `{question}` in agent mode to `/ask`. Review history, expected answers and notes stay in the browser and are never sent to the API or the model. It is for localhost use and has no login.
9. **Part C found six failures,** which led to small router and wording fixes (singular "ticket" questions, "shipping free", "return requests", marketing questions, a cancelled order's shipping method, and a plain Yes/No for "is shipping free"). Details are in `eval/RESULTS.md`.
10. **The Part C experiment is a local retrieval-only test,** not the full RAG baseline the assignment suggests. A RAG baseline needs a model to answer, ticket text must not go to Groq, and no local answering model runs well here. The experiment supports the design's rejection of retrieval as the main path for structured questions. It does not measure the quality of generated answers.
11. **Part D** (`review/`) is separate from the service. In `review/support_bot.py` the fixed module does not use a model at all: a word check on a model's reword could not be trusted to keep a Yes/No decision, so the reply is the code's own sentence. This fits the design's principle, and it does not change the service.

## 4. Outside the first Part B build, finished later

The first Part B build covered the service and its tests only. These were left out of it, and were completed afterwards:

- the evaluation set, results and experiment (Part C, in `eval/`);
- the review of the teammate's code, with fixes and tests (Part D, in `review/` and `tests/`).

These were never built: an agent framework such as LangChain (no benefit for fixed queries), Docker, automatic refunds or sending replies. Part E, the live session, is still to come.
