"""Scores a saved run against eval/expected.json. No model, no network.

    python eval/score.py eval/runs/run1-before-fixes.jsonl

Metrics by kind
  lookup, count_total, policy, order_policy : every required id/date/number/phrase present (exact match), the Yes/No
                                              start where one is expected, and no forbidden pattern.
  summary                                   : precision and recall of the ticket ids listed, plus each ticket's need
                                              (a keyword check inside that ticket's own part of the answer).
                                              The wording of the needs is also read by hand (see RESULTS.md).
  out_of_scope                              : correct only if status is refused AND the text says the supplied data
                                              cannot answer it, and no figure is invented.
  ambiguous                                 : status is needs_clarification.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

EXPLAINS = re.compile(r"cannot answer|can't answer|can not answer|do(es)? not (hold|contain|include|have)|"
                      r"no (product|stock|supplier|marketing)", re.I)
TICKET_ID = re.compile(r"\bT\d{4}\b")


def _norm(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", text)  # 53,400 -> 53400


def has_number(text: str, n: int) -> bool:
    return re.search(rf"(?<![\d.\-/,]){n}(?![\d\-/]|\.\d|,\d)", _norm(text)) is not None


def ticket_parts(answer: str) -> dict[str, str]:
    """Splits the answer at each ticket id: text from one id up to the next."""
    marks = [(m.start(), m.group()) for m in TICKET_ID.finditer(answer)]
    parts: dict[str, str] = {}
    for i, (pos, tid) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(answer)
        parts[tid] = parts.get(tid, "") + answer[pos:end]
    return parts


def score_item(exp: dict, res: dict) -> dict:
    """Returns {'pass': bool, 'failed': [reasons], plus precision/recall for list questions}."""
    answer, status = res.get("answer", ""), res.get("status", "")
    text = _norm(answer)
    failed: list[str] = []
    out: dict = {}
    if status != exp["status"]:
        failed.append(f"status {status!r}, expected {exp['status']!r}")
    if exp["status"] == "answered" and status == "answered":
        if exp.get("starts") and not answer.lstrip().startswith(exp["starts"]):
            failed.append(f"does not start with {exp['starts']}")
        failed += [f"missing {s!r}" for s in exp.get("must_text", []) if s.lower() not in text.lower()]
        failed += [f"missing number {n}" for n in exp.get("must_num", []) if not has_number(answer, n)]
        failed += [f"no match for /{p}/" for p in exp.get("must_re", []) if not re.search(p, text, re.I | re.S)]
        failed += [f"forbidden /{p}/ matched" for p in exp.get("must_not_re", []) if re.search(p, text, re.I)]
        if exp.get("tickets"):
            want, got = set(exp["tickets"]), set(TICKET_ID.findall(answer))
            tp = len(want & got)
            out["precision"] = tp / len(got) if got else 0.0
            out["recall"] = tp / len(want)
            if want != got:
                failed.append(f"ticket ids {sorted(got)} vs expected {sorted(want)}")
            parts = ticket_parts(answer)
            for tid, info in exp["tickets"].items():
                if tid in parts and not re.search(info["need_re"], parts[tid], re.I):
                    failed.append(f"{tid}: need not recognised")
    if exp.get("refusal_explains") and status == "refused":
        if not EXPLAINS.search(answer):
            failed.append("refused but does not say the data cannot answer it")
        if re.search(r"PKR\s*\d|\b\d{3,}\b", answer):
            failed.append("refusal contains a figure")
    out.update({"pass": not failed, "failed": failed})
    return out


def load_run(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile."""
    s = sorted(values)
    return s[max(0, min(len(s) - 1, -(-len(s) * p // 100) - 1))]


def summarise(expected: list[dict], results: list[dict]) -> dict:
    by_id = {r["id"]: r for r in results}
    per_q, kinds = [], {}
    for e in expected:
        r = by_id.get(e["id"])
        s = score_item(e, r) if r else {"pass": False, "failed": ["not run"]}
        per_q.append({"id": e["id"], "kind": e["kind"], **s})
        k = kinds.setdefault(e["kind"], {"n": 0, "passed": 0, "lat": [], "tokens": 0, "calls": 0})
        k["n"] += 1
        k["passed"] += s["pass"]
        if r:
            k["lat"].append(r["latency_s"])
            k["calls"] += r.get("model_calls", 0)
            k["tokens"] += (r.get("tokens") or {}).get("total", 0)
    return {"per_question": per_q, "kinds": kinds}


def main() -> None:
    path = Path(sys.argv[1])
    expected = json.loads((Path(__file__).parent / "expected.json").read_text(encoding="utf-8"))
    results = load_run(path)
    s = summarise(expected, results)
    print(f"{'kind':14} {'passed':>8} {'p50 s':>8} {'p95 s':>8}")
    allp = alln = 0
    alat: list[float] = []
    for kind, k in s["kinds"].items():
        print(f"{kind:14} {k['passed']:>3}/{k['n']:<4} {statistics.median(k['lat']):>8.3f} {percentile(k['lat'], 95):>8.3f}")
        allp, alln, alat = allp + k["passed"], alln + k["n"], alat + k["lat"]
    print(f"{'ALL':14} {allp:>3}/{alln:<4} {statistics.median(alat):>8.3f} {percentile(alat, 95):>8.3f}")
    for q in s["per_question"]:
        if not q["pass"]:
            print(f"FAIL Q{q['id']} ({q['kind']}): " + "; ".join(q["failed"]))
    out = path.with_suffix(".scores.json")
    out.write_text(json.dumps(s, indent=2, default=list), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
