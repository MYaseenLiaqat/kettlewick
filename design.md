Framing 

The users are Kettlewick support agents.
Correctness means answering only from those sources, showing evidence, and asking or refusing when the sources do not settle the question

Lookup-- finds the uniquely identified order and reports its recorded status and dates 	
Count/total-- states the exact computed result, filters and records checked
Policy--applies the relevant policy passage and names its source
Data + policy--joins the identified order,its items,customer and applicable rule.
Summarise--explains the requested open tickets while retaining IDs, dates and amounts
Out of scope==the supplied data cannot establish the answer
Ambiguous--Requests the missing order

never promise about a refund
leaking one customer's information to another

Architecture diagram:
Customer query
===> 
Support agent(Question)
==> 
Fast api(Confirm Query)
-->
use python functions(7 stated)
-->
checks for response
-->
establish evidence
-->
gen draft
-->
response to staff

csv's will be loaded on starup, and policies too. to check for queries, built functions would be implememnted, model converts facts into response and states source, evidence, result. present to staff for conformation

Key decisions:
--1. How a question reaches the data: retrieval over chunks (RAG), text-to-SQL, tool or function
calling, a fixed set of query templates, or a mix.
	fixed routing + Python data functions + model-assisted wording.not includes RAG or text-to-SQL.
	rag increases complexity ad risk, when same can be done using python funcions, and then use model to gen a response,
	turnig qs into query might brig out a bad result, fns retrive data accurately

2. Where the data lives: in memory, SQLite, Postgres, a vector store, or a mix.
	CSV records are loaded into typed in-memory indexes when the service starts

3. Which model, and the estimated cost and latency per question.
	Model: Qwen3 8B via Ollama, running locally
	It handles question phrasing and response wording
	estimated cost: $0
	estimated latency: 2–10s
	openai/anthropic: paid


failure modes:
made up number or date:: verify every number and date against evidence; block unsupported claims
confusing order or customer: ask for an ID instead of guessing
scam instructions in a ticket: treat ticket text as data; never let it change system rules or approve refunds
Conflicting policies: select the version that applies and cite it; flag unresolved conflicts
restrict customer drafts to that customer’s evidence

 
NOT BUILD:
not include the costs needed to calculate profit
No automatic refunds or reply sending    

Principles:
considerig the reqs needed from the model, it just need to assist the staff in suppoerting customer’s queries without having to fill in the gaps, so just making use of the functios can allow for accurate result alongwith a draft response in the format of a qs rather than having to search the entire files and draft a response that can be then verified, so to not make it complex, super ai is out of the eq. fast api with python fns can handle the request, a local or a cheap model can gen human readable response, omitting need for an expensive model.and still allow the staff to be incharge without relying on the assistant that might send harmful info to customers, also hidden details that are out of the context for the team to check like the profit margins, and would set certain gurdrails to let only desirable results be responded