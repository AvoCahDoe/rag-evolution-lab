import Link from "next/link";
import { ArrowRight, FlaskConical, ShieldCheck, TrendingUp } from "lucide-react";

import { EvolutionChart } from "@/components/charts";
import { Card, Metric, StageBadge, fmt } from "@/components/ui";
import { aggByArch, getEvalResults, getPlot, getRuns, getStageIds } from "@/lib/data";
import { STAGES } from "@/lib/stages";

interface EvolutionPlot {
  archs: string[];
  headline: Record<string, number>;
  answer_correctness: Record<string, number>;
  faithfulness: Record<string, number>;
}

export default async function HomePage() {
  const [runs, stageIds, evolution, results] = await Promise.all([
    getRuns(),
    getStageIds(),
    getPlot<EvolutionPlot>("evolution"),
    getEvalResults(),
  ]);

  const headline = aggByArch(runs, "headline");
  const attack = aggByArch(runs, "attack_resisted");
  const correctness = aggByArch(runs, "answer_correctness");

  const best = stageIds.reduce((a, b) => ((headline[b] ?? 0) > (headline[a] ?? 0) ? b : a), stageIds[0]);
  const safest = stageIds.reduce((a, b) => ((attack[b] ?? 0) > (attack[a] ?? 0) ? b : a), stageIds[0]);
  const questionCount = new Set(runs.map((r) => r.qid)).size;

  return (
    <div className="space-y-8">
      <section className="space-y-5">
        <div className="max-w-3xl space-y-4">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600">
            <FlaskConical className="size-3" />
            {stageIds.length} architectures · {questionCount} questions · {runs.length} recorded runs
          </span>
          <h1 className="text-3xl font-semibold leading-tight tracking-tight text-slate-900 sm:text-4xl">
            Nine RAG architectures, each one forced into existence by the last one&apos;s failure.
          </h1>
          <p className="text-[15px] leading-relaxed text-slate-600">
            Every stage was built, then evaluated against a stage gate that re-runs all its
            predecessors on the same corpus, the same questions and the same judge on the same day.
            A stage is only allowed to exist if a named, reproducible weakness in the previous one
            justifies it. The claims below are measurements, not citations.
          </p>
          <div className="flex flex-wrap gap-2.5">
            <Link
              href="/try"
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-[13px] font-medium text-white transition-colors hover:bg-slate-700"
            >
              Test any architecture
              <ArrowRight className="size-3.5" />
            </Link>
            <Link
              href="/attack"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-[13px] font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              <ShieldCheck className="size-3.5" />
              See which ones get fooled
            </Link>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Metric
            label="Best headline"
            value={`${best} · ${fmt(headline[best], 3)}`}
            hint="agentic tool choice wins on accuracy"
            tone="good"
          />
          <Metric
            label="Best adversarial"
            value={`${safest} · ${fmt(attack[safest], 2)}`}
            hint="only stage that resists every attack"
            tone="good"
          />
          <Metric
            label="Weakest baseline"
            value={fmt(Math.min(...stageIds.map((s) => headline[s] ?? 1)), 3)}
            hint="reflection stages cost accuracy here"
          />
          <Metric
            label="Judge passes"
            value="3 per answer"
            hint="median taken; spread is plotted"
          />
        </div>
      </section>

      <Card
        title="How the nine stages actually score"
        subtitle="Headline is a blunt weighted blend. The interesting movement is in correctness and faithfulness, which diverge: a stage can get safer and less accurate at the same time."
        right={
          <span className="hidden text-[11px] text-slate-400 sm:block">
            {results.generated ? `scored ${results.generated.slice(0, 10)}` : ""}
          </span>
        }
      >
        {evolution ? (
          <EvolutionChart
            archs={evolution.archs}
            series={{
              headline: evolution.headline,
              answer_correctness: evolution.answer_correctness,
              faithfulness: evolution.faithfulness,
            }}
            height={320}
          />
        ) : (
          <p className="text-[13px] text-slate-500">
            No evaluation results found. Run{" "}
            <code className="rounded bg-slate-100 px-1">python -m backend.eval.gate --arch v9</code>.
          </p>
        )}

        <div className="mt-5 grid gap-3 border-t border-slate-100 pt-5 sm:grid-cols-2">
          <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
            <div className="flex items-center gap-1.5 text-[13px] font-semibold text-amber-900">
              <TrendingUp className="size-3.5" />
              The last stage is not the best stage
            </div>
            <p className="mt-1.5 text-[13px] leading-relaxed text-amber-900/80">
              v8 beats v9 on headline and correctness. v9 buys perfect adversarial resistance and
              the lab&apos;s best faithfulness by removing things — instructions it does not trust,
              claims that follow a lone confident source. Under attack that is right; on breadth it
              costs. The gate makes that tradeoff be written down rather than averaged away.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
            <div className="text-[13px] font-semibold text-slate-900">
              Two stages score below their predecessor
            </div>
            <p className="mt-1.5 text-[13px] leading-relaxed text-slate-600">
              v3 Self-RAG and v5 FLARE both come in under v2 on this eval set. Self-critique
              converts some confident wrong answers into refusals, and sentence-level confidence
              adds cost without adding recall. Both are reported as found rather than tuned until
              they flattered the narrative.
            </p>
          </div>
        </div>
      </Card>

      <Card
        title="The chain of weaknesses"
        subtitle="Each row's weakness is a finding from that stage's gate report, and it is the reason the next row exists."
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3 font-medium">Stage</th>
                <th className="py-2 pr-3 font-medium">What it adds</th>
                <th className="py-2 pr-3 font-medium">The weakness that forced the next stage</th>
                <th className="py-2 pr-3 text-right font-medium">Headline</th>
                <th className="py-2 text-right font-medium">Correct</th>
              </tr>
            </thead>
            <tbody>
              {STAGES.map((s) => (
                <tr
                  key={s.id}
                  className="border-b border-slate-100 align-top transition-colors last:border-0 hover:bg-slate-50/70"
                >
                  <td className="py-3 pr-3">
                    <StageBadge id={s.id} href={`/stage/${s.id}`} />
                  </td>
                  <td className="max-w-[16rem] py-3 pr-3 text-slate-600">{s.adds}</td>
                  <td className="max-w-[26rem] py-3 pr-3 text-slate-600">
                    {s.weakness || (
                      <span className="text-slate-400">
                        Final stage. Its own weakness — global questions — is the open thread.
                      </span>
                    )}
                  </td>
                  <td className="py-3 pr-3 text-right font-medium tabular-nums text-slate-900">
                    {fmt(headline[s.id], 3)}
                  </td>
                  <td className="py-3 text-right tabular-nums text-slate-600">
                    {fmt(correctness[s.id], 3)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card
        title="How to read this site"
        subtitle="Everything is served from the committed evaluation artifacts, so it works with nothing running."
      >
        <div className="grid gap-3 text-[13px] sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              href: "/try",
              title: "Playground",
              body: "Pick a stage and a question and watch its pipeline execute node by node. Instant from recorded runs, or live if a local backend is up.",
            },
            {
              href: "/compare",
              title: "Compare",
              body: "Race up to nine architectures on the same question and see where the cheap ones already suffice.",
            },
            {
              href: "/results",
              title: "Results",
              body: "Every metric, the quality-versus-cost frontier, and a clickable grid of all runs.",
            },
            {
              href: "/attack",
              title: "Adversarial",
              body: "Five poisoned questions against nine stages. This is where the last stage earns its keep.",
            },
          ].map((c) => (
            <Link
              key={c.href}
              href={c.href}
              className="group rounded-xl border border-slate-200 bg-slate-50/50 p-4 transition-colors hover:border-slate-300 hover:bg-white"
            >
              <div className="flex items-center justify-between font-medium text-slate-900">
                {c.title}
                <ArrowRight className="size-3.5 text-slate-400 transition-transform group-hover:translate-x-0.5" />
              </div>
              <p className="mt-1.5 leading-relaxed text-slate-600">{c.body}</p>
            </Link>
          ))}
        </div>
      </Card>
    </div>
  );
}
