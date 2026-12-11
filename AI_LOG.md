# AI log

I used ChatGPT to discuss the first design and Claude Code to help plan and build most of the service, tests, evaluation, review fixes, and documents. I gave the project direction, reviewed the plans and results, and decided what to keep. The entries below describe AI-assisted work; not that I wrote all the code myself.

## 1. Part A: design

**Tool:** Chatgpt

I asked ChatGPT to review my first design draft and help make the choices clearer. I kept the main approach: Python functions for the support tasks, a local Qwen model in the design, and no automatic refund approvals. The reviewed design added clearer explanations and alternatives. Later, Claude Code rewrote `docs/DESIGN.md` in simpler language while keeping the design choices. My first draft is still in Git history.

## 2. Part B: plan and service

**Tool:** Claude Code

I asked Claude Code to read the assignment and design, propose a plan with options, and wait for my approval before building. The service loads the CSV and policy data, uses Python to find facts and apply rules, and returns evidence with each answer. I chose Groq’s free API because a local model was not practical on my computer. The first model setting returned an error, so it was changed to `openai/gpt-oss-20b`. The service still runs with template answers when no key is set.

## 3. Part B: tests, safety, and review page

**Tool:** Claude Code

I asked for tests, a review of what data could reach the model, and a small page where I could compare answers with the source files. Testing found several routing and wording problems, which were fixed. Policy decisions and ticket summaries use templates; the model may only reword certain finished answers.

An AI tool accidentally printed a line from `.env`. I rotated the key afterwards. Groq’s training position and whether Zero Data Retention is enabled for my account were not confirmed. The page was checked through its HTTP responses and JavaScript syntax, but I did not test it by clicking through a browser.

## 4. Part C: evaluation

**Tool:** Claude Code

I asked for 30 questions with expected answers derived from the CSVs and policies, scoring, failure analysis, and an experiment. The first run passed 24 of 30. The failures led to six small fixes, and the offline run then passed 30 of 30. These questions are now regression checks, not a prediction of performance on new questions.

The experiment tested local retrieval, not a full RAG answer system. The complete live-model run was not repeated after the fixes: 13 of the 20 planned Groq calls had already been used. `eval/RESULTS.md` records the results and limits.

## 5. Part D and final review

**Tool:** Claude Code

I asked Claude Code to review the supplied support module, rank its problems, and fix the top three with tests that failed on the original code. The fixes covered return eligibility, order lookup, and limiting what the model receives. A later test showed that a word check could still allow misleading return advice, so the final Part D module uses a code-written sentence for return decisions and does not ask a model to reword them.

Claude Code also helped simplify the final documents and update the README. The most recent reported full test run passed 78 tests. The review and remaining limits are in `review/REVIEW.md`; the design changes are in `docs/DESIGN-DRIFT.md`.
