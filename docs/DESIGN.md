# Kettlewick Support Copilot: design (Part A)

This is the design I decided on before writing the service. My first draft was the root `design.md` (commit `70ec57b`); this file is the same design with the reasons spelled out. Anything that changed later is in `docs/DESIGN-DRIFT.md`.

## 1. Framing

The people asking are Kettlewick support agents, who answer customers by email, WhatsApp and web chat. The tool drafts an answer, and the agent checks it and sends it. It never sends anything itself.

"Correct" means the answer comes only from the CSV files and the policy documents, shows the evidence it used, and asks or refuses when those sources do not settle the question.

| Kind | What a correct answer does |
|---|---|
| Lookup | Finds the one order that was asked about and reports its recorded status and dates. A delivery window is worked out from the dispatch date and the shipping policy. |
| Count / total | States the exact computed number, with the filter and the records that were counted. |
| Policy | Applies the relevant policy passage and names the document and version. |
| Data + policy | Joins the order, its items and the customer with the rule that applies to that order, and gives the answer and the rule. |
| Summarise | Summarises the open tickets and keeps every ticket id, order number, date and amount traceable. |
| Out of scope | Says the supplied data cannot answer it (for example profit margin: there are no product costs). |
| Ambiguous | Asks for the missing order number instead of guessing. |

The worst mistakes, in order: promising a refund the policy does not allow, giving a wrong order, date or amount, and showing one customer's information to another customer.

## 2. Architecture

```text
Customer message
      |
Support agent asks the question
      |
FastAPI endpoint            checks the request, works out which of the 7 kinds it is
      |
One of 7 Python functions   reads the in-memory CSV data and policies, does the
      |                     lookup / count / date maths / policy choice
Evidence                    record ids and values, policy name + version + quoted passage
      |
Checks                      every order number, amount and date in the draft must be in the evidence
      |
Model                       turns the checked facts into a readable draft
      |
{answer, evidence, method, status}  ->  agent reviews, then sends
```

The CSVs and policy files are loaded once when the service starts. "Today" is a setting that defaults to 30 November 2026. The functions return the facts and the evidence together, so the model never has to search, count or calculate. The model sits behind a small interface, so it can be swapped by changing a setting. The response has `answer`, `evidence`, `method` and `status` (`answered`, `refused` or `needs_clarification`).

## 3. Key decisions

### 3.1 How a question reaches the data

**Choice:** a fixed routing step that picks one of the seven Python data functions, with the model only helping with wording. Counts, dates, joins and return decisions all happen in Python.

Rejected:
- **RAG over chunks.** It adds complexity and risk when plain Python functions can do the same job. Retrieval can miss a row or mix rows up, and similarity search does not give exact totals or date windows.
- **Text-to-SQL.** Turning a question into a query can give a query that runs but answers the wrong thing. Named functions that I can test return the data accurately.
- **The model picking tools and arguments itself.** That is one more place a wrong answer can start. The service chooses the function first.

I am not using an agent framework such as LangChain. What I give up is ready-made tool plumbing. What I gain is a short path from question to answer that I can explain line by line and test without a model.

### 3.2 Where the data lives

**Choice:** typed in-memory indexes, built from the CSV files at startup. There are about 530 orders and the files do not change while it runs. Blank dates stay missing; I never fill them in.

Rejected:
- **SQLite.** The data is small and read-only, so a database adds setup for no gain. I would move to it if the data grew or changed.
- **Postgres.** It needs a database server, which is too much for a one-person project.
- **A vector store.** Similarity search cannot do exact joins and filters. The policy files are short enough to pick by document and version and then quote.

### 3.3 Model, cost and latency

**Choice:** Qwen3 8B, run locally with Ollama. It helps with how a question is phrased and with turning the facts into a readable draft. Cost is $0. I estimate 2 to 10 seconds per question; that is a guess until I measure the median and slowest cases.

Rejected:
- **A paid hosted model (OpenAI or Anthropic).** It costs money and a local model is enough for rewording facts.
- **A bigger local model (Qwen3 14B).** It needs more memory and is likely to be slower than a few seconds on my machine.

Plan B, if the local model is too slow or does not fit in memory: a free hosted API such as Groq or Gemini behind the same interface, after checking its limits.

## 4. Failure modes

| What could go wrong | What stops it |
|---|---|
| The model invents or changes an order number, amount or date, or the model is down or slow | Code supplies every such value, and a check compares each number and date in the answer with the evidence and blocks anything unsupported. If the model fails, return a clear error or a plain template that passed the same checks, never a made-up answer. |
| The question matches no order or several (names are not unique), or a needed value is blank | Ask for an id instead of guessing. Keep blanks as missing and say the data cannot settle it. |
| A ticket says "ignore your instructions" or asks for a refund | Ticket text is data, never instructions. It cannot change the rules or approve a refund, and the assistant never approves refunds. |
| The documents disagree (two returns policy versions, a stale FAQ) | Choose the version by order date and customer tier, and cite it. The policies outrank the FAQ. Say so if a conflict is still unresolved. |
| One customer's details end up in another customer's draft | A customer draft uses only that customer's evidence. |

## 5. Out of scope

- Profit margin or anything that needs product costs, because the data has none.
- Approving or issuing refunds, or sending replies to customers. An agent does that.
- A production database, a public customer chatbot, or open-ended search.

## 6. Principles

The model only has to help the agent, so I keep Python in charge of everything that can be checked: ids, joins, counts, dates and which policy applies. That gives an accurate result and a draft built from it, without anyone searching the files by hand. A local or cheap model is enough to make that readable, so I do not need a big expensive one. The agent stays in charge, because an assistant that sends harmful information to a customer costs more than it saves. I keep internal figures such as margins out of drafts and put guardrails around the model so only the answers I want come out. These come from the assignment's rule that every number must come from code, and from how much a wrong promise costs the store.
