What changed in the design

I clarified who the answer is for. Support agents may need internal information. A message drafted for a customer needs a different check: it should only use that customer’s information and leave out internal figures.

I made the refund rule more precise. At first, I wrote that the assistant should never promise a refund. That could stop it from explaining what the policy says. The assistant can explain the policy when the evidence supports it, but it cannot approve or issue a refund.

I explained how answers will be checked. Saying “check the response” wasn’t specific enough. The code should check that every order number, amount, and date in an answer matches the evidence. If something can’t be checked, the assistant should withhold the answer.

I clarified how the right policy is chosen. The rule can depend on when the order was placed, the customer’s tier, and what happened to the item. The design now explains that the system checks the relevant details before answering.

I filled in more of the steps. The first sketch moved quickly from a question to an answer. The revised design shows how the system identifies what’s being asked, finds the records and policy, prepares evidence, drafts a response, and checks it before showing it to an agent.

I explained why I chose this approach. The first draft named a way to route questions, store data, and choose a model, but didn’t explain the trade-offs clearly. The revised design gives reasons for those choices and describes alternatives.

I added more ways the system could go wrong. The design now covers missing information, unclear orders, conflicting policies, model downtime, and the risk of mixing up customers’ details.

After I build it

Once the service is built, I’ll update this note with what actually changed from the design and why. If I changed direction for a good reason, I’ll explain that here.

---

Part B build: what actually changed from docs/design.md

I did not edit docs/DESIGN.md (renamed from docs/design.md so the tracked path matches the assignment; the root design.md is the original draft and is unchanged). This section records where the built service differs from it, and why.

1. Model provider. The design chose Qwen3 8B through Ollama. I built a small provider interface with a hosted free-tier provider (Groq) behind it, because I chose a free hosted API instead of a local model. With no key the service uses a no-model provider and still works. The default model is openai/gpt-oss-20b. I called the live Groq API for a lookup and a customer draft and both were reworded and passed the grounding check; the automated tests still use a mock model. Python's own certificate list failed on the development machine, so the call verifies TLS against the operating system's certificate store (the truststore package).

2. Provider failure. The design said to surface a clear service error, with a template answer allowed only if it still passed the checks. I made the checked template the standard fallback: if the model fails, times out, is missing, or returns text that fails the grounding check, the service returns the template answer and records why in `method`. The service returns `refused` only when even the template fails the check.

3. What the model sees. The design said the model phrases supported facts. In the build it may reword only two kinds of finished answer: an order lookup and a count or total. It never sees the raw question, ticket text, customer names or emails, and answers that contain a customer id are not sent. Policy decisions (Yes/No, deadlines, warranty, fees) and ticket summaries always use the checked template, because the grounding check cannot see a flipped Yes/No. Tickets are labelled by keyword rules in Python (English and Roman Urdu); a ticket the rules cannot label is marked for an agent to read. This is narrower than the earlier Part B plan, which would have sent redacted unclear tickets to the model.

4. Grounding check scope. The design said "order, amount and date". The check covers every id (order, ticket, customer, return, SKU), every number and every date, and also blocks other customers' names and emails in customer drafts. It is a set check against the evidence, so it does not prove a number is attached to the right field.

5. Policy rules. The design said to select policy by explicit rules. The numbers (14/30/45 days, fees, refund times) are written in code, each tied to the policy line that states it, and a test fails if a policy line changes. A new policy version needs new code; until then return questions are refused.

6. Customer-facing mode. The design said an `audience` field could be added. It is now `audience` (default `agent`). Customer mode requires `order_id` or `customer_id`, refuses counts, totals and summaries, and refuses a question that names another customer's order or id. A greeting and closing line are added by code, not by the model.

7. Assumptions I made that the design did not state: no public-holiday list (delivery windows assume none and say so); "orders cancelled in a month" is counted by order date because the data has no cancellation date; revenue means the sum of `order_total` over non-cancelled orders, before refunds; a warranty's last day is delivery date plus N months, inclusive.

8. Not built, as planned: a framework such as LangChain (no benefit for fixed queries), Docker, the evaluation set, the RAG baseline and the code review.

9. Added after the build, at your request: a small manual-check page at `GET /` (`src/copilot/static/index.html`, plain HTML/JS, same origin as `/ask`). DESIGN.md has no frontend, so this is a deviation. It sends only `{question}` (agent mode) to `/ask`; review history, expected answers and notes stay in the browser's localStorage and are never sent to the API or the model. It is for localhost assessment use and has no login.

10. Part C changed Part B in small ways, found by the first evaluation run (`eval/RESULTS.md`): the router now accepts singular "ticket" questions, "shipping free", "return requests" and marketing/advertising questions; a cancelled order's lookup states its shipping method; and "is shipping free" answers start with Yes or No. The Part C experiment is a local retrieval-only test, not the RAG answer baseline, because ticket text must not go to Groq and no local answering model runs on this machine. It supports DESIGN.md's rejection of retrieval as the main path for structured questions but does not measure generated-answer quality.

Decisions and who approved each are in docs/DECISIONS.md.
