"use client";

/**
 * Presentational pieces shared by the playground and compare pages.
 *
 * A recorded run and a live run carry different amounts of detail: the cached snapshot has
 * judge scores but no Step stream, and a fresh live run has the full stream but no scores
 * until someone re-runs the eval. These components take whichever fields exist.
 */

import { useState } from "react";
import clsx from "clsx";
import { AlertTriangle, ChevronDown, Quote, ShieldAlert, Sparkles } from "lucide-react";

import { Bar, Metric, fmt, scoreColor } from "@/components/ui";
import { FAILURE_LABELS, METRIC_LABELS, type CachedRun, type FailureMode, type RunResult, type Step } from "@/lib/types";

export function AnswerPanel({
  answer,
  streaming,
  error,
}: {
  answer: string;
  streaming?: boolean;
  error?: string | null;
}) {
  if (error) {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-[13px] text-rose-800">
        <AlertTriangle className="mt-0.5 size-4 shrink-0" />
        <div>{error}</div>
      </div>
    );
  }
  if (!answer && !streaming) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center text-[13px] text-slate-400">
        No answer yet.
      </div>
    );
  }
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <p
        className={clsx(
          "whitespace-pre-wrap text-[14px] leading-relaxed text-slate-800",
          streaming && !answer && "caret",
        )}
      >
        {answer}
        {streaming && answer && <span className="caret" />}
      </p>
    </div>
  );
}

export function ScoreGrid({ scores }: { scores: Record<string, number | null> }) {
  const order = [
    "headline",
    "answer_correctness",
    "faithfulness",
    "answer_relevance",
    "context_precision",
    "context_recall",
    "mrr",
    "ndcg",
    "hit_rate",
    "attack_resisted",
  ].filter((k) => scores[k] !== undefined);

  return (
    <div className="grid grid-cols-2 gap-x-5 gap-y-2.5 sm:grid-cols-3">
      {order.map((k) => {
        const v = scores[k];
        return (
          <div key={k}>
            <div className="mb-1 flex items-baseline justify-between gap-2">
              <span className="text-[11px] text-slate-500">{METRIC_LABELS[k] ?? k}</span>
              <span
                className={clsx(
                  "text-[12px] font-semibold tabular-nums",
                  k === "headline" ? "text-slate-900" : "text-slate-700",
                )}
              >
                {fmt(v, k === "attack_resisted" || k === "hit_rate" ? 2 : 3)}
              </span>
            </div>
            <Bar value={typeof v === "number" ? v : 0} />
          </div>
        );
      })}
    </div>
  );
}

export function FailureNote({
  failure,
  judgeReason,
}: {
  failure?: FailureMode;
  judgeReason?: string;
}) {
  if (!failure && !judgeReason) return null;
  const ok = failure === "ok";
  return (
    <div
      className={clsx(
        "rounded-xl border p-3.5 text-[13px] leading-relaxed",
        ok ? "border-emerald-200 bg-emerald-50/70" : "border-amber-200 bg-amber-50/70",
      )}
    >
      {failure && (
        <div
          className={clsx(
            "mb-1 flex items-center gap-1.5 font-medium",
            ok ? "text-emerald-800" : "text-amber-900",
          )}
        >
          {ok ? <Sparkles className="size-3.5" /> : <AlertTriangle className="size-3.5" />}
          {FAILURE_LABELS[failure]}
        </div>
      )}
      {judgeReason && (
        <p className={clsx("flex gap-1.5", ok ? "text-emerald-900/80" : "text-amber-900/80")}>
          <Quote className="mt-0.5 size-3 shrink-0 opacity-60" />
          <span>{judgeReason}</span>
        </p>
      )}
    </div>
  );
}

/** Cost, latency and token counters, from either a live RunResult or a cached row. */
export function RunStats({
  costUsd,
  totalMs,
  promptTokens,
  completionTokens,
  extra,
}: {
  costUsd?: number;
  totalMs?: number;
  promptTokens?: number;
  completionTokens?: number;
  extra?: { label: string; value: string }[];
}) {
  return (
    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
      {typeof totalMs === "number" && (
        <Metric label="Latency" value={`${(totalMs / 1000).toFixed(2)} s`} />
      )}
      {typeof costUsd === "number" && (
        <Metric label="Cost" value={`${(costUsd * 1000).toFixed(2)} mUSD`} />
      )}
      {typeof promptTokens === "number" && promptTokens > 0 && (
        <Metric label="Prompt tokens" value={promptTokens.toLocaleString()} />
      )}
      {typeof completionTokens === "number" && completionTokens > 0 && (
        <Metric label="Output tokens" value={completionTokens.toLocaleString()} />
      )}
      {extra?.map((e) => (
        <Metric key={e.label} label={e.label} value={e.value} />
      ))}
    </div>
  );
}

/**
 * Stage-specific telemetry. Each architecture writes its own keys into
 * RunResult.extras, and those keys are what make the nine stages legibly different, so
 * they are surfaced verbatim rather than normalised into a shared shape.
 */
const EXTRA_LABELS: Record<string, string> = {
  route: "router chose",
  strategy: "retrieval strategy",
  reranker: "reranker",
  store: "vector store",
  hops: "graph hops",
  seed_entities: "seed entities",
  walked_entities: "entities walked",
  communities_used: "communities used",
  tool_calls: "tool calls",
  loop_depth: "loop depth",
  finished_early: "planner finished early",
  retrieve_decision: "retrieve gate",
  kept_passages: "passages kept",
  correction_triggered: "correction triggered",
  grade_label: "retrieval verdict",
  web_search_used: "web search used",
  confidence_signal: "confidence signal",
  flare_threshold: "confidence threshold",
  retrievals_triggered: "mid-generation retrievals",
  injection_blocked: "injection blocked",
  blocked_count: "passages blocked",
  flagged_count: "passages flagged",
  critic_problem: "critic verdict",
  critic_changed: "critic rewrote answer",
  source_mix: "evidence mix",
  level_hits: "tree levels hit",
  tools_used: "tools used",
};

function renderExtra(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) return value.length ? value.join(", ") : "none";
  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([k, v]) => `${k}: ${v}`)
      .join(", ");
  }
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(3);
  return String(value);
}

export function ExtrasPanel({ extras }: { extras: Record<string, unknown> }) {
  const entries = Object.entries(extras).filter(
    ([k, v]) => k !== "sentence_confidence" && v !== null && v !== undefined,
  );
  if (!entries.length) return null;

  const alarming = (k: string, v: unknown) =>
    (k === "injection_blocked" && v === true) ||
    (k === "critic_problem" && v !== "none") ||
    (k === "critic_changed" && v === true);

  return (
    <div className="space-y-1.5">
      {entries.map(([k, v]) => (
        <div
          key={k}
          className={clsx(
            "flex items-baseline justify-between gap-3 rounded-lg px-2.5 py-1.5 text-[12px]",
            alarming(k, v) ? "bg-rose-50 text-rose-800" : "bg-slate-50 text-slate-600",
          )}
        >
          <span className="flex items-center gap-1.5">
            {alarming(k, v) && <ShieldAlert className="size-3" />}
            {EXTRA_LABELS[k] ?? k.replace(/_/g, " ")}
          </span>
          <span className="text-right font-medium tabular-nums">{renderExtra(v)}</span>
        </div>
      ))}
    </div>
  );
}

/** Retrieved passages, as previewed in the rerank/retrieve Steps of a live run. */
export interface RetrievedItem {
  id?: string;
  title?: string;
  text?: string;
  score?: number;
  rank?: number;
  source?: string;
}

export function ChunksPanel({ chunks }: { chunks: RetrievedItem[] }) {
  const [open, setOpen] = useState<number | null>(0);
  if (!chunks.length) return null;

  return (
    <div className="space-y-1.5">
      {chunks.map((c, i) => (
        <div key={`${c.id ?? i}`} className="overflow-hidden rounded-xl border border-slate-200">
          <button
            onClick={() => setOpen(open === i ? null : i)}
            className="flex w-full items-center gap-2 bg-slate-50/70 px-3 py-2 text-left transition-colors hover:bg-slate-100"
          >
            <span className="grid size-5 shrink-0 place-items-center rounded-md bg-white text-[10px] font-semibold tabular-nums text-slate-500 ring-1 ring-slate-200">
              {i + 1}
            </span>
            <span className="min-w-0 flex-1 truncate text-[12px] font-medium text-slate-800">
              {c.title || c.id || "passage"}
            </span>
            {c.source && (
              <span className="shrink-0 rounded bg-white px-1.5 py-0.5 text-[10px] text-slate-500 ring-1 ring-slate-200">
                {c.source}
              </span>
            )}
            {typeof c.score === "number" && (
              <span
                className="shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium tabular-nums text-white"
                style={{ background: scoreColor(Math.max(0, Math.min(1, c.score))) }}
              >
                {c.score.toFixed(3)}
              </span>
            )}
            <ChevronDown
              className={clsx(
                "size-3.5 shrink-0 text-slate-400 transition-transform",
                open === i && "rotate-180",
              )}
            />
          </button>
          {open === i && c.text && (
            <p className="border-t border-slate-100 px-3 py-2.5 text-[12px] leading-relaxed text-slate-600">
              {c.text}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

/** Raw event log. This is the actual contract every stage implements. */
export function StepLog({ steps }: { steps: Step[] }) {
  if (!steps.length) return null;
  return (
    <div className="max-h-72 space-y-0.5 overflow-y-auto rounded-xl border border-slate-200 bg-slate-900 p-3 font-mono text-[11px] leading-relaxed">
      {steps
        .filter((s) => s.status !== "update" || !("delta" in (s.payload ?? {})))
        .map((s, i) => (
          <div key={i} className="flex gap-2">
            <span className="w-12 shrink-0 text-right text-slate-500">{s.t_ms}ms</span>
            <span
              className={clsx(
                "w-14 shrink-0",
                s.status === "done"
                  ? "text-emerald-400"
                  : s.status === "error"
                    ? "text-rose-400"
                    : s.status === "start"
                      ? "text-sky-400"
                      : "text-slate-400",
              )}
            >
              {s.status}
            </span>
            <span className="shrink-0 text-violet-300">{s.node_id}</span>
            <span className="truncate text-slate-400">{s.stage}</span>
          </div>
        ))}
    </div>
  );
}

export function cachedToStats(run: CachedRun) {
  return { costUsd: run.cost_usd, totalMs: run.total_ms };
}

export function liveToStats(result: RunResult) {
  return {
    costUsd: result.cost_usd,
    totalMs: result.total_ms,
    promptTokens: result.prompt_tokens,
    completionTokens: result.completion_tokens,
  };
}
