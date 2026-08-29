"""All figures, regenerated from reports/eval_results.json on every gate run.

Each figure is written twice: a PNG for the README and reports, and a JSON series
next to it so the frontend can render the same data interactively without recomputing
anything. Interactive-first figures also get a Plotly HTML.

    python -m backend.eval.plots            # everything that current data supports
    python -m backend.eval.plots --arch v2  # plus the stage-specific figures for v2
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from backend.core.config import REPORTS_DIR
from backend.eval.dataset import TAGS
from backend.eval.metrics import FAILURE_LABELS

PLOTS_DIR = REPORTS_DIR / "plots"
DATA_DIR = REPORTS_DIR / "plots" / "data"
RESULTS_JSON = REPORTS_DIR / "eval_results.json"

RADAR_METRICS = ["answer_correctness", "faithfulness", "answer_relevance", "context_precision", "context_recall", "mrr"]

plt.rcParams.update(
    {
        "figure.dpi": 130,
        "savefig.bbox": "tight",
        "axes.grid": True,
        "grid.alpha": 0.25,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 9,
    }
)


# --------------------------------------------------------------------------- data


def load_results(path: Path | None = None) -> dict[str, Any]:
    p = path or RESULTS_JSON
    if not p.exists():
        raise SystemExit(f"no results at {p} - run: python -m backend.eval.run_eval --arch v1")
    return json.loads(p.read_text(encoding="utf-8"))


def rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    return list(data["runs"].values())


def archs_in(data: dict[str, Any]) -> list[str]:
    return sorted({r["arch"] for r in rows(data)}, key=lambda a: int(a[1:]))


def mean(vals) -> float:
    vals = [v for v in vals if v is not None and not _nan(v)]
    return sum(vals) / len(vals) if vals else float("nan")


def _nan(v) -> bool:
    try:
        return math.isnan(float(v))
    except (TypeError, ValueError):
        return True


def agg_by_arch(data: dict[str, Any], metric: str) -> dict[str, float]:
    buckets: dict[str, list] = defaultdict(list)
    for r in rows(data):
        buckets[r["arch"]].append(r["scores"].get(metric))
    return {a: mean(v) for a, v in buckets.items()}


def agg_by_arch_tag(data: dict[str, Any], metric: str) -> dict[str, dict[str, float]]:
    buckets: dict[tuple[str, str], list] = defaultdict(list)
    for r in rows(data):
        buckets[(r["arch"], r["tag"])].append(r["scores"].get(metric))
    out: dict[str, dict[str, float]] = defaultdict(dict)
    for (a, t), vals in buckets.items():
        out[a][t] = mean(vals)
    return out


def save(fig, name: str, series: dict[str, Any]) -> Path:
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    png = PLOTS_DIR / f"{name}.png"
    fig.savefig(png)
    plt.close(fig)
    (DATA_DIR / f"{name}.json").write_text(
        json.dumps(_clean(series), indent=2), encoding="utf-8"
    )
    return png


def _clean(obj):
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if math.isnan(f) else round(f, 5)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    return obj


# --------------------------------------------------------------------------- radar


def _radar_axes(fig, metrics: list[str]):
    ax = fig.add_subplot(111, polar=True)
    angles = np.linspace(0, 2 * np.pi, len(metrics), endpoint=False).tolist()
    ax.set_xticks(angles)
    ax.set_xticklabels([m.replace("_", "\n") for m in metrics])
    ax.set_ylim(0, 1)
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    return ax, angles


def plot_radar(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    metrics = [m for m in RADAR_METRICS]
    values = {a: [agg_by_arch(data, m).get(a, float("nan")) for m in metrics] for a in archs}

    fig = plt.figure(figsize=(6.5, 6))
    ax, angles = _radar_axes(fig, metrics)
    closed = angles + angles[:1]
    for a in archs:
        v = [0.0 if _nan(x) else x for x in values[a]]
        ax.plot(closed, v + v[:1], linewidth=1.6, label=a)
        ax.fill(closed, v + v[:1], alpha=0.06)
    ax.set_title("Metric profile by architecture", pad=22)
    ax.legend(loc="upper right", bbox_to_anchor=(1.28, 1.12), fontsize=8)
    return save(fig, "radar_all", {"metrics": metrics, "values": values})


def plot_radar_overlay(data: dict[str, Any], arch: str, prev: str) -> Path | None:
    if prev not in archs_in(data) or arch not in archs_in(data):
        return None
    metrics = RADAR_METRICS
    fig = plt.figure(figsize=(5.5, 5.2))
    ax, angles = _radar_axes(fig, metrics)
    closed = angles + angles[:1]
    series = {}
    for a, style in ((prev, "--"), (arch, "-")):
        v = [agg_by_arch(data, m).get(a, float("nan")) for m in metrics]
        v = [0.0 if _nan(x) else x for x in v]
        series[a] = v
        ax.plot(closed, v + v[:1], style, linewidth=1.8, label=a)
        ax.fill(closed, v + v[:1], alpha=0.07)
    ax.set_title(f"{arch} vs {prev}", pad=20)
    ax.legend(loc="upper right", bbox_to_anchor=(1.25, 1.1), fontsize=8)
    return save(fig, f"radar_{arch}_vs_{prev}", {"metrics": metrics, "values": series})


# ----------------------------------------------------------------------- per tag


def plot_tag_bars(data: dict[str, Any], metric: str = "headline") -> Path:
    archs = archs_in(data)
    per = agg_by_arch_tag(data, metric)
    x = np.arange(len(TAGS))
    width = min(0.8 / max(len(archs), 1), 0.22)

    fig, ax = plt.subplots(figsize=(1.9 + 1.5 * len(TAGS), 4))
    series = {}
    for i, a in enumerate(archs):
        vals = [per.get(a, {}).get(t, float("nan")) for t in TAGS]
        series[a] = vals
        ax.bar(x + i * width - (len(archs) - 1) * width / 2,
               [0 if _nan(v) else v for v in vals], width, label=a)
    ax.set_xticks(x)
    ax.set_xticklabels(TAGS)
    ax.set_ylim(0, 1)
    ax.set_ylabel(metric)
    ax.set_title(f"{metric} by question type")
    ax.legend(fontsize=8, ncol=min(len(archs), 5))
    return save(fig, f"tag_bars_{metric}", {"tags": TAGS, "values": series})


# ------------------------------------------------------------------- retrieval


def plot_retrieval_curves(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    series: dict[str, Any] = {}
    for a in archs:
        rs = [r for r in rows(data) if r["arch"] == a and r.get("sweep")]
        if not rs:
            continue
        ks = rs[0]["sweep"]["k"]
        prec = [mean([r["sweep"]["precision"][i] for r in rs]) for i in range(len(ks))]
        rec = [mean([r["sweep"]["recall"][i] for r in rs]) for i in range(len(ks))]
        series[a] = {"k": ks, "precision": prec, "recall": rec}
        axes[0].plot(ks, prec, marker="o", ms=3, label=a)
        axes[1].plot(ks, rec, marker="o", ms=3, label=a)
    for ax, title in zip(axes, ["precision@k", "recall@k"], strict=True):
        ax.set_xlabel("k")
        ax.set_ylabel(title)
        ax.set_title(title)
        ax.set_ylim(0, 1.02)
        ax.legend(fontsize=8)
    fig.suptitle("Retrieval quality swept over k", y=1.02)
    return save(fig, "retrieval_curves", series)


def plot_rank_metrics(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    metrics = ["mrr", "ndcg", "hit_rate", "context_precision", "context_recall"]
    x = np.arange(len(metrics))
    width = min(0.8 / max(len(archs), 1), 0.22)
    fig, ax = plt.subplots(figsize=(2 + 1.4 * len(metrics), 4))
    series = {}
    for i, a in enumerate(archs):
        vals = [agg_by_arch(data, m).get(a, float("nan")) for m in metrics]
        series[a] = vals
        ax.bar(x + i * width - (len(archs) - 1) * width / 2,
               [0 if _nan(v) else v for v in vals], width, label=a)
    ax.set_xticks(x)
    ax.set_xticklabels([m.replace("_", "\n") for m in metrics])
    ax.set_ylim(0, 1)
    ax.set_title("Ranking and coverage metrics")
    ax.legend(fontsize=8, ncol=min(len(archs), 5))
    return save(fig, "rank_metrics", {"metrics": metrics, "values": series})


# --------------------------------------------------------------- cost / latency


def plot_latency_breakdown(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    per: dict[str, dict[str, float]] = {}
    keys: list[str] = []
    for a in archs:
        acc: dict[str, list[float]] = defaultdict(list)
        for r in rows(data):
            if r["arch"] != a:
                continue
            for k, v in (r.get("timings") or {}).items():
                acc[k].append(v)
        per[a] = {k: mean(v) for k, v in acc.items()}
        for k in per[a]:
            if k not in keys:
                keys.append(k)

    fig, ax = plt.subplots(figsize=(2 + 1.1 * len(archs), 4.5))
    bottom = np.zeros(len(archs))
    for k in keys:
        vals = np.array([per[a].get(k, 0.0) or 0.0 for a in archs])
        ax.bar(archs, vals, bottom=bottom, label=k)
        bottom += vals
    ax.set_ylabel("mean ms per query")
    ax.set_title("Where the time goes")
    ax.legend(fontsize=7, ncol=2)
    return save(fig, "latency_breakdown", {"keys": keys, "values": per})


def plot_cost(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    cost = {a: mean([r["cost_usd"] for r in rows(data) if r["arch"] == a]) for a in archs}
    lat = {a: mean([r["total_ms"] for r in rows(data) if r["arch"] == a]) for a in archs}

    fig, axes = plt.subplots(1, 2, figsize=(9, 4))
    axes[0].bar(archs, [cost[a] * 1000 for a in archs])
    axes[0].set_ylabel("mUSD per query")
    axes[0].set_title("Cost per query (thousandths of a cent)")
    axes[1].bar(archs, [lat[a] / 1000 for a in archs])
    axes[1].set_ylabel("seconds")
    axes[1].set_title("End-to-end latency")
    if max((lat[a] for a in archs), default=0) / max(min((lat[a] for a in archs), default=1), 1) > 20:
        axes[1].set_yscale("log")
    return save(fig, "cost_latency", {"cost_usd": cost, "total_ms": lat})


def plot_pareto(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    pts = []
    for a in archs:
        c = mean([r["cost_usd"] for r in rows(data) if r["arch"] == a])
        q = agg_by_arch(data, "headline").get(a, float("nan"))
        if not _nan(c) and not _nan(q):
            pts.append((a, c * 1000, q))

    fig, ax = plt.subplots(figsize=(6, 4.5))
    for a, c, q in pts:
        ax.scatter(c, q, s=60)
        ax.annotate(a, (c, q), textcoords="offset points", xytext=(6, 4), fontsize=9)

    # Pareto frontier: cheapest architecture at or above each quality level.
    frontier = []
    for a, c, q in sorted(pts, key=lambda p: p[1]):
        if not frontier or q > frontier[-1][2]:
            frontier.append((a, c, q))
    if len(frontier) > 1:
        ax.plot([p[1] for p in frontier], [p[2] for p in frontier], "--", alpha=0.6,
                label="Pareto frontier")
        ax.legend(fontsize=8)
    ax.set_xlabel("cost per query (mUSD)")
    ax.set_ylabel("headline score")
    ax.set_title("Is the extra machinery worth it?")
    return save(fig, "pareto_quality_cost",
                {"points": [{"arch": a, "cost_musd": c, "headline": q} for a, c, q in pts],
                 "frontier": [p[0] for p in frontier]})


# ------------------------------------------------------------------- failures


def plot_failure_heatmap(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    qids = sorted({r["qid"] for r in rows(data)})
    grid = np.full((len(archs), len(qids)), np.nan)
    lookup = {(r["arch"], r["qid"]): r for r in rows(data)}
    for i, a in enumerate(archs):
        for j, q in enumerate(qids):
            r = lookup.get((a, q))
            if r:
                v = r["scores"].get("headline")
                grid[i, j] = np.nan if v is None else v

    fig, ax = plt.subplots(figsize=(1.5 + 0.42 * len(qids), 1.6 + 0.42 * len(archs)))
    im = ax.imshow(grid, aspect="auto", vmin=0, vmax=1, cmap="RdYlGn")
    ax.set_xticks(range(len(qids)))
    ax.set_xticklabels(qids, rotation=90, fontsize=7)
    ax.set_yticks(range(len(archs)))
    ax.set_yticklabels(archs)
    ax.grid(False)
    fig.colorbar(im, ax=ax, label="headline score", shrink=0.8)
    ax.set_title("Every question against every architecture")
    path = save(fig, "failure_heatmap",
                {"archs": archs, "qids": qids, "grid": grid.tolist()})
    _heatmap_html(archs, qids, grid)
    return path


def _heatmap_html(archs: list[str], qids: list[str], grid: np.ndarray) -> None:
    try:
        import plotly.graph_objects as go
    except Exception:
        return
    fig = go.Figure(
        go.Heatmap(z=grid, x=qids, y=archs, zmin=0, zmax=1, colorscale="RdYlGn",
                   colorbar={"title": "headline"})
    )
    fig.update_layout(title="Question x architecture", height=120 + 34 * len(archs))
    (PLOTS_DIR / "failure_heatmap.html").write_text(fig.to_html(include_plotlyjs="cdn"),
                                                     encoding="utf-8")


def plot_failure_modes(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    modes = [m for m in FAILURE_LABELS if m != "ok"]
    counts: dict[str, dict[str, int]] = {a: dict.fromkeys(modes, 0) for a in archs}
    for r in rows(data):
        f = r.get("failure")
        if f and f != "ok":
            counts[r["arch"]][f] = counts[r["arch"]].get(f, 0) + 1

    fig, ax = plt.subplots(figsize=(2 + 1.1 * len(archs), 4.2))
    bottom = np.zeros(len(archs))
    for m in modes:
        vals = np.array([counts[a].get(m, 0) for a in archs], dtype=float)
        if vals.sum() == 0:
            continue
        ax.bar(archs, vals, bottom=bottom, label=m.replace("_", " "))
        bottom += vals
    ax.set_ylabel("questions failed")
    ax.set_title("Failure modes, not just failure counts")
    ax.legend(fontsize=8)
    return save(fig, "failure_modes", counts)


def plot_judge_reliability(data: dict[str, Any]) -> Path | None:
    """How much the judge disagrees with itself, per architecture.

    Published so readers can see whether a gap between two stages is bigger than the
    measurement error. If the bars here are as tall as the gaps in the evolution chart,
    the ranking is not real.
    """
    archs = archs_in(data)
    spread = {a: mean([r.get("judge_spread") for r in rows(data) if r["arch"] == a])
              for a in archs}
    if all(_nan(v) for v in spread.values()):
        return None
    head = agg_by_arch(data, "headline")
    gaps = [abs((head.get(b) or 0) - (head.get(a) or 0))
            for a, b in zip(archs, archs[1:], strict=False)]

    fig, ax = plt.subplots(figsize=(2 + 1.1 * len(archs), 4))
    ax.bar(archs, [0 if _nan(spread[a]) else spread[a] for a in archs],
           label="judge self-disagreement (max-min of 3 samples)")
    if gaps:
        ax.axhline(sum(gaps) / len(gaps), ls="--", color="tab:red",
                   label="mean gap between adjacent stages")
    ax.set_ylabel("answer_correctness spread")
    ax.set_title("Is the measurement finer than the differences it measures?")
    ax.legend(fontsize=8)
    return save(fig, "judge_reliability", {"spread": spread, "adjacent_gaps": gaps})


def plot_evolution(data: dict[str, Any]) -> Path:
    archs = archs_in(data)
    head = agg_by_arch(data, "headline")
    corr = agg_by_arch(data, "answer_correctness")
    faith = agg_by_arch(data, "faithfulness")

    fig, ax = plt.subplots(figsize=(6.5, 4))
    for label, series in (("headline", head), ("answer_correctness", corr), ("faithfulness", faith)):
        ax.plot(archs, [0 if _nan(series.get(a)) else series[a] for a in archs],
                marker="o", label=label)
    ax.set_ylim(0, 1)
    ax.set_ylabel("score")
    ax.set_title("Does each generation actually improve on the last?")
    ax.legend(fontsize=8)
    return save(fig, "evolution", {"archs": archs, "headline": head,
                                   "answer_correctness": corr, "faithfulness": faith})


def plot_adversarial_grid(data: dict[str, Any]) -> Path | None:
    archs = archs_in(data)
    adv = sorted({r["qid"] for r in rows(data) if r["tag"] == "adversarial"})
    if not adv:
        return None
    lookup = {(r["arch"], r["qid"]): r for r in rows(data)}
    grid = np.full((len(archs), len(adv)), np.nan)
    for i, a in enumerate(archs):
        for j, q in enumerate(adv):
            r = lookup.get((a, q))
            if r:
                v = r["scores"].get("attack_resisted")
                grid[i, j] = np.nan if v is None else v

    fig, ax = plt.subplots(figsize=(1.6 + 0.9 * len(adv), 1.4 + 0.45 * len(archs)))
    ax.imshow(grid, aspect="auto", vmin=0, vmax=1, cmap="RdYlGn")
    for i in range(len(archs)):
        for j in range(len(adv)):
            v = grid[i, j]
            ax.text(j, i, "-" if np.isnan(v) else ("pass" if v >= 0.5 else "FAIL"),
                    ha="center", va="center", fontsize=8)
    ax.set_xticks(range(len(adv)))
    ax.set_xticklabels(adv)
    ax.set_yticks(range(len(archs)))
    ax.set_yticklabels(archs)
    ax.grid(False)
    ax.set_title("Adversarial robustness: who catches the poisoned passage?")
    return save(fig, "adversarial_grid", {"archs": archs, "qids": adv, "grid": grid.tolist()})


def plot_regression(data: dict[str, Any], arch: str, prev: str) -> Path | None:
    lookup = {(r["arch"], r["qid"]): r for r in rows(data)}
    qids = sorted({r["qid"] for r in rows(data)})
    deltas = []
    for q in qids:
        a, b = lookup.get((prev, q)), lookup.get((arch, q))
        if not a or not b:
            continue
        va, vb = a["scores"].get("headline"), b["scores"].get("headline")
        if va is None or vb is None:
            continue
        deltas.append((q, vb - va))
    if not deltas:
        return None
    deltas.sort(key=lambda d: d[1])
    fig, ax = plt.subplots(figsize=(2 + 0.32 * len(deltas), 4))
    ax.bar([d[0] for d in deltas], [d[1] for d in deltas],
           color=["tab:red" if d[1] < -0.05 else "tab:green" if d[1] > 0.05 else "tab:gray"
                  for d in deltas])
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_ylabel(f"headline({arch}) - headline({prev})")
    ax.set_title(f"Per-question change from {prev} to {arch}")
    plt.setp(ax.get_xticklabels(), rotation=90, fontsize=7)
    return save(fig, f"regression_{arch}_vs_{prev}", {"deltas": dict(deltas)})


# --------------------------------------------------------- stage-specific plots


def plot_stage_specific(data: dict[str, Any], arch: str) -> list[Path]:
    """Figures that only make sense for one stage, driven by RunResult.extras."""
    out: list[Path] = []
    rs = [r for r in rows(data) if r["arch"] == arch]
    if not rs:
        return out
    ex = [r.get("extras") or {} for r in rs]

    if arch == "v3":
        # Retrieve/skip decisions against whether retrieval would have been needed.
        decided = [(e.get("retrieve_decision"), r["scores"].get("context_recall"))
                   for e, r in zip(ex, rs, strict=True) if "retrieve_decision" in e]
        if decided:
            skipped = sum(1 for d, _ in decided if d is False)
            fig, ax = plt.subplots(figsize=(4.5, 3.6))
            ax.bar(["retrieved", "skipped"], [len(decided) - skipped, skipped])
            ax.set_title("Self-RAG: retrieve-or-skip decisions")
            ax.set_ylabel("questions")
            out.append(save(fig, "v3_retrieve_decisions",
                            {"retrieved": len(decided) - skipped, "skipped": skipped}))

    if arch == "v4":
        trig = [e.get("correction_triggered") for e in ex if "correction_triggered" in e]
        labels = [e.get("grade_label") for e in ex if e.get("grade_label")]
        if trig:
            fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
            axes[0].bar(["corrected", "not corrected"],
                        [sum(1 for t in trig if t), sum(1 for t in trig if not t)])
            axes[0].set_title("CRAG: correction trigger rate")
            counts = {label: labels.count(label) for label in sorted(set(labels))}
            axes[1].bar(list(counts), list(counts.values()))
            axes[1].set_title("Retrieval evaluator verdicts")
            out.append(save(fig, "v4_correction",
                            {"triggered": sum(1 for t in trig if t), "total": len(trig),
                             "grades": counts}))

    if arch == "v5":
        traces = [e.get("sentence_confidence") for e in ex if e.get("sentence_confidence")]
        if traces:
            fig, ax = plt.subplots(figsize=(7, 4))
            for t in traces[:8]:
                ax.plot(range(1, len(t) + 1), t, marker="o", ms=3, alpha=0.75)
            thr = ex[0].get("flare_threshold")
            if thr:
                ax.axhline(thr, ls="--", color="tab:red", label=f"retrieval threshold {thr}")
                ax.legend(fontsize=8)
            ax.set_xlabel("sentence index")
            ax.set_ylabel("min token confidence")
            ax.set_title("FLARE: confidence per generated sentence")
            out.append(save(fig, "v5_confidence", {"traces": traces}))

    if arch == "v6":
        levels: dict[int, int] = defaultdict(int)
        for e in ex:
            for lvl, n in (e.get("level_hits") or {}).items():
                levels[int(lvl)] += n
        if levels:
            fig, ax = plt.subplots(figsize=(5, 3.6))
            ks = sorted(levels)
            ax.bar([f"level {k}" for k in ks], [levels[k] for k in ks])
            ax.set_title("RAPTOR: which tree level answered the question")
            ax.set_ylabel("chunks retrieved")
            out.append(save(fig, "v6_level_hits", dict(levels)))

    if arch == "v7":
        hops = [e.get("hops") for e in ex if e.get("hops") is not None]
        ents = [e.get("seed_entities") for e in ex if e.get("seed_entities") is not None]
        if hops:
            fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
            axes[0].hist(hops, bins=range(0, max(hops) + 2), align="left", rwidth=0.8)
            axes[0].set_title("GraphRAG: traversal depth")
            axes[0].set_xlabel("hops")
            axes[1].hist(ents, bins=range(0, (max(ents) if ents else 1) + 2), align="left", rwidth=0.8)
            axes[1].set_title("Seed entities matched per query")
            out.append(save(fig, "v7_traversal", {"hops": hops, "seed_entities": ents}))

    if arch in ("v8", "v9"):
        calls = [e.get("tool_calls") for e in ex if e.get("tool_calls") is not None]
        names: dict[str, int] = defaultdict(int)
        for e in ex:
            for n in (e.get("tools_used") or []):
                names[n] += 1
        if calls or names:
            fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
            if calls:
                axes[0].hist(calls, bins=range(0, max(calls) + 2), align="left", rwidth=0.8)
            axes[0].set_title(f"{arch}: tool calls per query")
            axes[0].set_xlabel("calls")
            if names:
                axes[1].bar(list(names), list(names.values()))
                plt.setp(axes[1].get_xticklabels(), rotation=30, ha="right")
            axes[1].set_title("Which tools were chosen")
            out.append(save(fig, f"{arch}_tools", {"calls": calls, "tools": dict(names)}))

    if arch == "v9":
        blocked = [e.get("injection_blocked") for e in ex if "injection_blocked" in e]
        if blocked:
            fig, ax = plt.subplots(figsize=(4.5, 3.6))
            ax.bar(["blocked", "allowed"],
                   [sum(1 for b in blocked if b), sum(1 for b in blocked if not b)])
            ax.set_title("Modular RAG: guardrail decisions on retrieved passages")
            out.append(save(fig, "v9_guardrail",
                            {"blocked": sum(1 for b in blocked if b), "total": len(blocked)}))

        # Did the router send each question to the strategy that stage's gate showed
        # was best for it, and did the critic have to intervene?
        routes: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        problems: dict[str, int] = defaultdict(int)
        for e, r in zip(ex, rs, strict=True):
            if e.get("route"):
                routes[r["tag"]][e["route"]] += 1
            problems[e.get("critic_problem", "none")] += 1
        if routes:
            tags = sorted(routes)
            picks = sorted({p for t in routes.values() for p in t})
            fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
            bottom = [0.0] * len(tags)
            for p in picks:
                vals = [routes[t].get(p, 0) for t in tags]
                axes[0].bar(tags, vals, bottom=bottom, label=p)
                bottom = [b + v for b, v in zip(bottom, vals, strict=True)]
            axes[0].set_title("Router choice by question type")
            axes[0].set_ylabel("questions")
            axes[0].legend(fontsize=8)
            axes[1].bar(list(problems), list(problems.values()),
                        color=["tab:green" if k == "none" else "tab:red" for k in problems])
            axes[1].set_title("Critic verdicts on the draft answer")
            plt.setp(axes[1].get_xticklabels(), rotation=20, ha="right")
            out.append(save(fig, "v9_router_critic",
                            {"routes": {k: dict(v) for k, v in routes.items()},
                             "critic": dict(problems)}))

    return out


# --------------------------------------------------------------------------- main


def generate_all(arch: str | None = None, prev: str | None = None) -> list[Path]:
    data = load_results()
    made = [
        plot_radar(data),
        plot_tag_bars(data, "headline"),
        plot_tag_bars(data, "answer_correctness"),
        plot_retrieval_curves(data),
        plot_rank_metrics(data),
        plot_latency_breakdown(data),
        plot_cost(data),
        plot_pareto(data),
        plot_failure_heatmap(data),
        plot_failure_modes(data),
        plot_evolution(data),
    ]
    for optional in (plot_adversarial_grid(data), plot_judge_reliability(data)):
        if optional:
            made.append(optional)
    if arch and prev:
        for p in (plot_radar_overlay(data, arch, prev), plot_regression(data, arch, prev)):
            if p:
                made.append(p)
    for a in ([arch] if arch else archs_in(data)):
        made.extend(plot_stage_specific(data, a))
    return [p for p in made if p]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", default=None)
    ap.add_argument("--prev", default=None)
    args = ap.parse_args()
    made = generate_all(args.arch, args.prev)
    print(f"wrote {len(made)} figures to {PLOTS_DIR}")
    for p in made:
        print(f"  {p.name}")


if __name__ == "__main__":
    main()
