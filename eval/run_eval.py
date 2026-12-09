"""Compare accuracy with and without the clarification step.

Run from the repo root:  python eval/run_eval.py [--limit N] [--workers 1]

A question counts as correct when the predicted query's result matches the gold query's
result: same number of rows, and every gold column appears (as a multiset of values,
numbers rounded to 2 decimals) among the predicted columns. Extra columns are allowed.
"""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import groq
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from t2s import llm, pipeline  # noqa: E402
from t2s.db import QueryError, run_query  # noqa: E402

RESULTS_DIR = ROOT / "eval" / "results"


class Pick(BaseModel):
    option_index: int  # 0-based, or -1 if no option matches


def simulated_user(intent: str, clarify: pipeline.Clarify) -> str:
    """Pick the option that matches what the asker meant; if none does, type the intent instead."""
    options = "\n".join(f"{i}. {o}" for i, o in enumerate(clarify.options))
    pick = llm._parse(
        "You are a user of a database assistant. You know exactly what you meant by your question. "
        "Choose the option that matches your meaning. Return -1 only if none of them does.",
        f"What you meant: {intent}\n\nThe assistant asked: {clarify.question}\n{options}",
        Pick,
    )
    if 0 <= pick.option_index < len(clarify.options):
        return clarify.options[pick.option_index]
    return intent


def _norm(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 2)
    return v


def _column_bags(rows):
    if not rows:
        return []
    return [sorted((_norm(r[i]) for r in rows), key=repr) for i in range(len(rows[0]))]


def results_match(gold_rows, pred_rows) -> bool:
    if len(gold_rows) != len(pred_rows):
        return False
    if not gold_rows:
        return True
    pred_cols = _column_bags(pred_rows)
    for gold_col in _column_bags(gold_rows):
        if gold_col in pred_cols:
            pred_cols.remove(gold_col)
        else:
            return False
    return True


def run_one(q: dict, allow_clarify: bool) -> dict:
    record = {"id": q["id"], "kind": q["kind"], "question": q["question"],
              "mode": "clarify" if allow_clarify else "no_clarify",
              "asked": False, "correct": False}
    try:
        result = pipeline.ask(q["question"], allow_clarify=allow_clarify)
        if isinstance(result, pipeline.Clarify):
            answer = simulated_user(q.get("intent", q["question"]), result)
            record.update(asked=True, clarifying_question=result.question,
                          options=result.options, user_answer=answer)
            result = pipeline.ask(q["question"], (result.question, answer), allow_clarify)
        record.update(sql=result.sql, retried=result.retried, error=result.error)
        if result.error is None:
            _, gold_rows = run_query(q["gold_sql"])
            record["correct"] = results_match(gold_rows, result.rows)
    except (llm.RefusalError, QueryError, groq.APIError) as e:
        record["error"] = f"{type(e).__name__}: {e}"
    return record


def accuracy(records, kind=None):
    rs = [r for r in records if kind is None or r["kind"] == kind]
    return sum(r["correct"] for r in rs) / len(rs) if rs else 0.0


def ask_rate(records, kind):
    rs = [r for r in records if r["kind"] == kind]
    return sum(r["asked"] for r in rs) / len(rs) if rs else 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="only the first N clear and first N ambiguous questions")
    parser.add_argument("--workers", type=int, default=1, help="parallel questions (free Groq tier: keep at 1)")
    args = parser.parse_args()

    questions = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    if args.limit:
        questions = ([q for q in questions if q["kind"] == "clear"][:args.limit]
                     + [q for q in questions if q["kind"] == "ambiguous"][:args.limit])

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    by_mode = {}
    for allow_clarify in (False, True):
        mode = "clarify" if allow_clarify else "no_clarify"
        print(f"Running {len(questions)} questions, mode={mode} ...", flush=True)
        with ThreadPoolExecutor(args.workers) as pool:
            records = list(pool.map(lambda q: run_one(q, allow_clarify), questions))
        by_mode[mode] = records
        with open(RESULTS_DIR / f"{stamp}-{mode}.jsonl", "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    nc, c = by_mode["no_clarify"], by_mode["clarify"]
    n_clear = sum(q["kind"] == "clear" for q in questions)
    n_amb = len(questions) - n_clear
    table = "\n".join([
        f"| Questions | Without clarification | With clarification |",
        f"|---|---|---|",
        f"| Clear ({n_clear}) | {accuracy(nc, 'clear'):.0%} | {accuracy(c, 'clear'):.0%} |",
        f"| Ambiguous ({n_amb}) | {accuracy(nc, 'ambiguous'):.0%} | {accuracy(c, 'ambiguous'):.0%} |",
        f"| **All ({len(questions)})** | **{accuracy(nc):.0%}** | **{accuracy(c):.0%}** |",
        "",
        f"Clarifying question asked: {ask_rate(c, 'ambiguous'):.0%} of ambiguous, "
        f"{ask_rate(c, 'clear'):.0%} of clear questions (lower is better for clear).",
    ])
    print("\n" + table)
    (RESULTS_DIR / f"{stamp}-summary.md").write_text(table + "\n", encoding="utf-8")
    print(f"\nPer-question results in {RESULTS_DIR}")


if __name__ == "__main__":
    main()
