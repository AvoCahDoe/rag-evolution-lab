import type { Metadata } from "next";

import {
  CostLatencyChart,
  EvolutionChart,
  FailureModeChart,
  JudgeReliabilityChart,
  ParetoChart,
  RadarAll,
  RetrievalCurves,
  TagBars,
} from "@/components/charts";
import { RunGrid } from "@/components/RunGrid";
import { Card, StageBadge, fmt, scoreColor } from "@/components/ui";
import { aggByArch, getEvalResults, getPlot, getRuns, getStageIds } from "@/lib/data";
import { STAGE_BY_ID } from "@/lib/stages";
import { ALL_METRICS, METRIC_LABELS, TAGS } from "@/lib/types";

export const metadata: Metadata = {
  title: "Results · RAG Evolution Lab",
  description:
    "Every metric across nine RAG architectures: quality, cost, retrieval curves, failure modes and judge reliability.",
};

interface RadarPlot {
  metrics: string[];
  values: Record<string, number[]>;
}
interface TagPlot {
  tags: string[];
  values: Record<string, number[]>;
}
interface EvolutionPlot {
  archs: string[];
  headline: Record<string, number>;
  answer_correctness: Record<string, number>;
  faithfulness: Record<string, number>;
}

export default async function ResultsPage() {
  const [
    runs,
    stageIds,
    results,
    radar,
    tagBars,
    evolution,
    costLatency,
    pareto,
    curves,
    failureModes,
    judge,
  ] = await Promise.all([
    getRuns(),
    getStageIds(),
    getEvalResults(),
    getPlot<RadarPlot>("radar_all"),
    getPlot<TagPlot>("tag_bars_headline"),
    getPlot<EvolutionPlot>("evolution"),
    getPlot<{ cost_usd: Record<string, number>; total_ms: Record<string, number> }>("cost_latency"),
    getPlot<{
      points: { arch: string; cost_musd: number; headline: number }[];
      frontier: string[];
    }>("pareto_quality_cost"),
    getPlot<Record<string, { k: number[]; precision: number[]; recall: number[] }>>(
      "retrieval_curves",
    ),
    getPlot<Record<string, Record<string, number>>>("failure_modes"),
    getPlot<{ spread: Record<string, number> }>("judge_reliability"),
  ]);

  const table = ["headline", ...ALL_METRICS].map((m) => ({
    metric: m,
    values: aggByArch(runs, m),
  }));

  const best = Object.fromEntries(
    table.map(({ metric, values }) => [
      metric,
      stageIds.reduce((a, b) => ((values[b] ?? -1) > (values[a] ?? -1) ? b : a), stageIds[0]),
    ]),
  );

  if (!runs.length) {
    return (
      <Card title="No results yet">
        <p className="text-[13px] text-slate-600">
          Run{" "}
          <code className="rounded bg-slate-100 px-1">python -m backend.eval.gate --arch v9</code>{" "}
          to score every stage, then{" "}
          <code className="rounded bg-slate-100 px-1">npm run sync</code> to pull the artifacts in.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <header className="max-w-3xl space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Results</h1>
        <p className="text-[14px] leading-relaxed text-slate-600">
          All {runs.length} runs from one sweep: nine architectures over{" "}
          {new Set(runs.map((r) => r.qid)).size} questions, same corpus, same judge, same day.
          Every figure here is redrawn from the JSON the evaluation wrote, so nothing on this page
          can drift from the committed reports.
        </p>
        {results.generated && (
          <p className="text-[12px] text-slate-400">
            Scored {new Date(results.generated).toISOString().slice(0, 16).replace("T", " ")} UTC
          </p>
        )}
      </header>

      <Card
        title="Every metric, every stage"
        subtitle="Best value per row is highlighted. Note that no single stage owns the whole table."
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3 font-medium">Metric</th>
                {stageIds.map((id) => (
                  <th key={id} className="py-2 pr-2 text-right font-medium">
                    <span className="font-mono">{id}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.map(({ metric, values }) => (
                <tr
                  key={metric}
                  className={
                    metric === "headline"
                      ? "border-b border-slate-200 bg-slate-50/60 font-medium"
                      : "border-b border-slate-100 last:border-0"
                  }
                >
                  <td className="py-2 pr-3 text-slate-700">{METRIC_LABELS[metric] ?? metric}</td>
                  {stageIds.map((id) => {
                    const v = values[id];
                    const isBest = best[metric] === id;
                    return (
                      <td key={id} className="py-2 pr-2 text-right tabular-nums">
                        <span
                          className={
                            isBest
                              ? "rounded px-1.5 py-0.5 text-[12px] font-semibold text-white"
                              : "text-slate-600"
                          }
                          style={isBest ? { background: scoreColor(v) } : {}}
                        >
                          {fmt(v, metric === "attack_resisted" ? 2 : 3)}
                        </span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        {evolution && (
          <Card
            title="Score across the nine stages"
            subtitle="Correctness and faithfulness diverge at v9: it gets safer and less accurate at once."
          >
            <EvolutionChart
              archs={evolution.archs}
              series={{
                headline: evolution.headline,
                answer_correctness: evolution.answer_correctness,
                faithfulness: evolution.faithfulness,
              }}
            />
          </Card>
        )}

        {radar && (
          <Card
            title="Shape of each stage"
            subtitle="Six metrics at once. A stage that is strong everywhere would fill the hexagon."
          >
            <RadarAll metrics={radar.metrics} values={radar.values} archs={stageIds} />
          </Card>
        )}

        {tagBars && (
          <Card
            title="By question type"
            subtitle="Global questions are the standing weakness of every stage, including the last one."
          >
            <TagBars tags={tagBars.tags} values={tagBars.values} archs={stageIds} />
          </Card>
        )}

        {pareto && (
          <Card
            title="Quality against cost"
            subtitle="Outlined points are on the frontier: nothing else is both cheaper and better. The expensive stages have to earn their place here, not just on accuracy."
          >
            <ParetoChart points={pareto.points} frontier={pareto.frontier} />
          </Card>
        )}

        {costLatency && (
          <Card
            title="What each stage costs to run"
            subtitle="Agentic and multi-agent stages pay for their accuracy in tokens and seconds."
          >
            <CostLatencyChart
              cost={costLatency.cost_usd}
              latency={costLatency.total_ms}
              archs={stageIds}
            />
          </Card>
        )}

        {failureModes && (
          <Card
            title="How each stage fails"
            subtitle="Not just how often, but in which way. The mix shifts as the architectures change."
          >
            <FailureModeChart modes={failureModes} archs={stageIds} />
          </Card>
        )}

        {curves && (
          <Card
            title="Retrieval recall as k grows"
            subtitle="How much of the gold evidence is in the top k. This is retrieval quality alone, before the generator gets involved."
          >
            <RetrievalCurves curves={curves} archs={stageIds} metric="recall" />
          </Card>
        )}

        {curves && (
          <Card
            title="Retrieval precision as k grows"
            subtitle="Stages that retrieve aggregate nodes trade precision for coverage by design."
          >
            <RetrievalCurves curves={curves} archs={stageIds} metric="precision" />
          </Card>
        )}
      </div>

      {judge && (
        <Card
          title="Can the judge be trusted?"
          subtitle="Each answer is judged three times and the median taken; this is how much the three passes disagreed. Where the spread approaches the gate's tolerance, differences between stages of that size are noise."
        >
          <JudgeReliabilityChart spread={judge.spread} archs={stageIds} />
        </Card>
      )}

      <Card
        title="Every run"
        subtitle="Nine stages by every question, coloured by headline score. Click a cell to read the answer, the judge's reasoning and what the stage did internally."
      >
        <RunGrid runs={runs} archs={stageIds} />
      </Card>

      <Card title="Per-tag leaders" subtitle="Which architecture you would actually pick, per question type.">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {TAGS.map((tag) => {
            const rows = runs.filter((r) => r.tag === tag);
            const byArch = aggByArch(rows, "headline");
            const winner = stageIds.reduce(
              (a, b) => ((byArch[b] ?? -1) > (byArch[a] ?? -1) ? b : a),
              stageIds[0],
            );
            return (
              <div key={tag} className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-[11px] uppercase tracking-wide text-slate-500">{tag}</div>
                <div className="mt-2 flex items-center justify-between">
                  <StageBadge id={winner} size="sm" href={`/stage/${winner}`} />
                  <span className="text-[15px] font-semibold tabular-nums text-slate-900">
                    {fmt(byArch[winner], 3)}
                  </span>
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
                  {STAGE_BY_ID[winner]?.adds}
                </p>
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}
