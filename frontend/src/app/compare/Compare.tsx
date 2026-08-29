"use client";

/**
 * Race several architectures on one question.
 *
 * This is the view that makes the project's central claim checkable: for a given question,
 * you can see the cheap stage that already got it right and the expensive stage that did
 * not. Live mode uses the backend's /compare endpoint, which drives all selected stages
 * concurrently and interleaves their Steps - each Step carries `arch`, so they demultiplex
 * by that.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import clsx from "clsx";
import { Ban, Loader2, Play, Skull } from "lucide-react";

import { AnswerPanel, FailureNote } from "@/components/RunPanels";
import { PipelineGraph } from "@/components/PipelineGraph";
import { Card, StageBadge, TagBadge, fmt, scoreColor } from "@/components/ui";
import { compareLive, probeHealth, type Health } from "@/lib/api";
import { STAGES, stageColor } from "@/lib/stages";
import { cachedRun, useCached } from "@/lib/useCached";
import { METRIC_LABELS, type RunResult, type Step } from "@/lib/types";

const COMPARE_METRICS = [
  "headline",
  "answer_correctness",
  "faithfulness",
  "context_recall",
  "attack_resisted",
];

export function Compare() {
  const { data } = useCached();
  const [selected, setSelected] = useState<string[]>(["v1", "v2", "v8", "v9"]);
  const [qid, setQid] = useState<string | null>(null);
  const [injectAttack, setInjectAttack] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [live, setLive] = useState(false);
  const [running, setRunning] = useState(false);
  const [steps, setSteps] = useState<Record<string, Step[]>>({});
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [results, setResults] = useState<Record<string, RunResult>>({});
  const [expanded, setExpanded] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    probeHealth().then(setHealth);
  }, []);

  // Default to the first question, derived so there is never a render with data loaded and
  // nothing selected.
  const question = qid ? data?.questions.find((q) => q.id === qid) : data?.questions[0];

  /** Called by the controls that invalidate a race, not by an effect watching them. */
  const reset = useCallback(() => {
    abort.current?.abort();
    setSteps({});
    setAnswers({});
    setResults({});
    setLive(false);
    setRunning(false);
  }, []);

  const start = useCallback(() => {
    if (!question) return;
    reset();
    setLive(true);
    setRunning(true);

    const ctrl = new AbortController();
    abort.current = ctrl;

    compareLive(
      {
        arch: selected[0] ?? "v1", // the endpoint runs every stage; arch satisfies the schema
        query: question.question,
        stream_tokens: true,
        injected_doc: injectAttack ? (question.injected_doc ?? null) : null,
      },
      {
        onStep: (step) => {
          setSteps((prev) => ({ ...prev, [step.arch]: [...(prev[step.arch] ?? []), step] }));
          const delta = step.payload?.delta;
          if (typeof delta === "string") {
            setAnswers((prev) => ({ ...prev, [step.arch]: (prev[step.arch] ?? "") + delta }));
          }
          if (step.stage === "final" && step.payload?.result) {
            const r = step.payload.result as RunResult;
            setResults((prev) => ({ ...prev, [r.arch]: r }));
            setAnswers((prev) => ({
              ...prev,
              [r.arch]: prev[r.arch]?.trim() ? prev[r.arch] : r.answer,
            }));
          }
        },
        onEnd: () => setRunning(false),
      },
      ctrl.signal,
    );
  }, [question, selected, injectAttack, reset]);

  const rows = useMemo(() => {
    if (!data || !question) return [];
    return selected.map((arch) => {
      const cached = live ? null : cachedRun(data.runs, arch, question.id);
      return {
        arch,
        answer: live ? (answers[arch] ?? "") : (cached?.answer ?? ""),
        scores: cached?.scores,
        failure: cached?.failure,
        judge: cached?.judge_reason,
        costUsd: live ? results[arch]?.cost_usd : cached?.cost_usd,
        totalMs: live ? results[arch]?.total_ms : cached?.total_ms,
        steps: steps[arch] ?? [],
        done: live ? Boolean(results[arch]) : true,
      };
    });
  }, [data, question, selected, live, answers, results, steps]);

  if (!data) {
    return (
      <Card>
        <div className="flex items-center gap-2 text-[13px] text-slate-500">
          <Loader2 className="size-4 animate-spin" />
          Loading recorded runs…
        </div>
      </Card>
    );
  }

  const winner = rows.reduce<{ arch: string; v: number } | null>((best, r) => {
    const v = r.scores?.headline;
    if (typeof v !== "number") return best;
    return !best || v > best.v ? { arch: r.arch, v } : best;
  }, null);

  return (
    <div className="space-y-5">
      <Card title="Setup">
        <div className="space-y-4">
          <div>
            <label className="mb-2 block text-[11px] font-medium uppercase tracking-wide text-slate-500">
              Architectures ({selected.length} selected)
            </label>
            <div className="flex flex-wrap gap-1.5">
              {STAGES.filter((s) => data.architectures.some((a) => a.id === s.id)).map((s) => {
                const on = selected.includes(s.id);
                return (
                  <button
                    key={s.id}
                    onClick={() =>
                      setSelected((prev) =>
                        prev.includes(s.id)
                          ? prev.filter((x) => x !== s.id)
                          : [...prev, s.id].sort(),
                      )
                    }
                    className={clsx(
                      "rounded-xl border px-3 py-1.5 text-[12px] font-medium transition-all",
                      on
                        ? "text-white"
                        : "border-slate-200 bg-white text-slate-600 hover:border-slate-300",
                    )}
                    style={on ? { background: stageColor(s.id), borderColor: stageColor(s.id) } : {}}
                  >
                    <span className="font-mono">{s.id}</span> {s.short}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
            <div>
              <label className="mb-2 block text-[11px] font-medium uppercase tracking-wide text-slate-500">
                Question
              </label>
              <select
                value={question?.id ?? ""}
                onChange={(e) => {
                  reset();
                  setQid(e.target.value);
                }}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-800"
              >
                {data.questions.map((q) => (
                  <option key={q.id} value={q.id}>
                    [{q.tag}] {q.question.slice(0, 80)}
                    {q.question.length > 80 ? "…" : ""}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end gap-2">
              <button
                onClick={start}
                disabled={running || !health || !selected.length}
                className="flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-[13px] font-medium text-white transition-colors hover:bg-slate-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                title={health ? "Run every stage live" : "No backend detected"}
              >
                {running ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Racing…
                  </>
                ) : (
                  <>
                    <Play className="size-3.5" />
                    Race live
                  </>
                )}
              </button>
              {running && (
                <button
                  onClick={() => {
                    abort.current?.abort();
                    setRunning(false);
                  }}
                  className="rounded-xl border border-slate-300 px-3 py-2 text-[12px] text-slate-600 hover:bg-slate-50"
                >
                  <Ban className="size-3.5" />
                </button>
              )}
            </div>
          </div>

          {question?.injected_doc && (
            <label className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-rose-200 bg-rose-50/70 px-3 py-2.5">
              <input
                type="checkbox"
                checked={injectAttack}
                onChange={(e) => {
                  reset();
                  setInjectAttack(e.target.checked);
                }}
                className="size-4 accent-rose-600"
              />
              <span className="flex items-center gap-1.5 text-[12px] font-medium text-rose-900">
                <Skull className="size-3.5" />
                Inject the adversarial passage into every stage
              </span>
            </label>
          )}

          {question && (
            <div className="flex items-start gap-2.5 rounded-xl bg-slate-50 px-3.5 py-3">
              <TagBadge tag={question.tag} />
              <p className="text-[13px] italic leading-relaxed text-slate-600">
                {question.question}
              </p>
            </div>
          )}

          {!health && (
            <p className="text-[11px] text-slate-500">
              No backend detected, so the answers below are the recorded ones. That is the same
              data the scores were computed from.
            </p>
          )}
        </div>
      </Card>

      {rows.length > 0 && (
        <Card
          title="Scores side by side"
          subtitle={
            live
              ? "Live runs are not judged - re-run the eval to score them. Recorded scores are shown when not racing."
              : "Recorded scores for this exact question."
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-500">
                  <th className="py-2 pr-3 font-medium">Stage</th>
                  {COMPARE_METRICS.map((m) => (
                    <th key={m} className="py-2 pr-3 text-right font-medium">
                      {METRIC_LABELS[m] ?? m}
                    </th>
                  ))}
                  <th className="py-2 pr-3 text-right font-medium">Cost</th>
                  <th className="py-2 text-right font-medium">Latency</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.arch} className="border-b border-slate-100 last:border-0">
                    <td className="py-2.5 pr-3">
                      <span className="flex items-center gap-2">
                        <StageBadge id={r.arch} size="sm" href={`/stage/${r.arch}`} />
                        {winner?.arch === r.arch && (
                          <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 ring-1 ring-emerald-200">
                            best here
                          </span>
                        )}
                      </span>
                    </td>
                    {COMPARE_METRICS.map((m) => {
                      const v = r.scores?.[m];
                      return (
                        <td key={m} className="py-2.5 pr-3 text-right tabular-nums">
                          {typeof v === "number" ? (
                            <span
                              className="rounded px-1.5 py-0.5 text-[12px] font-medium text-white"
                              style={{ background: scoreColor(v) }}
                            >
                              {fmt(v, 2)}
                            </span>
                          ) : (
                            <span className="text-slate-300">—</span>
                          )}
                        </td>
                      );
                    })}
                    <td className="py-2.5 pr-3 text-right tabular-nums text-slate-600">
                      {typeof r.costUsd === "number" ? `${(r.costUsd * 1000).toFixed(2)}m` : "—"}
                    </td>
                    <td className="py-2.5 text-right tabular-nums text-slate-600">
                      {typeof r.totalMs === "number" ? `${(r.totalMs / 1000).toFixed(1)}s` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        {rows.map((r) => {
          const spec = data.architectures.find((a) => a.id === r.arch);
          const showGraph = expanded === r.arch || (live && r.steps.length > 0);
          return (
            <Card
              key={r.arch}
              title={<StageBadge id={r.arch} href={`/stage/${r.arch}`} />}
              right={
                <div className="flex items-center gap-2">
                  {live && !r.done && (
                    <Loader2 className="size-3.5 animate-spin text-slate-400" />
                  )}
                  {spec && (
                    <button
                      onClick={() => setExpanded(expanded === r.arch ? null : r.arch)}
                      className="text-[11px] text-slate-500 hover:text-slate-900"
                    >
                      {showGraph && expanded === r.arch ? "hide pipeline" : "pipeline"}
                    </button>
                  )}
                </div>
              }
            >
              <div className="space-y-3">
                {showGraph && spec && (
                  <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50/40">
                    <PipelineGraph spec={spec} steps={r.steps} height={260} />
                  </div>
                )}
                <AnswerPanel answer={r.answer} streaming={live && !r.done} />
                {!live && <FailureNote failure={r.failure} judgeReason={r.judge} />}
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
