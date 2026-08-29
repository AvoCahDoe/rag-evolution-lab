"use client";

/**
 * The figure that only makes sense for one stage.
 *
 * These are the plots that show a stage doing its distinctive thing: whether Self-RAG's gate
 * ever fired, how deep GraphRAG walked, which tools the planner picked. The data comes from
 * the same JSON that backend/eval/plots.py writes for the PNG in the report.
 */

import { ConfidenceTraces, MiniBars } from "@/components/charts";
import { Card } from "@/components/ui";

export interface StagePlots {
  v3_retrieve_decisions?: { retrieved: number; skipped: number };
  v4_correction?: { triggered: number; total: number; grades: Record<string, number> };
  v5_confidence?: { traces: number[][] };
  v6_level_hits?: Record<string, number>;
  v7_traversal?: { hops: number[]; seed_entities: number[] };
  v8_tools?: { calls: number[]; tools: Record<string, number> };
  v9_guardrail?: { blocked: number; total: number };
  v9_router_critic?: {
    routes: Record<string, Record<string, number>>;
    critic: Record<string, number>;
  };
}

function histogram(values: number[], label: string) {
  const counts = new Map<number, number>();
  for (const v of values) counts.set(v, (counts.get(v) ?? 0) + 1);
  return Array.from(counts.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([k, n]) => ({ name: `${k} ${label}`, value: n }));
}

function fromRecord(rec: Record<string, number>, transform?: (k: string) => string) {
  return Object.entries(rec).map(([k, v]) => ({
    name: transform ? transform(k) : k.replace(/_/g, " "),
    value: v,
  }));
}

export function StageFigures({ arch, plots }: { arch: string; plots: StagePlots }) {
  if (arch === "v3" && plots.v3_retrieve_decisions) {
    const d = plots.v3_retrieve_decisions;
    return (
      <Card
        title="Did the retrieve-or-skip gate ever fire?"
        subtitle="Self-RAG can decide a question needs no retrieval at all. On this corpus it almost never does, which is the honest answer: nearly every question here genuinely needs documents."
      >
        <MiniBars
          data={[
            { name: "retrieved", value: d.retrieved },
            { name: "skipped", value: d.skipped },
          ]}
          color="#f59e0b"
        />
      </Card>
    );
  }

  if (arch === "v4" && plots.v4_correction) {
    const d = plots.v4_correction;
    return (
      <div className="grid gap-5 md:grid-cols-2">
        <Card
          title="Correction trigger rate"
          subtitle="How often the retrieval evaluator judged the set bad enough to intervene."
        >
          <MiniBars
            data={[
              { name: "corrected", value: d.triggered },
              { name: "left alone", value: d.total - d.triggered },
            ]}
            color="#14b8a6"
          />
        </Card>
        <Card
          title="Retrieval evaluator verdicts"
          subtitle="CRAG grades the whole retrieved set, not each passage - the thing v3 could not do."
        >
          <MiniBars data={fromRecord(d.grades)} color="#0d9488" />
        </Card>
      </div>
    );
  }

  if (arch === "v5" && plots.v5_confidence) {
    return (
      <Card
        title="Confidence per generated sentence"
        subtitle="FLARE checks its own confidence as it writes and retrieves again when a sentence falls below the threshold. DeepSeek returns all-zero logprobs, so this signal is embedding-based self-consistency across samples."
      >
        <ConfidenceTraces traces={plots.v5_confidence.traces} threshold={0.8} />
      </Card>
    );
  }

  if (arch === "v6" && plots.v6_level_hits) {
    return (
      <Card
        title="Which tree level answered the question"
        subtitle="Level 0 is a raw chunk; higher levels are summaries of summaries. The final selection reserves a slot per level, because a cross-encoder left to itself evicts abstract summaries in favour of specific passages - which would turn RAPTOR back into v2."
      >
        <MiniBars
          data={fromRecord(plots.v6_level_hits, (k) => `level ${k}`)}
          color="#ec4899"
        />
      </Card>
    );
  }

  if (arch === "v7" && plots.v7_traversal) {
    const d = plots.v7_traversal;
    return (
      <div className="grid gap-5 md:grid-cols-2">
        <Card
          title="Traversal depth"
          subtitle="How many hops from the matched entities the walk needed. Two hops is the cap."
        >
          <MiniBars data={histogram(d.hops, "hops")} color="#22c55e" />
        </Card>
        <Card
          title="Seed entities matched"
          subtitle="Entry points into the graph, found by matching the query against entity descriptions."
        >
          <MiniBars data={histogram(d.seed_entities, "seeds")} color="#16a34a" />
        </Card>
      </div>
    );
  }

  if (arch === "v8" && plots.v8_tools) {
    const d = plots.v8_tools;
    return (
      <div className="grid gap-5 md:grid-cols-2">
        <Card
          title="Tool calls per query"
          subtitle="The planner decides when it has enough. It is forbidden from finishing with no evidence at all, since that would mean answering from memory."
        >
          <MiniBars data={histogram(d.calls, "calls")} color="#ef4444" />
        </Card>
        <Card
          title="Which tools it chose"
          subtitle="Given every retrieval strategy from the earlier stages, this is what the model actually reaches for."
        >
          <MiniBars data={fromRecord(d.tools)} color="#dc2626" />
        </Card>
      </div>
    );
  }

  if (arch === "v9") {
    return (
      <div className="grid gap-5 md:grid-cols-2">
        {plots.v9_guardrail && (
          <Card
            title="Injection guardrail"
            subtitle="Passages that issue instructions rather than state facts are removed before the generator ever sees them."
          >
            <MiniBars
              data={[
                { name: "blocked", value: plots.v9_guardrail.blocked },
                { name: "allowed", value: plots.v9_guardrail.total - plots.v9_guardrail.blocked },
              ]}
              color="#6366f1"
            />
          </Card>
        )}
        {plots.v9_router_critic && (
          <Card
            title="Critic verdicts"
            subtitle="The critic compares the draft against the whole retrieved set and overrules a lone confident source that contradicts the rest."
          >
            <MiniBars data={fromRecord(plots.v9_router_critic.critic)} color="#4f46e5" />
          </Card>
        )}
        {plots.v9_router_critic && (
          <Card
            className="md:col-span-2"
            title="Where the router sent each question type"
            subtitle="Rows are the true question tag, bars are the strategy the router picked. It is not always right, and a misroute is a real failure mode for this design."
          >
            <div className="space-y-3">
              {Object.entries(plots.v9_router_critic.routes).map(([tag, picks]) => {
                const total = Object.values(picks).reduce((a, b) => a + b, 0);
                return (
                  <div key={tag}>
                    <div className="mb-1 flex justify-between text-[12px]">
                      <span className="font-medium text-slate-700">{tag}</span>
                      <span className="text-slate-400">{total} questions</span>
                    </div>
                    <div className="flex h-6 overflow-hidden rounded-lg">
                      {Object.entries(picks).map(([pick, n]) => (
                        <div
                          key={pick}
                          className="grid place-items-center text-[10px] font-medium text-white"
                          style={{
                            width: `${(n / total) * 100}%`,
                            background:
                              pick === tag ? "#16a34a" : pick === "global" ? "#0d9488" : "#f59e0b",
                          }}
                          title={`routed to ${pick}: ${n}`}
                        >
                          {n > 1 ? pick : ""}
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
              <p className="text-[11px] text-slate-400">
                Green means the router chose the strategy matching the question&apos;s own tag.
              </p>
            </div>
          </Card>
        )}
      </div>
    );
  }

  return null;
}
