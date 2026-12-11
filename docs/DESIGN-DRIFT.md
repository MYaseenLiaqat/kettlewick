# Design drift: what changed, and why

The decisions and who approved them are recorded in `docs/DECISIONS.md`.

## Design history

My first draft was the root `design.md`, committed before the application code. A longer, reviewed version was later committed as `docs/design.md`, also before the code was built. The current `docs/DESIGN.md` is a clearer rewrite that keeps the same main decisions. The first draft is no longer in the project folder, but it remains in Git history.

## What I clarified in the design

As I worked through the design, I made a few parts more specific:

- Customer drafts should use only that customer's records and should not show internal figures.
- The assistant can explain refund policy, but it must not approve or issue refunds.
- Answers should be checked against evidence, including IDs, amounts, and dates.
- The policy that applies depends on the order date and, where relevant, the customer's tier.
- Missing or unclear information should lead to a question or agent review, not a guess.

## What changed during implementation

The design chose a local Qwen model through Ollama. I used Groq's free API instead because a local model was not practical on my computer. The model is optional: the service also runs without a key and uses its own template wording. TLS certificate checks remain enabled.

Python handles the lookups, counts, totals, date calculations, and policy decisions. It also routes questions using rules. The model may reword finished order lookups and counts or totals, but it does not receive the original question or ticket text. Policy decisions and ticket summaries use templates because a number check cannot reliably catch a changed Yes/No meaning. Answers containing a customer ID stay local.

The service falls back to its checked template if the model is unavailable, times out, or returns wording that fails the grounding check. That check covers IDs, numbers, and dates, and it blocks other customers' names and emails in customer drafts. It checks whether values appear in the evidence; it does not fully understand whether the answer's meaning is correct.

Customer mode became an explicit `audience` option. It needs an order or customer ID, refuses internal counts, totals, and summaries, and limits the draft to that customer's records. The greeting and closing are added by code.

Some rules had to be made explicit because the data or policies leave room for interpretation:

- There is no holiday calendar, so delivery estimates say that no public holidays were excluded.
- Monthly cancellation counts use the order date because there is no cancellation date.
- Revenue is the total of non-cancelled order totals, before refunds.
- The warranty end date includes the delivery date plus the stated number of months.

I added a small page at `/` after the first service build so I could compare answers with the source files. It sends only the question to the API; review notes and expected answers stay in the browser. It is intended for localhost use and has no login.

## Work completed after the first build

The first evaluation found six question-routing and wording gaps. I fixed them and recorded the results in `eval/RESULTS.md`. The experiment uses local retrieval, not a full RAG system that generates answers. It checks whether relevant information can be retrieved, but it does not measure generated-answer quality.

Part D is a separate review of the supplied AI-written module in `review/`. I changed its return decision to use code-written wording after tests showed that a model could still make a safe-looking answer misleading. That change is limited to the Part D sample; it does not remove the optional model from the main service.

## What I left out

I did not add LangChain, Docker, automatic refund approval, or automatic sending of customer replies. Those were not needed for the current scope.
