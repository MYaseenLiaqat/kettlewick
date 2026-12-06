"""Runs eval/questions.json against the Part B app in-process and saves one JSON line per question.

    python eval/run_eval.py --name run1-before-fixes            # uses .env / environment as the service does
    python eval/run_eval.py --name run0-no-model --no-model     # template wording only, no Groq call

Only the question text is passed to the app (agent mode), exactly as the manual-check page does. Expected answers are
never read here. The key is read by the service's own settings inside this process and is never printed or saved.

Groq safeguards: calls are counted by MeteredGroq; at most MAX_CALLS per run; one attempt per call, no retries;
about 2 s between model calls; the run stops at the first provider error (including a 429).
Which answers reach the model is decided by the service (only lookups and counts/totals, never an answer that
names a customer id); the model receives only the finished template sentence, never the question or ticket text.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from copilot.api import create_app  # noqa: E402
from copilot.llm import GroqProvider, LLMError, NullProvider, _tls_verify  # noqa: E402
from copilot.settings import Settings  # noqa: E402

MAX_CALLS = 12
PAUSE_S = 2.0


class RunStopped(Exception):
    pass


class MeteredGroq(GroqProvider):
    """Same request as GroqProvider, but counts calls, records the returned `usage`, and stops on the first error."""

    def __init__(self, base: GroqProvider):
        super().__init__(base._key, base._model, base._url, base._timeout)
        self.calls = 0
        self.last_usage: dict | None = None
        self.failed: str | None = None

    def complete(self, system: str, user: str) -> str:
        if self.calls >= MAX_CALLS:
            self.failed = f"call cap {MAX_CALLS} reached"
            raise LLMError(self.failed)
        if self.calls:
            time.sleep(PAUSE_S)
        self.calls += 1
        body = {"model": self._model, "temperature": 0, "max_tokens": 500,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        try:
            r = httpx.post(f"{self._url}/chat/completions", json=body, timeout=self._timeout, verify=_tls_verify(),
                           headers={"Authorization": f"Bearer {self._key}"})
            r.raise_for_status()
            data = r.json()
            text = data["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001  (message below never includes the key or URL)
            code = getattr(getattr(e, "response", None), "status_code", None)
            self.failed = f"{type(e).__name__}" + (f" HTTP {code}" if code else "")
            raise LLMError(self.failed) from e
        usage = data.get("usage") if isinstance(data, dict) else None
        self.last_usage = {"prompt": usage.get("prompt_tokens"), "completion": usage.get("completion_tokens"),
                           "total": usage.get("total_tokens")} if isinstance(usage, dict) else None
        if not isinstance(text, str) or not text.strip():
            self.failed = "empty reply"
            raise LLMError(self.failed)
        return text.strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--no-model", action="store_true")
    ap.add_argument("--only", help="comma-separated question ids to run (used to re-run affected questions)")
    args = ap.parse_args()

    settings = Settings()
    provider = NullProvider()
    if not args.no_model:
        from copilot.llm import build_provider
        built = build_provider(settings)
        if isinstance(built, GroqProvider):
            provider = MeteredGroq(built)
    client = TestClient(create_app(settings, provider))
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    if args.only:
        keep = {int(x) for x in args.only.split(",")}
        questions = [q for q in questions if q["id"] in keep]

    out_path = HERE / "runs" / f"{args.name}.jsonl"
    out_path.parent.mkdir(exist_ok=True)
    stopped = None
    with out_path.open("w", encoding="utf-8") as f:
        for q in questions:
            before = getattr(provider, "calls", 0)
            if isinstance(provider, MeteredGroq):
                provider.last_usage = None
            t0 = time.perf_counter()
            r = client.post("/ask", json={"question": q["question"]})
            latency = time.perf_counter() - t0 - (PAUSE_S if getattr(provider, "calls", 0) > before and before else 0)
            body = r.json() if r.status_code == 200 else {"answer": f"HTTP {r.status_code}", "status": "error", "method": "", "evidence": []}
            calls = getattr(provider, "calls", 0) - before
            row = {"id": q["id"], "kind": q["kind"], "question": q["question"], "status": body["status"],
                   "answer": body["answer"], "method": body["method"], "evidence": body["evidence"],
                   "latency_s": round(latency, 4), "model_calls": calls,
                   "tokens": getattr(provider, "last_usage", None) if calls else None,
                   "model": provider.name}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if isinstance(provider, MeteredGroq) and provider.failed:
                stopped = f"stopped after Q{q['id']}: provider error ({provider.failed})"
                break
    total = getattr(provider, "calls", 0)
    print(f"saved {out_path.name}; model={provider.name}; groq calls this run={total}")
    if stopped:
        print(stopped)
        sys.exit(2)


if __name__ == "__main__":
    main()
