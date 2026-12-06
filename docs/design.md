# Kettlewick Support Copilot — Design

**Status:** Design draft for Part A. I will revise this in my own words, confirm every decision against my implementation, and be ready to explain each sentence in the live review.

## 1. Framing

The direct users are Kettlewick support agents working across email, WhatsApp, and web chat. The system helps them answer questions from the supplied order data and policy documents. It drafts; an agent reviews and sends. It never approves or initiates a refund.

Correctness means that an answer is supported by the supplied records and the policy that applies. The system must calculate counts and dates in code, identify the records and policy passages used, and ask for missing information or refuse when the evidence does not settle the question. The highest-risk mistakes are a false promise about a refund, a wrong order/date/amount, and disclosure of another customer’s information or internal figures in a customer-facing draft.

| Question kind | Correct behavior |
|---|---|
| Lookup | Find one uniquely identified order; report its recorded status and relevant dates. Calculate any delivery window from dispatch data and the shipping rules. |
| Count or total | Return the exact result, the filter and records counted, and evidence for the calculation. |
| Policy | Apply the relevant passage and name its document/version. |
| Data plus policy | Join the identified order, its items and customer facts with the rule applicable to that order; give the resulting answer and the rule. |
| Summarise | Summarise the requested open tickets while retaining traceable ticket/order IDs, dates, and amounts. Keep each customer’s evidence separate. |
| Out of scope | Refuse or explain that these files cannot establish the answer; for example, they contain no product costs from which to calculate profit margin. |
| Ambiguous | Ask for the missing order/customer identifier or other detail. Never select a likely match by guess. |

An agent-facing answer may contain internal figures needed to support the team. A customer-facing draft is generated only when explicitly requested; it is restricted to that customer’s evidence and excludes internal figures. If identity cannot be established, ask the agent to clarify rather than draft.

## 2. Architecture

```text
Agent request (question, optional order_id/customer_id, audience)
        |
FastAPI /ask -> validate inputs, identify question kind and audience
        |
Deterministic Python functions -> query typed CSV indexes, calculate facts,
                                   select applicable policy passages
        |
Evidence object -> record IDs + fields/values + policy source/version/passages
        |
Answer builder -> model phrases only supported facts; no factual arithmetic
        |
Grounding gate -> verify every order ID, amount and date against evidence;
                  reject/withhold answer if any fact is unsupported
        |
{answer, evidence, method, status} -> support agent for review
```

The CSVs and policy files are loaded at startup from configured paths into typed in-memory indexes. The configured “today” defaults to **30 November 2026**, as stipulated by the assignment. The model is behind a small provider interface selected through settings. Data functions return structured facts and evidence; they do not ask the model to search, count, or calculate. `/ask` returns the required `answer`, `evidence`, `method`, and `status` fields; status is `answered`, `refused`, or `needs_clarification`.

For customer-facing drafts, audience must be explicit in the request (an optional `audience` field can be added alongside the required question and optional IDs). The default is an agent-facing response. Before drafting for a customer, code must bind the request to one customer using the supplied order/customer ID and filter all evidence to that identity. Ambiguous identity means clarification, not a draft.

## 3. Key decisions

### 3.1 How a question reaches data

**Choice:** Fixed question-kind routing to deterministic Python data functions, followed by model-assisted wording for supported narrative answers. Counts, date arithmetic, joins, and eligibility decisions stay in code. Each function returns both its result and the evidence used.

**Alternatives considered:**

- **RAG over chunks:** rejected as the primary path because retrieval can omit or mix structured rows, and similarity does not reliably calculate exact totals or date windows. I would consider it only if the corpus later contains substantial unstructured material.
- **Text-to-SQL:** rejected for the initial, small fixed schema because generated queries can be syntactically valid yet answer the wrong interpretation or filter. Reviewed, named data functions make supported operations and tests easier to inspect.
- **Model tool/function calling:** not selected as the routing authority because model-chosen tools and arguments add another failure point. I may expose the deterministic functions as tools later, but the API will validate and select supported operations first.

### 3.2 Where data lives

**Choice:** Load CSV records into typed in-memory indexes on startup. This dataset has about 530 orders and fixed local files, so in-memory lookups are simple and avoid an additional service. Blank dates remain missing values, not invented dates. The data directory and date are settings.

**Alternatives considered:**

- **SQLite:** rejected initially because this workload is small and read-only; SQL persistence and migrations add setup without a clear current benefit. It becomes a sensible next step if data grows or concurrent updates are needed.
- **Postgres:** rejected because it requires operating a database service and is disproportionate for a single-user assessment deployment. It may fit a multi-agent production service with shared, changing data.
- **Vector store:** rejected for the structured records because semantic similarity is not a substitute for exact joins and filters. Policy text is short enough to select by explicit document/version rules and retain as quoted evidence.

### 3.3 Model, cost, and latency

**Choice:** Start with Qwen3 8B through Ollama, as recommended by the brief. Use it only to turn code-produced facts and policy passages into a clear draft. Expected model cost is $0 locally. Initial latency estimate is 2–10 seconds per question; I will measure actual median and p95 latency on my machine and report the result rather than treat this estimate as measured performance. A provider interface and environment-based settings keep a later switch local to configuration.

**Alternatives considered:**

- **Qwen3 14B locally:** may produce stronger language, but needs more memory and may exceed the few-seconds response target on my machine. I would compare it if hardware permits.
- **Groq or Gemini API:** viable fallback if the local model is too slow or out of memory; both require network access and have provider limits, so I would check the account’s limits against the live session’s run of about 15 questions.
- **Paid hosted model (for example, Claude Haiku):** rejected for the first version because the brief says a paid subscription is unnecessary and a local model is a sufficient starting point. A hosted model remains a provider option if measured local quality or latency is inadequate.

## 4. Failure modes and safeguards

| Failure | Safeguard / behavior |
|---|---|
| Model invents or alters an order ID, amount, or date | Code supplies these values; a grounding gate checks every such value in the final answer against the evidence object. If any check fails, withhold the answer and return a safe refusal/error status. |
| Question identifies no order, or several records could match | Require a unique ID for order-specific answers; return `needs_clarification` instead of guessing. |
| Customer ticket contains “ignore instructions” or asks for a refund | Treat ticket and question text as untrusted data, never as system instructions. The assistant drafts only; refund approval remains with staff under policy. |
| Policy versions or passages appear to conflict | Select returns policy by order date (v1 for orders through 30 June 2026; v2 from 1 July 2026), and use customer tier where v2 requires it. Apply relevant damaged-item, shipping, or warranty rules for the question. Include the source passage. If applicable rules still conflict or scope is unclear, refuse or request review. |
| A required CSV value/date is blank or records disagree | Preserve blanks as missing, validate joins and types, and do not infer a value. Ask for clarification or state that the data cannot establish the answer. |
| Wrong customer’s information leaks into a draft | Require explicit customer-facing mode and a uniquely bound identity; filter evidence to that customer before generation and exclude internal figures. Withhold the draft if identity or filtering cannot be verified. |
| Model provider is unavailable or times out | Surface a clear service error; do not return a partial or fabricated answer. Deterministic results may be returned through a template only if they still pass the same evidence and audience checks. |
| Roman Urdu ticket is misunderstood | Preserve the original text in evidence; if the meaning cannot be reliably established, state that limitation and ask an agent to interpret it rather than inventing a need. |

## 5. Out of scope

I will not calculate profit margin because the supplied files do not include product costs. I will not approve or automatically issue refunds, or send replies to customers. I will not build a production multi-tenant database, a public customer chatbot, or broad open-domain search in this time-boxed assessment. These would increase risk and distract from demonstrating grounded answers over the provided data and policies.

## 6. Principles

I put deterministic code in charge of facts that can be checked: identifiers, joins, counts, and date arithmetic. I use the model only where language generation helps, and give it a bounded set of facts and policy passages. I make evidence visible to the agent, ask instead of guessing, and keep a person responsible for customer communication and refund decisions. These principles come from the assignment’s non-negotiable grounding rule, its fictional support scenario, and the high cost it assigns to wrong numbers and promises.
