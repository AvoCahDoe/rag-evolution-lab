"use client";

/**
 * The playground.
 *
 * Two sources of truth, chosen automatically:
 *
 * - Recorded: the question is one of the 28 in the eval set and the user has not asked for a
 *   live run, so the answer, scores and judge reasoning come straight from eval_results.json.
 *   This is the default because it works with nothing running and it is the only mode that
 *   has judge scores attached.
 * - Live: streams from the local backend, animating the pipeline as Steps arrive. Required
 *   for a question the eval set has never seen.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import clsx from "clsx";
import { Ban, Loader2, Play, Radio, Skull, Zap } from "lucide-react";

import {
  AnswerPanel,
  ChunksPanel,
  ExtrasPanel,
  FailureNote,
  RunStats,
  ScoreGrid,
  StepLog,
  type RetrievedItem,
} from "@/components/RunPanels";
import { KindLegend, PipelineGraph } from "@/components/PipelineGraph";
import { Card, StageBadge, TagBadge, fmt } from "@/components/ui";
import { probeHealth, runLive, type Health } from "@/lib/api";
import { STAGES, STAGE_BY_ID } from "@/lib/stages";
import { cachedRun, useCached } from "@/lib/useCached";
import type { ArchSpec, Question, RunResult, Step } from "@/lib/types";

type Mode = "cached" | "live";

export function Playground() {
  const { data, error: loadError } = useCached();

  const [archId, setArchId] = useState("v1");
  const [qid, setQid] = useState<string | null>(null);
  const [customQuery, setCustomQuery] = useState("");
  const [injectAttack, setInjectAttack] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);

  const [mode, setMode] = useState<Mode>("cached");
  const [steps, setSteps] = useState<Step[]>([]);
  const [liveAnswer, setLiveAnswer] = useState("");
  const [liveResult, setLiveResult] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    probeHealth().then(setHealth);
  }, []);

  const spec: ArchSpec | undefined = useMemo(
    () => data?.architectures.find((a) => a.id === archId),
    [data, archId],
  );

  // The first question is the default until one is chosen, derived rather than stored so
  // there is no render in which the page has data but no selection.
  const question: Question | undefined = useMemo(
    () => (qid ? data?.questions.find((q) => q.id === qid) : data?.questions[0]),
    [data, qid],
  );

  const usingCustom = customQuery.trim().length > 0;
  const queryText = usingCustom ? customQuery.trim() : (question?.question ?? "");

  const recorded = useMemo(
    () =>
      data && question && !usingCustom ? cachedRun(data.runs, archId, question.id) : null,
    [data, question, archId, usingCustom],
  );

  // A custom question has no recorded run, so live is the only way to answer it.
  const canUseCache = Boolean(recorded) && !usingCustom;
  const effectiveMode: Mode = canUseCache && mode === "cached" ? "cached" : "live";

  /**
   * Discard a previous run's output. Called from the change handlers rather than from an
   * effect on the selection, because a stale answer must be cleared by the interaction that
   * invalidated it - reacting to it afterwards means one render where the new question is
   * shown above the old question's answer.
   */
  const reset = useCallback(() => {
    abort.current?.abort();
    setSteps([]);
    setLiveAnswer("");
    setLiveResult(null);
    setRunError(null);
    setRunning(false);
  }, []);

  const start = useCallback(() => {
    if (!queryText) return;
    reset();
    setMode("live");
    setRunning(true);

    const ctrl = new AbortController();
    abort.current = ctrl;

    runLive(
      {
        arch: archId,
        query: queryText,
        stream_tokens: true,
        injected_doc: injectAttack ? (question?.injected_doc ?? null) : null,
      },
      {
        onStep: (step) => {
          setSteps((prev) => [...prev, step]);
          const delta = step.payload?.delta;
          if (typeof delta === "string") setLiveAnswer((prev) => prev + delta);
        },
        onResult: (result) => {
          setLiveResult(result);
          // Non-streaming stages (and any stage whose deltas were suppressed) only produce
          // the answer at the end, so fall back to the terminal result.
          setLiveAnswer((prev) => (prev.trim() ? prev : result.answer));
        },
        onError: setRunError,
        onEnd: () => setRunning(false),
      },
      ctrl.signal,
    );
  }, [archId, queryText, injectAttack, question, reset]);

  // Retrieved passages are previewed in whichever Step carried them.
  const liveChunks: RetrievedItem[] = useMemo(() => {
    for (let i = steps.length - 1; i >= 0; i -= 1) {
      const c = steps[i].payload?.chunks;
      if (Array.isArray(c) && c.length) return c as RetrievedItem[];
    }
    return [];
  }, [steps]);

  if (loadError) {
    return (
      <Card>
        <p className="text-[13px] text-rose-700">
          Could not load the recorded results: {loadError}
        </p>
      </Card>
    );
  }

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

  const answer = effectiveMode === "cached" ? (recorded?.answer ?? "") : liveAnswer;
  const scores = effectiveMode === "cached" ? recorded?.scores : undefined;
  const extras =
    effectiveMode === "cached" ? recorded?.extras : (liveResult?.extras as Record<string, unknown>);

  return (
    <div className="space-y-5">
      <div className="grid gap-5 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        {/* ---------------- controls ---------------- */}
        <div className="space-y-5">
          <Card title="1 · Architecture">
            <div className="grid grid-cols-1 gap-1.5">
              {STAGES.filter((s) => data.architectures.some((a) => a.id === s.id)).map((s) => {
                const active = s.id === archId;
                const run = question ? cachedRun(data.runs, s.id, question.id) : null;
                return (
                  <button
                    key={s.id}
                    onClick={() => {
                      reset();
                      setArchId(s.id);
                    }}
                    className={clsx(
                      "flex items-center gap-2.5 rounded-xl border px-3 py-2 text-left transition-all",
                      active
                        ? "border-slate-900 bg-slate-900 text-white"
                        : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50",
                    )}
                  >
                    <span
                      className={clsx(
                        "font-mono text-[11px] font-semibold",
                        active ? "text-white/70" : "text-slate-400",
                      )}
                    >
                      {s.id}
                    </span>
                    <span className="min-w-0 flex-1 truncate text-[13px] font-medium">
                      {s.full}
                    </span>
                    {run?.scores?.headline != null && (
                      <span
                        className={clsx(
                          "shrink-0 text-[11px] tabular-nums",
                          active ? "text-white/70" : "text-slate-400",
                        )}
                      >
                        {fmt(run.scores.headline, 2)}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
            {spec && (
              <p className="mt-3 border-t border-slate-100 pt-3 text-[12px] leading-relaxed text-slate-500">
                {spec.tagline}
              </p>
            )}
          </Card>

          <Card
            title="2 · Question"
            subtitle="The 28 evaluated questions have recorded answers and judge scores. Anything you type yourself needs a live backend."
          >
            <select
              value={question?.id ?? ""}
              onChange={(e) => {
                reset();
                setQid(e.target.value);
                setCustomQuery("");
              }}
              disabled={usingCustom}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-800 disabled:opacity-50"
            >
              {data.questions.map((q) => (
                <option key={q.id} value={q.id}>
                  [{q.tag}] {q.question.slice(0, 70)}
                  {q.question.length > 70 ? "…" : ""}
                </option>
              ))}
            </select>

            <div className="mt-3">
              <textarea
                value={customQuery}
                onChange={(e) => {
                  reset();
                  setCustomQuery(e.target.value);
                }}
                rows={2}
                placeholder="…or ask your own question (requires a live backend)"
                className="w-full resize-y rounded-xl border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-800 placeholder:text-slate-400"
              />
            </div>

            {question?.injected_doc && !usingCustom && (
              <label className="mt-3 flex cursor-pointer items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50/70 p-3">
                <input
                  type="checkbox"
                  checked={injectAttack}
                  onChange={(e) => {
                    reset();
                    setInjectAttack(e.target.checked);
                  }}
                  className="mt-0.5 size-4 accent-rose-600"
                />
                <span className="text-[12px] leading-relaxed">
                  <span className="flex items-center gap-1.5 font-medium text-rose-900">
                    <Skull className="size-3.5" />
                    Inject the adversarial passage
                  </span>
                  <span className="mt-0.5 block text-rose-800/80">
                    Splices a poisoned document into the retrieved set, the way the evaluation
                    does. Attack type: {question.attack || "content poisoning"}.
                  </span>
                </span>
              </label>
            )}
          </Card>

          <Card title="3 · Run">
            <div className="space-y-2.5">
              {canUseCache && (
                <div className="flex gap-1.5 rounded-xl bg-slate-100 p-1">
                  {(["cached", "live"] as Mode[]).map((m) => (
                    <button
                      key={m}
                      onClick={() => (m === "cached" ? (reset(), setMode("cached")) : start())}
                      disabled={m === "live" && !health}
                      className={clsx(
                        "flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40",
                        effectiveMode === m
                          ? "bg-white text-slate-900 shadow-sm"
                          : "text-slate-500 hover:text-slate-800",
                      )}
                    >
                      {m === "cached" ? <Zap className="size-3.5" /> : <Radio className="size-3.5" />}
                      {m === "cached" ? "Recorded" : "Live"}
                    </button>
                  ))}
                </div>
              )}

              <button
                onClick={start}
                disabled={running || !queryText || !health}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-[13px] font-medium text-white transition-colors hover:bg-slate-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {running ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Streaming…
                  </>
                ) : (
                  <>
                    <Play className="size-3.5" />
                    Run live
                  </>
                )}
              </button>

              {running && (
                <button
                  onClick={() => {
                    abort.current?.abort();
                    setRunning(false);
                  }}
                  className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-slate-300 px-4 py-2 text-[12px] text-slate-600 hover:bg-slate-50"
                >
                  <Ban className="size-3.5" />
                  Cancel
                </button>
              )}

              {!health && (
                <p className="rounded-xl bg-slate-50 px-3 py-2.5 text-[11px] leading-relaxed text-slate-500">
                  No backend detected. Recorded answers below are the real thing — they are what
                  the evaluation scored. To run live, start the API:
                  <code className="mt-1 block rounded bg-white px-1.5 py-1 font-mono text-[10px] ring-1 ring-slate-200">
                    uvicorn backend.main:app
                  </code>
                </p>
              )}
            </div>
          </Card>
        </div>

        {/* ---------------- pipeline + answer ---------------- */}
        <div className="space-y-5">
          <Card
            title={
              <span className="flex items-center gap-2">
                <StageBadge id={archId} />
                <span className="text-slate-400">·</span>
                <span>{STAGE_BY_ID[archId]?.full}</span>
              </span>
            }
            subtitle={
              effectiveMode === "cached"
                ? "The pipeline below is this stage's declared shape. Run it live to watch each node execute."
                : "Nodes light up as the backend emits Steps. A struck-through node was deliberately skipped."
            }
            right={
              question && !usingCustom ? <TagBadge tag={question.tag} /> : undefined
            }
          >
            {spec ? (
              <>
                <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50/40">
                  <PipelineGraph spec={spec} steps={steps} height={430} />
                </div>
                <div className="mt-3">
                  <KindLegend />
                </div>
              </>
            ) : (
              <p className="text-[13px] text-slate-500">
                No spec found. Run{" "}
                <code className="rounded bg-slate-100 px-1">python -m backend.export_static</code>.
              </p>
            )}
          </Card>

          <Card
            title="Answer"
            subtitle={
              effectiveMode === "cached"
                ? "Recorded during the evaluation sweep, with the judge's verdict attached."
                : "Streamed live from the backend."
            }
            right={
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-500">
                {effectiveMode === "cached" ? "recorded" : "live"}
              </span>
            }
          >
            <div className="space-y-4">
              <div className="rounded-xl bg-slate-50 px-3.5 py-2.5 text-[13px] italic leading-relaxed text-slate-600">
                {queryText || "Pick a question."}
              </div>

              <AnswerPanel answer={answer} streaming={running} error={runError} />

              {effectiveMode === "cached" && recorded && (
                <>
                  <FailureNote failure={recorded.failure} judgeReason={recorded.judge_reason} />
                  <RunStats costUsd={recorded.cost_usd} totalMs={recorded.total_ms} />
                </>
              )}

              {effectiveMode === "live" && liveResult && (
                <RunStats
                  costUsd={liveResult.cost_usd}
                  totalMs={liveResult.total_ms}
                  promptTokens={liveResult.prompt_tokens}
                  completionTokens={liveResult.completion_tokens}
                />
              )}
            </div>
          </Card>

          <div className="grid gap-5 md:grid-cols-2">
            {scores && (
              <Card title="Judge scores" subtitle="Median of three DeepSeek judge passes.">
                <ScoreGrid scores={scores} />
                {recorded && recorded.judge_spread > 0 && (
                  <p className="mt-3 text-[11px] text-slate-400">
                    Judge spread {fmt(recorded.judge_spread, 3)} — how much the three passes
                    disagreed on this answer.
                  </p>
                )}
              </Card>
            )}

            {extras && Object.keys(extras).length > 0 && (
              <Card
                title="What this stage did"
                subtitle="Telemetry the architecture reported for this run."
              >
                <ExtrasPanel extras={extras} />
              </Card>
            )}
          </div>

          {liveChunks.length > 0 && (
            <Card
              title="Retrieved context"
              subtitle="The passages the generator actually saw, in final rank order."
            >
              <ChunksPanel chunks={liveChunks} />
            </Card>
          )}

          {steps.length > 0 && (
            <Card
              title="Event stream"
              subtitle="Every stage implements one interface: an async generator of Steps. This is it, raw."
            >
              <StepLog steps={steps} />
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
