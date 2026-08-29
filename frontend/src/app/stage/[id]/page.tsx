import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowRight, ExternalLink } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { RadarAll } from "@/components/charts";
import { PipelineGraph, KindLegend } from "@/components/PipelineGraph";
import { StageFigures, type StagePlots } from "@/components/StageFigures";
import { Card, Metric, StageBadge, TagBadge, fmt, scoreColor } from "@/components/ui";
import {
  aggByArch,
  getArchitecture,
  getDiagram,
  getPlot,
  getReport,
  getRuns,
  getStageIds,
} from "@/lib/data";
import { STAGE_BY_ID, STAGE_ORDER } from "@/lib/stages";
import { ALL_METRICS, TAGS, type Tag } from "@/lib/types";

export function generateStaticParams() {
  return STAGE_ORDER.map((id) => ({ id }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const meta = STAGE_BY_ID[id];
  return {
    title: meta ? `${id} ${meta.full} · RAG Evolution Lab` : "Stage · RAG Evolution Lab",
    description: meta?.adds,
  };
}

interface RadarPlot {
  metrics: string[];
  values: Record<string, number[]>;
}

export default async function StagePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const meta = STAGE_BY_ID[id];
  const spec = await getArchitecture(id);
  if (!meta || !spec) notFound();

  const [runs, stageIds, report, diagram, radar] = await Promise.all([
    getRuns(),
    getStageIds(),
    getReport(id),
    getDiagram(id),
    getPlot<RadarPlot>("radar_all"),
  ]);

  // Each stage-specific figure is a separate file; only this stage's are fetched.
  const plotNames = [
    "v3_retrieve_decisions",
    "v4_correction",
    "v5_confidence",
    "v6_level_hits",
    "v7_traversal",
    "v8_tools",
    "v9_guardrail",
    "v9_router_critic",
  ].filter((n) => n.startsWith(id));
  const plotEntries = await Promise.all(
    plotNames.map(async (n) => [n, await getPlot(n)] as const),
  );
  const plots = Object.fromEntries(plotEntries.filter(([, v]) => v)) as StagePlots;

  const idx = stageIds.indexOf(id);
  const prev = idx > 0 ? stageIds[idx - 1] : null;
  const next = idx >= 0 && idx < stageIds.length - 1 ? stageIds[idx + 1] : null;

  const mine = runs.filter((r) => r.arch === id);
  const headline = aggByArch(runs, "headline");
  const metrics = Object.fromEntries(
    ["headline", ...ALL_METRICS].map((m) => [m, aggByArch(runs, m)]),
  );

  const perTag = TAGS.map((tag) => {
    const rows = mine.filter((r) => r.tag === tag);
    const vals = rows
      .map((r) => r.scores?.headline)
      .filter((v): v is number => typeof v === "number");
    return { tag, value: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : NaN };
  });

  // Questions where this stage did worse than its predecessor, which is what the gate
  // reports as a regression rather than letting the average hide it.
  const regressions = prev
    ? mine
        .map((r) => {
          const before = runs.find((x) => x.arch === prev && x.qid === r.qid);
          const now = r.scores?.headline;
          const then = before?.scores?.headline;
          if (typeof now !== "number" || typeof then !== "number") return null;
          return { qid: r.qid, tag: r.tag, question: r.question, delta: now - then, now, then };
        })
        .filter((x): x is NonNullable<typeof x> => x !== null && x.delta < -0.05)
        .sort((a, b) => a.delta - b.delta)
    : [];

  const worst = [...mine]
    .filter((r) => r.failure !== "ok")
    .sort((a, b) => (a.scores?.headline ?? 1) - (b.scores?.headline ?? 1))
    .slice(0, 5);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-[13px] text-slate-500 hover:text-slate-900"
        >
          <ArrowLeft className="size-3.5" />
          All stages
        </Link>
        <div className="flex items-center gap-2">
          {prev && <StageBadge id={prev} size="sm" href={`/stage/${prev}`} />}
          {next && <StageBadge id={next} size="sm" href={`/stage/${next}`} />}
        </div>
      </div>

      <header className="max-w-3xl space-y-3">
        <StageBadge id={id} />
        <h1 className="text-3xl font-semibold tracking-tight text-slate-900">{meta.full}</h1>
        <p className="text-[15px] leading-relaxed text-slate-600">{spec.tagline}</p>
        <p className="text-[13px] leading-relaxed text-slate-500">
          <span className="font-medium text-slate-700">Adds:</span> {meta.adds}
        </p>
      </header>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="Headline" value={fmt(headline[id], 3)} />
        <Metric label="Correctness" value={fmt(metrics.answer_correctness?.[id], 3)} />
        <Metric label="Faithfulness" value={fmt(metrics.faithfulness?.[id], 3)} />
        <Metric
          label="Attack resisted"
          value={fmt(metrics.attack_resisted?.[id], 2)}
          tone={
            (metrics.attack_resisted?.[id] ?? 0) >= 0.9
              ? "good"
              : (metrics.attack_resisted?.[id] ?? 1) <= 0.5
                ? "bad"
                : "default"
          }
        />
      </div>

      {meta.weakness && (
        <Card className="border-amber-200 bg-amber-50/60">
          <div className="text-[11px] font-medium uppercase tracking-wide text-amber-800">
            The weakness that forced {next ?? "the next stage"}
          </div>
          <p className="mt-1.5 text-[14px] leading-relaxed text-amber-900">{meta.weakness}</p>
          {next && (
            <Link
              href={`/stage/${next}`}
              className="mt-2.5 inline-flex items-center gap-1.5 text-[13px] font-medium text-amber-900 hover:underline"
            >
              How {next} answers it
              <ArrowRight className="size-3.5" />
            </Link>
          )}
        </Card>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card
          title="Pipeline"
          subtitle="Laid out from this stage's declared graph_spec. Run it in the playground to watch it execute."
        >
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50/40">
            <PipelineGraph spec={spec} steps={[]} height={380} />
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <KindLegend />
            <Link
              href={`/try?arch=${id}`}
              className="text-[12px] font-medium text-slate-700 hover:underline"
            >
              Open in playground →
            </Link>
          </div>
        </Card>

        <Card
          title="Where it wins and loses"
          subtitle="Headline score by question type. The shape of this is the whole argument for the next stage."
        >
          <div className="space-y-3">
            {perTag.map((t) => (
              <div key={t.tag}>
                <div className="mb-1.5 flex items-center justify-between">
                  <TagBadge tag={t.tag as Tag} />
                  <span className="text-[13px] font-semibold tabular-nums text-slate-800">
                    {fmt(t.value, 3)}
                  </span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${Math.max(0, Math.min(1, t.value || 0)) * 100}%`,
                      background: scoreColor(t.value),
                    }}
                  />
                </div>
              </div>
            ))}
          </div>

          {radar && prev && (
            <div className="mt-5 border-t border-slate-100 pt-4">
              <div className="mb-2 text-[12px] font-medium text-slate-700">
                Against {prev}, across every metric
              </div>
              <RadarAll
                metrics={radar.metrics}
                values={radar.values}
                archs={[prev, id]}
                height={280}
              />
            </div>
          )}
        </Card>
      </div>

      {Object.keys(plots).length > 0 && <StageFigures arch={id} plots={plots} />}

      {diagram && (
        <Card
          title="Reference diagram"
          subtitle="The hand-laid version used in the documentation. Its boxes and arrows are read from the same graph_spec as the pipeline above; indigo boxes, where present, are structures built offline at ingestion rather than steps in the query path."
        >
          <div
            className="flex justify-center overflow-x-auto [&_svg]:h-auto [&_svg]:max-w-full"
            dangerouslySetInnerHTML={{ __html: diagram }}
          />
        </Card>
      )}

      {regressions.length > 0 && (
        <Card
          title={`Questions where ${id} did worse than ${prev}`}
          subtitle="Later is not uniformly better. The gate lists these per stage instead of letting the mean absorb them."
        >
          <div className="space-y-2">
            {regressions.map((r) => (
              <div
                key={r.qid}
                className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-3"
              >
                <span className="shrink-0 rounded-md bg-rose-50 px-2 py-1 text-[11px] font-semibold tabular-nums text-rose-700 ring-1 ring-rose-200">
                  {r.delta.toFixed(2)}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <code className="text-[11px] text-slate-400">{r.qid}</code>
                    <TagBadge tag={r.tag} />
                  </div>
                  <p className="mt-1 text-[13px] leading-snug text-slate-700">{r.question}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    {prev} scored {fmt(r.then, 2)}, {id} scored {fmt(r.now, 2)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {worst.length > 0 && (
        <Card
          title="Worst failures"
          subtitle="The judge's own words on the questions this stage handled worst."
        >
          <div className="space-y-2">
            {worst.map((r) => (
              <div key={r.qid} className="rounded-xl border border-slate-200 bg-white p-3.5">
                <div className="flex items-center gap-2">
                  <code className="text-[11px] text-slate-400">{r.qid}</code>
                  <TagBadge tag={r.tag} />
                  <span className="ml-auto text-[12px] font-semibold tabular-nums text-slate-700">
                    {fmt(r.scores?.headline, 3)}
                  </span>
                </div>
                <p className="mt-1.5 text-[13px] font-medium leading-snug text-slate-800">
                  {r.question}
                </p>
                {r.judge_reason && (
                  <p className="mt-1.5 text-[12px] leading-relaxed text-slate-500">
                    {r.judge_reason}
                  </p>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {report && (
        <Card
          title="Stage gate report"
          subtitle="Written by backend/eval/report.py when this stage passed its gate."
          right={
            <span className="hidden items-center gap-1 text-[11px] text-slate-400 sm:flex">
              reports/{id}/report.md
              <ExternalLink className="size-3" />
            </span>
          }
        >
          <div className="prose-report max-w-none">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{report}</ReactMarkdown>
          </div>
        </Card>
      )}

      <div className="flex items-center justify-between gap-3 border-t border-slate-200 pt-5">
        {prev ? (
          <Link
            href={`/stage/${prev}`}
            className="inline-flex items-center gap-1.5 text-[13px] text-slate-600 hover:text-slate-900"
          >
            <ArrowLeft className="size-3.5" />
            {prev} {STAGE_BY_ID[prev]?.short}
          </Link>
        ) : (
          <span />
        )}
        {next && (
          <Link
            href={`/stage/${next}`}
            className="inline-flex items-center gap-1.5 text-[13px] text-slate-600 hover:text-slate-900"
          >
            {next} {STAGE_BY_ID[next]?.short}
            <ArrowRight className="size-3.5" />
          </Link>
        )}
      </div>
    </div>
  );
}
