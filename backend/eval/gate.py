"""The stage gate. A stage is not finished until this has run.

    python -m backend.eval.gate --arch v2

Runs the new stage and re-runs every earlier stage on the same corpus, judge and day,
regenerates every figure, and writes reports/vN/report.md. Exits non-zero if the stage
regressed against its predecessor without explanation, so it can also be a CI check.
"""

from __future__ import annotations

import argparse
import asyncio

from backend.architectures.registry import registry_ids
from backend.core.config import REPORTS_DIR
from backend.eval.dataset import load_questions
from backend.eval.plots import agg_by_arch, generate_all, load_results
from backend.eval.report import TRADEOFFS, regressions, write_report
from backend.eval.run_eval import persist, run_arch, snapshot, summarise

REGRESSION_TOLERANCE = 0.02


async def gate(arch: str, rerun_all: bool, top_k: int) -> int:
    order = registry_ids()
    if arch not in order:
        raise SystemExit(f"{arch} is not registered - implement it first")
    idx = order.index(arch)
    prev = order[idx - 1] if idx > 0 else None

    # Re-running the earlier stages is the point: same corpus, same judge, same day.
    # Comparing today's v2 against a v1 scored last week is how misleading charts happen.
    targets = order[: idx + 1] if rerun_all else ([prev, arch] if prev else [arch])
    targets = [t for t in dict.fromkeys(targets) if t]

    questions = load_questions()
    all_rows = []
    for t in targets:
        print(f"\n=== {t}: {len(questions)} questions ===")
        rowset = await run_arch(t, questions, top_k)
        rowset.sort(key=lambda r: r["qid"])
        summarise(rowset)
        persist(rowset)
        all_rows.extend(rowset)
    snapshot(all_rows)

    figures = generate_all(arch, prev)
    report = write_report(arch, prev, figures)
    print(f"\nreport: {report}")
    print(f"figures: {len(figures)} in {REPORTS_DIR / 'plots'}")

    if not prev:
        return 0

    data = load_results()
    head_now = agg_by_arch(data, "headline").get(arch) or 0.0
    head_prev = agg_by_arch(data, "headline").get(prev) or 0.0
    regs = regressions(data, arch, prev)
    print(f"\nheadline {prev} {head_prev:.3f} -> {arch} {head_now:.3f}")
    if regs:
        print(f"{len(regs)} per-question regressions: {', '.join(r['qid'] for r in regs)}")

    if head_now < head_prev - REGRESSION_TOLERANCE:
        if arch in TRADEOFFS:
            print(
                f"\n{arch} scores below {prev} overall, and the report documents why "
                "(see 'Accepted tradeoff'). Passing on the documented explanation."
            )
            print("\nGATE PASSED")
            return 0
        print(
            f"\nGATE FAILED: {arch} scores below {prev} overall. This is not automatically "
            "wrong - later stages do trade accuracy for other properties - but it needs an "
            "explanation in report.py's TRADEOFFS before moving on."
        )
        return 1
    print("\nGATE PASSED")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", required=True)
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument(
        "--only-prev",
        action="store_true",
        help="re-run only the previous stage instead of all earlier stages (faster, cheaper)",
    )
    args = ap.parse_args()
    raise SystemExit(asyncio.run(gate(args.arch, not args.only_prev, args.top_k)))


if __name__ == "__main__":
    main()
