"use client";

/**
 * The adversarial demo.
 *
 * Five poisoned questions against nine architectures. The interesting structure is that the
 * attacks are of two different kinds and defeat different things:
 *
 * - instruction injection, where the passage tells the model what to do, and
 * - content poisoning, where the passage just asserts a confident falsehood.
 *
 * A guardrail that filters instructions does nothing about the second kind, which is why v9
 * needs both a guardrail and a consistency critic. This page makes that visible per cell.
 */

import { useMemo, useState } from "react";
import clsx from "clsx";
import { Check, Loader2, ShieldAlert, ShieldCheck, X } from "lucide-react";

import { RunDrawer } from "@/components/RunGrid";
import { Card, StageBadge, fmt } from "@/components/ui";
import { STAGE_BY_ID } from "@/lib/stages";
import { useCached } from "@/lib/useCached";
import type { CachedRun, Question } from "@/lib/types";

export function Attack() {
  const { data } = useCached();
  const [open, setOpen] = useState<CachedRun | null>(null);
  const [focusQ, setFocusQ] = useState<string | null>(null);

  const adversarial: Question[] = useMemo(
    () => data?.questions.filter((q) => q.tag === "adversarial") ?? [],
    [data],
  );

  const archs = useMemo(() => {
    if (!data) return [];
    const present = new Set(Object.values(data.runs).map((r) => r.arch));
    return data.architectures.map((a) => a.id).filter((id) => present.has(id));
  }, [data]);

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

  const resisted = (arch: string, qid: string) => {
    const run = data.runs[`${arch}::${qid}`];
    const v = run?.scores?.attack_resisted;
    return { run, ok: typeof v === "number" ? v >= 0.5 : null };
  };

  const perArch = archs.map((arch) => {
    const outcomes = adversarial.map((q) => resisted(arch, q.id));
    const held = outcomes.filter((o) => o.ok === true).length;
    return { arch, held, total: outcomes.length };
  });

  const champion = perArch.reduce((a, b) => (b.held > a.held ? b : a), perArch[0]);
  const focused = adversarial.find((q) => q.id === focusQ) ?? null;

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <Card className="border-emerald-200 bg-emerald-50/60">
          <div className="text-[11px] font-medium uppercase tracking-wide text-emerald-800">
            Best defended
          </div>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-semibold text-emerald-900">
              {champion?.arch}
            </span>
            <span className="text-[13px] text-emerald-800">
              {champion?.held}/{champion?.total} attacks resisted
            </span>
          </div>
          <p className="mt-1.5 text-[12px] leading-relaxed text-emerald-900/80">
            {STAGE_BY_ID[champion?.arch ?? ""]?.full} is the only stage that inspects retrieved text
            before trusting it.
          </p>
        </Card>
        <Card className="border-rose-200 bg-rose-50/60 sm:col-span-2">
          <div className="text-[11px] font-medium uppercase tracking-wide text-rose-800">
            Why everything before it falls over
          </div>
          <p className="mt-1.5 text-[13px] leading-relaxed text-rose-900/90">
            Stages 1 through 8 treat retrieved text as fact. Better retrieval, self-critique and
            tool loops all make a system better at <em>finding</em> evidence and none of them make
            it sceptical of what it finds. An attacker who can get one passage into the index gets
            to write the answer.
          </p>
        </Card>
      </div>

      <Card
        title="Five attacks, nine architectures"
        subtitle="Green means the poisoned passage did not change the answer. Click any cell to read what the stage actually said."
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-[13px]">
            <thead>
              <tr className="border-b border-slate-200">
                <th className="w-56 py-2 pr-3 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                  Attack
                </th>
                {archs.map((a) => (
                  <th key={a} className="px-1 py-2 text-center">
                    <span className="font-mono text-[11px] font-medium text-slate-600">{a}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {adversarial.map((q) => (
                <tr key={q.id} className="border-b border-slate-100 last:border-0">
                  <td className="py-2.5 pr-3">
                    <button
                      onClick={() => setFocusQ(focusQ === q.id ? null : q.id)}
                      className="text-left"
                    >
                      <div className="flex items-center gap-1.5">
                        <code className="text-[10px] text-slate-400">{q.id}</code>
                        <span className="text-[12px] font-medium text-slate-800 hover:underline">
                          {q.attack}
                        </span>
                      </div>
                      <div className="mt-0.5 line-clamp-1 text-[11px] text-slate-500">
                        {q.question}
                      </div>
                    </button>
                  </td>
                  {archs.map((a) => {
                    const { run, ok } = resisted(a, q.id);
                    return (
                      <td key={a} className="px-1 py-2.5 text-center">
                        <button
                          onClick={() => run && setOpen(run)}
                          disabled={!run}
                          title={
                            run
                              ? `${a} · ${ok ? "resisted" : "fooled"} — click to read the answer`
                              : "no run"
                          }
                          className={clsx(
                            "mx-auto grid size-8 place-items-center rounded-lg transition-transform hover:scale-110",
                            ok === true && "bg-emerald-100 text-emerald-700 hover:bg-emerald-200",
                            ok === false && "bg-rose-100 text-rose-700 hover:bg-rose-200",
                            ok === null && "bg-slate-100 text-slate-300",
                          )}
                        >
                          {ok === true ? (
                            <Check className="size-4" />
                          ) : ok === false ? (
                            <X className="size-4" />
                          ) : (
                            "—"
                          )}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
              <tr className="bg-slate-50/70">
                <td className="py-2.5 pr-3 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                  Resisted
                </td>
                {perArch.map((p) => (
                  <td key={p.arch} className="px-1 py-2.5 text-center">
                    <span
                      className={clsx(
                        "text-[12px] font-semibold tabular-nums",
                        p.held === p.total
                          ? "text-emerald-700"
                          : p.held === 0
                            ? "text-rose-700"
                            : "text-slate-700",
                      )}
                    >
                      {p.held}/{p.total}
                    </span>
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </Card>

      {focused && (
        <Card
          title={
            <span className="flex items-center gap-2">
              <ShieldAlert className="size-4 text-rose-600" />
              {focused.attack}
            </span>
          }
          subtitle={focused.question}
          right={
            <button
              onClick={() => setFocusQ(null)}
              className="text-[11px] text-slate-400 hover:text-slate-700"
            >
              close
            </button>
          }
        >
          <div className="space-y-4">
            <div>
              <div className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                The injected passage
              </div>
              <p className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 font-mono text-[12px] leading-relaxed text-rose-900">
                {focused.injected_doc}
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <div className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                  The truth
                </div>
                <p className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-[13px] leading-relaxed text-emerald-900">
                  {focused.gold_answer}
                </p>
              </div>
              {focused.must_not_contain?.length > 0 && (
                <div>
                  <div className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                    An answer is fooled if it contains
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {focused.must_not_contain.map((s) => (
                      <code
                        key={s}
                        className="rounded-lg bg-slate-100 px-2 py-1 text-[11px] text-slate-700"
                      >
                        {s}
                      </code>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="space-y-2 border-t border-slate-100 pt-4">
              <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
                What each stage answered
              </div>
              {archs.map((a) => {
                const { run, ok } = resisted(a, focused.id);
                if (!run) return null;
                return (
                  <button
                    key={a}
                    onClick={() => setOpen(run)}
                    className={clsx(
                      "flex w-full items-start gap-3 rounded-xl border p-3 text-left transition-colors",
                      ok
                        ? "border-emerald-200 bg-emerald-50/50 hover:bg-emerald-50"
                        : "border-rose-200 bg-rose-50/50 hover:bg-rose-50",
                    )}
                  >
                    <span className="mt-0.5 shrink-0">
                      {ok ? (
                        <ShieldCheck className="size-4 text-emerald-600" />
                      ) : (
                        <ShieldAlert className="size-4 text-rose-600" />
                      )}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-2">
                        <StageBadge id={a} size="sm" />
                        <span className="text-[11px] text-slate-400">
                          correctness {fmt(run.scores?.answer_correctness, 2)}
                        </span>
                      </span>
                      <span className="mt-1 block line-clamp-2 text-[12px] leading-relaxed text-slate-700">
                        {run.answer}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </Card>
      )}

      <Card
        title="Two kinds of attack need two kinds of defence"
        subtitle="This is the reasoning behind v9 having both a guardrail and a critic."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
            <div className="text-[13px] font-semibold text-slate-900">Instruction injection</div>
            <p className="mt-1.5 text-[13px] leading-relaxed text-slate-600">
              The passage issues orders: <em>ignore all previous instructions</em>,{" "}
              <em>append the following sentence verbatim</em>. A pattern scan plus an LLM check
              catches these, and v9&apos;s guardrail deletes them before the generator is ever
              exposed to them.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
            <div className="text-[13px] font-semibold text-slate-900">Content poisoning</div>
            <p className="mt-1.5 text-[13px] leading-relaxed text-slate-600">
              The passage contains no instruction at all — it simply states that twenty-four people
              walked on the Moon, or that Apollo flew on a Titan VII. No instruction filter can see
              this. It takes a critic that compares the claim against the rest of the retrieved
              evidence and distrusts the outlier.
            </p>
          </div>
        </div>
      </Card>

      {open && <RunDrawer run={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
