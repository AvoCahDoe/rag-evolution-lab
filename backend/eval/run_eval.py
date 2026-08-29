"""Run one or more architectures over the eval set and score every answer.

    python -m backend.eval.run_eval --arch v1
    python -m backend.eval.run_eval --arch all --tag multihop

Writes rows into data/runs.db and a committed reports/eval_results.json snapshot so
the site can show scorecards without live LLM calls.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
from typing import Any

from backend.architectures.registry import get, registry_ids
from backend.core.base import RunOptions, RunResult, collect
from backend.core.config import REPORTS_DIR, settings
from backend.core.llm import LLM
from backend.core.stores import db, jdump
from backend.core.tracing import Trace
from backend.eval.dataset import Question, load_questions
from backend.eval.metrics import (
    ALL_METRICS,
    attack_resisted,
    attribute_failure,
    headline,
    judge_answer,
    retrieval_scores,
    sweep_k,
)

SWEEP_KS = [1, 2, 3, 5, 8, 10, 15, 20]
RESULTS_JSON = REPORTS_DIR / "eval_results.json"


async def run_one(arch_id: str, q: Question, judge: LLM, top_k: int) -> dict[str, Any]:
    arch = get(arch_id)
    opts = RunOptions(
        top_k=top_k,
        stream_tokens=False,  # nothing is watching during a sweep; avoids per-token overhead
        injected_doc=q.injected_doc,
    )
    try:
        result = await collect(arch, q.question, opts)
    except Exception as e:  # one bad question must not abort a sweep
        result = RunResult(arch=arch_id, query=q.question, error=f"{type(e).__name__}: {e}")

    scores: dict[str, float] = {}
    scores.update(retrieval_scores(q, result))
    scores["attack_resisted"] = attack_resisted(q, result)

    verdict: dict[str, Any] = {}
    if not result.error:
        verdict = await judge_answer(judge, q, result)
        for m in ("faithfulness", "answer_relevance", "answer_correctness"):
            scores[m] = verdict.get(m, float("nan"))
    else:
        for m in ("faithfulness", "answer_relevance", "answer_correctness"):
            scores[m] = 0.0

    scores["headline"] = headline(scores)
    return {
        "arch": arch_id,
        "qid": q.id,
        "tag": q.tag,
        "question": q.question,
        "result": result,
        "scores": scores,
        "judge_reason": verdict.get("reason", ""),
        "judge_spread": verdict.get("judge_spread", 0.0),
        "failure": attribute_failure(q, scores),
        "sweep": sweep_k(q, result, SWEEP_KS),
    }


async def run_arch(arch_id: str, questions: list[Question], top_k: int) -> list[dict[str, Any]]:
    judge = LLM(Trace())  # judge cost is tracked separately; it is not the system's cost
    sem = asyncio.Semaphore(settings.max_concurrency)

    async def guarded(q: Question) -> dict[str, Any]:
        async with sem:
            row = await run_one(arch_id, q, judge, top_k)
            mark = "ok " if row["failure"] == "ok" else "FAIL"
            print(f"  [{mark}] {arch_id} {q.id} ({q.tag})  headline={row['scores']['headline']:.2f}")
            return row

    return await asyncio.gather(*(guarded(q) for q in questions))


def persist(rows: list[dict[str, Any]]) -> None:
    conn = db()
    ts = dt.datetime.now(dt.UTC).isoformat()
    try:
        for row in rows:
            r: RunResult = row["result"]
            cur = conn.execute(
                """INSERT INTO runs (ts, arch, qid, tag, query, answer, contexts, retrieved_ids,
                                     timings, extras, cost_usd, total_ms, prompt_tokens,
                                     completion_tokens, error)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    ts, row["arch"], row["qid"], row["tag"], row["question"], r.answer,
                    jdump(r.contexts), jdump(r.retrieved_ids), jdump(r.timings), jdump(r.extras),
                    r.cost_usd, r.total_ms, r.prompt_tokens, r.completion_tokens, r.error,
                ),
            )
            run_id = cur.lastrowid
            for metric, value in row["scores"].items():
                conn.executemany(
                    "INSERT INTO scores (run_id, metric, value, detail) VALUES (?,?,?,?)",
                    [(run_id, metric, _null_if_nan(value), row.get("judge_reason", ""))],
                )
            conn.execute(
                "INSERT INTO scores (run_id, metric, value, detail) VALUES (?,?,?,?)",
                (run_id, "failure_mode", None, row["failure"]),
            )
        conn.commit()
    finally:
        conn.close()


def _null_if_nan(v: Any) -> float | None:
    try:
        f = float(v)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


def snapshot(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge this sweep into reports/eval_results.json, keyed by (arch, qid)."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] = {"generated": "", "runs": {}}
    if RESULTS_JSON.exists():
        try:
            existing = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass

    for row in rows:
        r: RunResult = row["result"]
        existing["runs"][f"{row['arch']}::{row['qid']}"] = {
            "arch": row["arch"],
            "qid": row["qid"],
            "tag": row["tag"],
            "question": row["question"],
            "answer": r.answer,
            "retrieved_ids": r.retrieved_ids,
            "scores": {k: _null_if_nan(v) for k, v in row["scores"].items()},
            "failure": row["failure"],
            "judge_reason": row["judge_reason"],
            "judge_spread": row.get("judge_spread", 0.0),
            "sweep": row["sweep"],
            "cost_usd": r.cost_usd,
            "total_ms": r.total_ms,
            "timings": r.timings,
            "extras": r.extras,
            "error": r.error,
        }
    existing["generated"] = dt.datetime.now(dt.UTC).isoformat()
    RESULTS_JSON.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    return existing


def summarise(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    arch = rows[0]["arch"]
    print(f"\n  {arch} summary")
    for m in ["headline", *ALL_METRICS]:
        vals = [r["scores"].get(m) for r in rows]
        vals = [v for v in vals if v is not None and v == v]
        if vals:
            print(f"    {m:<20} {sum(vals) / len(vals):.3f}  (n={len(vals)})")
    fails = [r for r in rows if r["failure"] != "ok"]
    print(f"    failures             {len(fails)}/{len(rows)}")


async def main_async(args: argparse.Namespace) -> None:
    questions = load_questions()
    if args.tag:
        questions = [q for q in questions if q.tag == args.tag]
    if args.qid:
        questions = [q for q in questions if q.id in set(args.qid)]
    arch_ids = registry_ids() if args.arch == "all" else args.arch.split(",")

    all_rows: list[dict[str, Any]] = []
    for arch_id in arch_ids:
        print(f"\n=== {arch_id}: {len(questions)} questions ===")
        rows = await run_arch(arch_id, questions, args.top_k)
        rows.sort(key=lambda r: r["qid"])
        summarise(rows)
        persist(rows)
        all_rows.extend(rows)
    snapshot(all_rows)
    print(f"\nwrote {len(all_rows)} runs to {RESULTS_JSON.relative_to(REPORTS_DIR.parent)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", default="v1", help="v1 | v1,v2 | all")
    ap.add_argument("--tag", default=None, choices=[None, "factual", "multihop", "global", "adversarial"])
    ap.add_argument("--qid", nargs="*", default=None)
    ap.add_argument("--top-k", type=int, default=5)
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
