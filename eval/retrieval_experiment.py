"""Local, retrieval-only experiment: can similarity search find the evidence each question rests on?

    pip install -r eval/requirements-eval.txt      # optional; not part of the service requirements
    python eval/retrieval_experiment.py [eval/runs/run2-after-fixes-no-model.jsonl]

What it does (everything runs on this machine; no project data goes to any provider, and no model writes an answer):
  1. Chunks every CSV row (orders, customers, products, order_items, returns, tickets) and every non-empty line of the
     six policy files. Ticket text is embedded locally only.
  2. Embeds the chunks with a small local model (fastembed, BAAI/bge-small-en-v1.5; the model file is downloaded once).
  3. For each question, retrieves the top 8 and top 20 chunks and compares them with the independently recorded gold
     evidence in expected.json (the rows and policy lines the expected answer was derived from).
  4. Compares Part B's own evidence (from a saved run) with the same gold evidence.

This measures whether the right evidence can be found. It does NOT measure the quality of any generated answer.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA, POLICIES = ROOT / "kettlewick" / "data", ROOT / "kettlewick" / "policies"
MODEL = "BAAI/bge-small-en-v1.5"
KEY_FIELD = {"orders": "order_id", "customers": "customer_id", "products": "sku", "returns": "return_id", "tickets": "ticket_id"}


def build_chunks() -> list[tuple[str, str]]:
    """[(key, text)]. Keys match the gold keys in expected.json."""
    chunks: list[tuple[str, str]] = []
    for table in ("orders", "customers", "products", "returns", "tickets", "order_items"):
        with open(DATA / f"{table}.csv", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                key = f"{table}:{r['order_id']}:{r['line_no']}" if table == "order_items" else f"{table}:{r[KEY_FIELD[table]]}"
                chunks.append((key, f"{table} record: " + ", ".join(f"{k} {v}" for k, v in r.items() if v != "")))
    for p in sorted(POLICIES.glob("*.md")):
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                chunks.append((f"policy:{p.name}:L{n}", f"policy {p.name}: {line.strip('- ').strip()}"))
    return chunks


def part_b_keys(evidence: list[dict]) -> set[str]:
    """Maps Part B evidence items to the same keys. Computed values and request echoes are not rows, so are skipped."""
    keys: set[str] = set()
    singular = {"order_ids": "orders", "return_ids": "returns", "ticket_ids": "tickets", "customer_ids": "customers"}
    for e in evidence:
        if e.get("source") == "record":
            keys.add(f"{e['table']}:{e['id']}")
        elif e.get("source") == "query":
            for field, table in singular.items():
                keys.update(f"{table}:{i}" for i in e.get(field, []))
            keys.update(f"{e['table']}:{i}" for i in e.get("amounts", {}))  # sums list their rows as {id: amount}
        elif e.get("source") == "policy":
            lines = (POLICIES / e["document"]).read_text(encoding="utf-8").splitlines()
            keys.update(f"policy:{e['document']}:L{n}" for n, ln in enumerate(lines, 1) if e["passage"] and e["passage"] in ln)
    return keys


def main() -> None:
    try:
        import truststore
        truststore.inject_into_ssl()  # use the OS certificate store (TLS verification stays on)
    except ImportError:
        pass
    try:
        import numpy as np
        from fastembed import TextEmbedding
    except ImportError:
        sys.exit("fastembed is not installed. Optional step: pip install -r eval/requirements-eval.txt")
    run_path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "runs" / "run2-after-fixes-no-model.jsonl"
    expected = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    run = {r["id"]: r for r in map(json.loads, run_path.read_text(encoding="utf-8").splitlines())}

    chunks = build_chunks()
    model = TextEmbedding(MODEL, cache_dir=str(HERE / ".model_cache"))
    mat = np.array(list(model.embed([t for _, t in chunks], batch_size=64)))
    mat /= np.linalg.norm(mat, axis=1, keepdims=True)
    print(f"{len(chunks)} chunks embedded locally with {MODEL}")

    rows = []
    for e in expected:
        gold = set(e["gold"])
        if not gold:
            continue
        q = np.array(next(model.query_embed(e["question"])))
        order = np.argsort(-(mat @ (q / np.linalg.norm(q))))
        top = {k: [chunks[i][0] for i in order[:k]] for k in (8, 20)}
        pb = part_b_keys(run[e["id"]]["evidence"]) if e["id"] in run else set()
        rows.append({
            "id": e["id"], "kind": e["kind"], "gold_size": len(gold),
            "rag8_recall": len(gold & set(top[8])) / len(gold), "rag20_recall": len(gold & set(top[20])) / len(gold),
            "rag8_all": gold <= set(top[8]), "rag20_all": gold <= set(top[20]),
            "rag8_precision": len(gold & set(top[8])) / 8,
            "rag8_missing": sorted(gold - set(top[8]))[:6],
            "partb_recall": len(gold & pb) / len(gold), "partb_all": gold <= pb,
            "partb_precision": (len(gold & pb) / len(pb)) if pb else 0.0, "partb_keys": len(pb),
            "partb_missing": sorted(gold - pb)[:6],
        })
    (HERE / "runs" / "retrieval.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")

    kinds = sorted({r["kind"] for r in rows})
    print(f"{'kind':13} {'n':>2} | {'RAG@8 all':>9} {'recall':>6} | {'RAG@20 all':>10} {'recall':>6} | {'PartB all':>9} {'recall':>6} {'prec':>5}")
    for group in kinds + ["ALL"]:
        g = [r for r in rows if group == "ALL" or r["kind"] == group]
        m = lambda f: sum(r[f] for r in g) / len(g)  # noqa: E731
        print(f"{group:13} {len(g):>2} | {sum(r['rag8_all'] for r in g):>6}/{len(g):<2} {m('rag8_recall'):>6.2f} | "
              f"{sum(r['rag20_all'] for r in g):>7}/{len(g):<2} {m('rag20_recall'):>6.2f} | "
              f"{sum(r['partb_all'] for r in g):>6}/{len(g):<2} {m('partb_recall'):>6.2f} {m('partb_precision'):>5.2f}")
    print("questions whose gold set is larger than 8 / 20 rows (cannot fit in top-k):",
          [r["id"] for r in rows if r["gold_size"] > 8], [r["id"] for r in rows if r["gold_size"] > 20])


if __name__ == "__main__":
    main()
