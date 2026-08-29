"use client";

/**
 * The stages-by-questions grid, and the drawer that opens when a cell is clicked.
 *
 * This is the densest honest view of the whole evaluation: 9 x 28 cells, each one a real
 * scored answer. It exists because the per-stage averages hide the thing that matters most -
 * that the ranking between stages flips from question to question.
 */

import { useMemo, useState } from "react";
import clsx from "clsx";
import { X } from "lucide-react";

import { FailureNote, ScoreGrid, ExtrasPanel } from "@/components/RunPanels";
import { StageBadge, TagBadge, fmt, scoreColor } from "@/components/ui";
import { STAGE_BY_ID } from "@/lib/stages";
import { TAGS, type CachedRun, type Tag } from "@/lib/types";

export function RunGrid({
  runs,
  archs,
  metric = "headline",
  tagFilter,
}: {
  runs: CachedRun[];
  archs: string[];
  metric?: string;
  tagFilter?: Tag[];
}) {
  const [open, setOpen] = useState<CachedRun | null>(null);
  const [tags, setTags] = useState<Tag[]>(tagFilter ?? TAGS);

  const byKey = useMemo(() => {
    const m = new Map<string, CachedRun>();
    for (const r of runs) m.set(`${r.arch}::${r.qid}`, r);
    return m;
  }, [runs]);

  const qids = useMemo(() => {
    const seen = new Map<string, Tag>();
    for (const r of runs) if (!seen.has(r.qid)) seen.set(r.qid, r.tag);
    return Array.from(seen.entries())
      .filter(([, tag]) => tags.includes(tag))
      .map(([qid]) => qid)
      .sort();
  }, [runs, tags]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-[11px] uppercase tracking-wide text-slate-400">filter</span>
        {TAGS.map((t) => {
          const on = tags.includes(t);
          return (
            <button
              key={t}
              onClick={() =>
                setTags((prev) => (prev.includes(t) ? prev.filter((x) => x !== t) : [...prev, t]))
              }
              className={clsx(
                "rounded-lg border px-2 py-0.5 text-[11px] font-medium transition-colors",
                on
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-200 bg-white text-slate-500 hover:border-slate-300",
              )}
            >
              {t}
            </button>
          );
        })}
        <span className="ml-auto text-[11px] text-slate-400">
          click any cell for the full answer
        </span>
      </div>

      <div className="overflow-x-auto pb-1">
        <table className="border-separate border-spacing-0.5">
          <thead>
            <tr>
              <th className="sticky left-0 z-10 bg-white pr-2" />
              {qids.map((qid) => (
                <th
                  key={qid}
                  className="h-16 w-6 align-bottom text-[9px] font-normal text-slate-400"
                >
                  <div className="origin-bottom-left -rotate-90 whitespace-nowrap pl-1 font-mono">
                    {qid}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {archs.map((arch) => (
              <tr key={arch}>
                <th className="sticky left-0 z-10 bg-white pr-2 text-right">
                  <span className="font-mono text-[11px] font-medium text-slate-600">{arch}</span>
                  <span className="ml-1 hidden text-[10px] text-slate-400 sm:inline">
                    {STAGE_BY_ID[arch]?.short}
                  </span>
                </th>
                {qids.map((qid) => {
                  const run = byKey.get(`${arch}::${qid}`);
                  const v = run?.scores?.[metric];
                  return (
                    <td key={qid} className="p-0">
                      <button
                        onClick={() => run && setOpen(run)}
                        title={
                          run
                            ? `${arch} · ${qid} · ${metric} ${fmt(v, 3)}\n${run.question}`
                            : "no run"
                        }
                        className="size-6 rounded transition-transform hover:scale-125 hover:ring-2 hover:ring-slate-900"
                        style={{ background: scoreColor(typeof v === "number" ? v : null) }}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex items-center gap-2 text-[10px] text-slate-400">
        <span>0.0</span>
        {[0.1, 0.35, 0.6, 0.78, 0.95].map((v) => (
          <span key={v} className="size-3.5 rounded" style={{ background: scoreColor(v) }} />
        ))}
        <span>1.0</span>
        <span className="ml-2">{metric}</span>
      </div>

      {open && <RunDrawer run={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

export function RunDrawer({ run, onClose }: { run: CachedRun; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-[60] flex justify-end">
      <div
        className="absolute inset-0 bg-slate-900/25 backdrop-blur-[1px]"
        onClick={onClose}
        aria-hidden
      />
      <aside className="relative flex h-full w-full max-w-xl flex-col overflow-y-auto border-l border-slate-200 bg-white shadow-2xl">
        <header className="sticky top-0 z-10 flex items-start gap-3 border-b border-slate-200 bg-white/95 px-5 py-4 backdrop-blur">
          <div className="min-w-0 flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <StageBadge id={run.arch} size="sm" href={`/stage/${run.arch}`} />
              <TagBadge tag={run.tag} />
              <code className="text-[11px] text-slate-400">{run.qid}</code>
            </div>
            <h3 className="text-[14px] font-medium leading-snug text-slate-900">{run.question}</h3>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
            aria-label="Close"
          >
            <X className="size-4" />
          </button>
        </header>

        <div className="space-y-5 px-5 py-5">
          <section>
            <h4 className="mb-2 text-[11px] font-medium uppercase tracking-wide text-slate-500">
              Answer
            </h4>
            <p className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-3.5 text-[13px] leading-relaxed text-slate-800">
              {run.answer || <span className="text-slate-400">no answer recorded</span>}
            </p>
          </section>

          <FailureNote failure={run.failure} judgeReason={run.judge_reason} />

          <section>
            <h4 className="mb-2.5 text-[11px] font-medium uppercase tracking-wide text-slate-500">
              Scores
            </h4>
            <ScoreGrid scores={run.scores} />
          </section>

          <section className="grid grid-cols-2 gap-3 text-[12px]">
            <div className="rounded-xl bg-slate-50 px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-slate-400">cost</div>
              <div className="font-semibold tabular-nums text-slate-800">
                {(run.cost_usd * 1000).toFixed(2)} mUSD
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 px-3 py-2">
              <div className="text-[10px] uppercase tracking-wide text-slate-400">latency</div>
              <div className="font-semibold tabular-nums text-slate-800">
                {(run.total_ms / 1000).toFixed(2)} s
              </div>
            </div>
          </section>

          {run.extras && Object.keys(run.extras).length > 0 && (
            <section>
              <h4 className="mb-2 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                What this stage did
              </h4>
              <ExtrasPanel extras={run.extras} />
            </section>
          )}

          {run.retrieved_ids?.length > 0 && (
            <section>
              <h4 className="mb-2 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                Retrieved ids
              </h4>
              <div className="flex flex-wrap gap-1">
                {run.retrieved_ids.map((rid) => (
                  <code
                    key={rid}
                    className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600"
                  >
                    {rid}
                  </code>
                ))}
              </div>
            </section>
          )}

          {run.timings && Object.keys(run.timings).length > 0 && (
            <section>
              <h4 className="mb-2 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                Time by substep
              </h4>
              <div className="space-y-1">
                {Object.entries(run.timings)
                  .sort((a, b) => b[1] - a[1])
                  .map(([k, ms]) => (
                    <div key={k} className="flex items-center gap-2 text-[11px]">
                      <span className="w-28 shrink-0 truncate text-slate-500">{k}</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-slate-400"
                          style={{ width: `${Math.min(100, (ms / run.total_ms) * 100)}%` }}
                        />
                      </div>
                      <span className="w-14 shrink-0 text-right tabular-nums text-slate-500">
                        {ms.toFixed(0)} ms
                      </span>
                    </div>
                  ))}
              </div>
            </section>
          )}
        </div>
      </aside>
    </div>
  );
}
