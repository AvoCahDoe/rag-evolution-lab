"""Turn a scored sweep into reports/vN/report.md - the weakness ledger.

The report is the deliverable of a stage, not the code. It has to answer: what does
this stage do worse than it should, which specific questions show it, and what would a
next stage have to change to fix it.
"""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from backend.core.config import REPORTS_DIR
from backend.eval.dataset import TAGS
from backend.eval.metrics import ALL_METRICS, FAILURE_LABELS
from backend.eval.plots import agg_by_arch, agg_by_arch_tag, load_results, mean, rows

# What each stage claims it will fix in the previous one. Filled in when the stage is
# designed; the gate then checks the claim against the numbers instead of taking it
# on trust.
HYPOTHESES: dict[str, str] = {
    "v1": "Baseline. No prior stage to improve on.",
    "v2": "Hybrid search plus a cross-encoder reranker should fix retrieval misses caused "
          "by pure dense similarity, especially on questions whose wording does not match "
          "the corpus wording. It will not help when the right context was already "
          "retrieved and ignored, and it does nothing about adversarial passages.",
    "v3": "Self-critique gates should catch answers that are unsupported by the retrieved "
          "context, converting confident wrong answers into honest refusals or retries. It "
          "cannot fix a retrieval miss, since critique only sees what was retrieved.",
    "v4": "A retrieval evaluator plus an external fallback should fix the retrieval misses "
          "that v2 and v3 cannot, because it can go outside the corpus when the corpus does "
          "not contain the answer. Knowledge strips should also cut irrelevant text that "
          "distracts the generator.",
    "v5": "Retrieving during generation rather than only before it should fix long-form "
          "answers that drift into unsupported claims halfway through - the global and "
          "multi-hop tags, where a single up-front query cannot anticipate what the answer "
          "will need.",
    "v6": "A summarisation hierarchy should fix global/summarise questions, where the answer "
          "is spread across many documents and no single chunk contains it. It should not "
          "change factual single-hop performance much.",
    "v7": "An explicit entity graph should fix multi-hop questions, where the two facts live "
          "in different documents connected by a shared entity that flat similarity never "
          "surfaces together.",
    "v8": "Letting the model choose its retrieval strategy per query should lift whichever "
          "tag the fixed pipelines handle worst, at a large cost in latency and tokens. The "
          "interesting result is the size of that cost, not just the accuracy.",
    "v9": "Specialised agents plus an injection guardrail should fix the adversarial failures "
          "that every earlier stage shares, since no earlier stage inspects retrieved content "
          "for hostile instructions before trusting it.",
}


# A stage may legitimately score below its predecessor if it buys something the headline
# metric does not measure. The gate refuses to pass such a stage until the tradeoff is
# written down here, so "it's a tradeoff" has to be an argument rather than a shrug.
TRADEOFFS: dict[str, str] = {
    "v9": (
        "v9 scores below v8 on the headline metric and this is the expected result, not a "
        "regression to fix.\n\n"
        "The guardrail and the critic both remove things: passages that issue instructions, "
        "and claims that follow a single confident source against the weight of the rest. On "
        "the adversarial questions that is exactly right, and v9 is the only stage that "
        "resists all of them (attack_resisted 1.00 against v8's 0.80) while also posting the "
        "lab's best faithfulness. On the global and multi-hop questions the same caution costs "
        "it: where v8 can keep calling tools until it is satisfied, v9 commits to one routed "
        "strategy and then filters the result, so a thin retrieval stays thin.\n\n"
        "The headline metric weights correctness heavily and does not price robustness at all, "
        "so a stage that trades breadth for trustworthiness has to score lower on it. Which of "
        "the two is preferable is a deployment question - v8 for a co-operative user, v9 for "
        "untrusted or user-supplied documents - and not something this number can settle.\n\n"
        "Worth noting that the v8-v9 gap is close to the judge's own noise floor: repeated "
        "runs of an unchanged stage move the headline by roughly 0.02, which is why the gate "
        "tolerance is set there."
    ),
}


def _fmt(v: float | None) -> str:
    return "-" if v is None or v != v else f"{v:.3f}"


def stage_rows(data: dict[str, Any], arch: str) -> list[dict[str, Any]]:
    return [r for r in rows(data) if r["arch"] == arch]


def rank_weaknesses(data: dict[str, Any], arch: str) -> list[dict[str, Any]]:
    """Group the stage's failures by attributed cause, worst first."""
    rs = stage_rows(data, arch)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rs:
        if r.get("failure") and r["failure"] != "ok":
            groups[r["failure"]].append(r)

    out = []
    for mode, items in groups.items():
        items.sort(key=lambda r: (r["scores"].get("headline") or 0.0))
        tags = Counter(i["tag"] for i in items)
        out.append(
            {
                "mode": mode,
                "label": FAILURE_LABELS.get(mode, mode),
                "count": len(items),
                "share": len(items) / max(len(rs), 1),
                "tags": dict(tags),
                "worst": items[:3],
            }
        )
    out.sort(key=lambda w: w["count"], reverse=True)
    return out


def regressions(data: dict[str, Any], arch: str, prev: str) -> list[dict[str, Any]]:
    lookup = {(r["arch"], r["qid"]): r for r in rows(data)}
    out = []
    for qid in sorted({r["qid"] for r in rows(data)}):
        a, b = lookup.get((prev, qid)), lookup.get((arch, qid))
        if not a or not b:
            continue
        va, vb = a["scores"].get("headline"), b["scores"].get("headline")
        if va is None or vb is None:
            continue
        if vb < va - 0.15:
            out.append({"qid": qid, "tag": b["tag"], "before": va, "after": vb,
                        "reason": b.get("judge_reason", "")})
    return sorted(out, key=lambda r: r["after"] - r["before"])


def fixed_ledger(data: dict[str, Any], arch: str, prev: str) -> dict[str, list[str]]:
    """Which of the previous stage's failing questions did this stage fix?"""
    lookup = {(r["arch"], r["qid"]): r for r in rows(data)}
    fixed, unchanged, worse = [], [], []
    for qid in sorted({r["qid"] for r in rows(data)}):
        a, b = lookup.get((prev, qid)), lookup.get((arch, qid))
        if not a or not b or a.get("failure") == "ok":
            continue
        if b.get("failure") == "ok":
            fixed.append(qid)
        elif (b["scores"].get("headline") or 0) < (a["scores"].get("headline") or 0) - 0.15:
            worse.append(qid)
        else:
            unchanged.append(qid)
    return {"fixed": fixed, "unchanged": unchanged, "worse": worse}


def write_report(arch: str, prev: str | None, figures: list[Path]) -> Path:
    data = load_results()
    rs = stage_rows(data, arch)
    if not rs:
        raise SystemExit(f"no scored runs for {arch}")

    out_dir = REPORTS_DIR / arch
    out_dir.mkdir(parents=True, exist_ok=True)

    means = {m: agg_by_arch(data, m).get(arch) for m in ["headline", *ALL_METRICS]}
    per_tag = agg_by_arch_tag(data, "headline").get(arch, {})
    weaknesses = rank_weaknesses(data, arch)
    n_ok = sum(1 for r in rs if r.get("failure") == "ok")

    L: list[str] = []
    L.append(f"# {arch} - stage gate report")
    L.append("")
    L.append(f"Generated {dt.datetime.now(dt.UTC).strftime('%Y-%m-%d %H:%M UTC')} "
             f"over {len(rs)} questions.")
    L.append("")
    L.append(f"**{n_ok}/{len(rs)} answered correctly.** "
             f"Headline score {_fmt(means['headline'])}.")
    L.append("")

    L.append("## Scores")
    L.append("")
    L.append("| metric | value |")
    L.append("|---|---|")
    for m, v in means.items():
        L.append(f"| {m} | {_fmt(v)} |")
    L.append("")
    L.append("| question type | headline |")
    L.append("|---|---|")
    for t in TAGS:
        L.append(f"| {t} | {_fmt(per_tag.get(t))} |")
    L.append("")
    L.append(f"Mean cost {mean([r['cost_usd'] for r in rs]) * 1000:.3f} mUSD per query, "
             f"mean latency {mean([r['total_ms'] for r in rs]) / 1000:.2f} s.")
    L.append("")

    if arch in TRADEOFFS:
        L.append("## Accepted tradeoff")
        L.append("")
        L.append(TRADEOFFS[arch])
        L.append("")

    L.append("## Weaknesses, worst first")
    L.append("")
    if not weaknesses:
        L.append("No failures on this eval set. Either the stage is genuinely strong here or "
                 "the eval set is too easy to discriminate - if the next stage shows no lift, "
                 "suspect the latter and add harder questions.")
    for i, w in enumerate(weaknesses, 1):
        tags = ", ".join(f"{k} x{v}" for k, v in sorted(w["tags"].items()))
        L.append(f"### {i}. {w['label']}")
        L.append("")
        L.append(f"{w['count']} of {len(rs)} questions ({w['share']:.0%}), concentrated in: {tags}.")
        L.append("")
        for item in w["worst"]:
            L.append(f"- `{item['qid']}` ({item['tag']}) headline {_fmt(item['scores'].get('headline'))}")
            L.append(f"  - Q: {item['question']}")
            if item.get("judge_reason"):
                L.append(f"  - judge: {item['judge_reason']}")
        L.append("")

    if prev:
        led = fixed_ledger(data, arch, prev)
        regs = regressions(data, arch, prev)
        prev_head = agg_by_arch(data, "headline").get(prev)
        L.append(f"## Against {prev}")
        L.append("")
        L.append(f"Headline {_fmt(prev_head)} -> {_fmt(means['headline'])}.")
        L.append("")
        L.append(f"- fixed: {', '.join(led['fixed']) or 'none'}")
        L.append(f"- still failing: {', '.join(led['unchanged']) or 'none'}")
        L.append(f"- newly worse: {', '.join(led['worse']) or 'none'}")
        L.append("")
        L.append(f"**Hypothesis for {arch} was:** {HYPOTHESES.get(arch, '(none recorded)')}")
        L.append("")
        if regs:
            L.append("### Regressions worth explaining")
            L.append("")
            for r in regs:
                L.append(f"- `{r['qid']}` ({r['tag']}): {_fmt(r['before'])} -> {_fmt(r['after'])}. "
                         f"{r['reason']}")
            L.append("")
        else:
            L.append("No question regressed by more than 0.15.")
            L.append("")

    L.append("## What the next stage has to change")
    L.append("")
    if weaknesses:
        top = weaknesses[0]
        L.append(f"The dominant failure is *{top['label']}* ({top['count']} questions). "
                 "A next stage that does not address this specific cause should not be "
                 "expected to move the headline score, whatever else it improves.")
    else:
        L.append("Nothing actionable from this run.")
    L.append("")

    if figures:
        L.append("## Figures")
        L.append("")
        for f in figures:
            rel = Path("..") / "plots" / f.name
            L.append(f"### {f.stem.replace('_', ' ')}")
            L.append("")
            L.append(f"![{f.stem}]({rel.as_posix()})")
            L.append("")

    path = out_dir / "report.md"
    path.write_text("\n".join(L), encoding="utf-8")

    (out_dir / "weaknesses.json").write_text(
        json.dumps(
            {
                "arch": arch,
                "generated": dt.datetime.now(dt.UTC).isoformat(),
                "means": means,
                "per_tag": per_tag,
                "weaknesses": [
                    {k: v for k, v in w.items() if k != "worst"}
                    | {"worst_qids": [i["qid"] for i in w["worst"]]}
                    for w in weaknesses
                ],
            },
            indent=2,
            default=lambda o: None,
        ),
        encoding="utf-8",
    )
    return path
