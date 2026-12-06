"""Part C: the evaluation set, its expected answers, the scorer, and a no-key regression run. No network, no model."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

EVAL = Path(__file__).resolve().parent.parent / "eval"
sys.path.insert(0, str(EVAL))
import expected as expected_mod  # noqa: E402
import score  # noqa: E402

from copilot.api import create_app  # noqa: E402
from copilot.llm import NullProvider  # noqa: E402
from copilot.settings import Settings  # noqa: E402


def test_set_has_30_questions_and_three_per_kind():
    qs = json.loads((EVAL / "questions.json").read_text(encoding="utf-8"))
    kinds = {}
    for q in qs:
        kinds[q["kind"]] = kinds.get(q["kind"], 0) + 1
    assert len(qs) >= 30 and len(kinds) == 7 and min(kinds.values()) >= 3, kinds


def test_committed_expected_answers_match_a_fresh_derivation_from_the_csvs():
    fresh = json.loads(json.dumps(expected_mod.build(), ensure_ascii=False))
    assert fresh == json.loads((EVAL / "expected.json").read_text(encoding="utf-8"))


def test_scorer_exact_numbers_lists_and_refusals():
    n = {"status": "answered", "must_num": [3]}
    assert score.score_item(n, {"status": "answered", "answer": "3 orders matched in 2026-09."})["pass"]
    assert not score.score_item(n, {"status": "answered", "answer": "13 orders matched."})["pass"]  # 3 is not inside 13
    assert score.has_number("totalling PKR 53,400", 53400)
    t = {"status": "answered", "tickets": {"T0068": {"need_re": "return"}, "T0069": {"need_re": "arrive"}}}
    s = score.score_item(t, {"status": "answered", "answer": "T0068: asks to return it."})
    assert s["recall"] == 0.5 and s["precision"] == 1.0 and not s["pass"]
    r = {"status": "refused", "refusal_explains": True}
    assert score.score_item(r, {"status": "refused", "answer": "The Kettlewick files cannot answer that."})["pass"]
    assert not score.score_item(r, {"status": "refused", "answer": "I am not sure what you mean."})["pass"]


def test_all_30_questions_pass_without_a_model_or_key():
    """Regression for the router/wording fixes found by the first evaluation run."""
    client = TestClient(create_app(Settings(llm_provider="none"), NullProvider()))
    qs = json.loads((EVAL / "questions.json").read_text(encoding="utf-8"))
    results = [{"id": q["id"], "latency_s": 0.0, **client.post("/ask", json={"question": q["question"]}).json()} for q in qs]
    bad = [(q["id"], q["failed"]) for q in score.summarise(expected_mod.build(), results)["per_question"] if not q["pass"]]
    assert not bad, bad


def test_no_api_key_in_eval_files():
    for p in EVAL.rglob("*"):
        if p.is_file() and ".model_cache" not in p.parts and "__pycache__" not in p.parts:
            assert "gsk_" not in p.read_text(encoding="utf-8", errors="ignore"), p
