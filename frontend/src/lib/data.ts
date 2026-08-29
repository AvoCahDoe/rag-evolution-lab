/**
 * Server-side reads of the artifacts sync-data.mjs placed in public/data.
 *
 * Reading from disk rather than fetching means the pages that only display recorded
 * results are rendered at build time and ship no data-loading JavaScript at all. The
 * live playground is the only part that talks to a running backend, and it does that
 * from the client.
 */

import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { cache } from "react";

import type { ArchSpec, CachedRun, EvalResults, Question } from "./types";
import { STAGE_ORDER } from "./stages";

const DATA = join(process.cwd(), "public", "data");

async function readJson<T>(...parts: string[]): Promise<T | null> {
  try {
    return JSON.parse(await readFile(join(DATA, ...parts), "utf-8")) as T;
  } catch {
    // A missing artifact degrades one section rather than failing the whole build, so
    // the site can be deployed from a clean checkout before the eval has ever been run.
    return null;
  }
}

export const getArchitectures = cache(async (): Promise<ArchSpec[]> => {
  return (await readJson<ArchSpec[]>("architectures.json")) ?? [];
});

export const getArchitecture = cache(async (id: string): Promise<ArchSpec | null> => {
  return (await getArchitectures()).find((a) => a.id === id) ?? null;
});

export const getEvalResults = cache(async (): Promise<EvalResults> => {
  return (await readJson<EvalResults>("eval_results.json")) ?? { generated: "", runs: {} };
});

export const getRuns = cache(async (): Promise<CachedRun[]> => {
  const { runs } = await getEvalResults();
  return Object.values(runs);
});

export const getRunsFor = cache(async (arch: string): Promise<CachedRun[]> => {
  return (await getRuns()).filter((r) => r.arch === arch);
});

export const getQuestions = cache(async (): Promise<Question[]> => {
  const raw = await readJson<{ questions: Question[] }>("questions.json");
  return raw?.questions ?? [];
});

export const getPlot = cache(async <T>(name: string): Promise<T | null> => {
  return readJson<T>("plots", `${name}.json`);
});

export const getReport = cache(async (arch: string): Promise<string | null> => {
  try {
    return await readFile(join(DATA, "reports", `${arch}.md`), "utf-8");
  } catch {
    return null;
  }
});

export const getDiagram = cache(async (arch: string): Promise<string | null> => {
  try {
    return await readFile(join(DATA, "diagrams", `${arch}.svg`), "utf-8");
  } catch {
    return null;
  }
});

/** Stages that actually have scored runs, in canonical order. */
export const getStageIds = cache(async (): Promise<string[]> => {
  const present = new Set((await getRuns()).map((r) => r.arch));
  return STAGE_ORDER.filter((id) => present.has(id));
});

export function mean(values: number[]): number {
  const ok = values.filter((v) => Number.isFinite(v));
  return ok.length ? ok.reduce((a, b) => a + b, 0) / ok.length : Number.NaN;
}

/** Mean of one metric per stage, skipping nulls the way the Python aggregation does. */
export function aggByArch(runs: CachedRun[], metric: string): Record<string, number> {
  const buckets: Record<string, number[]> = {};
  for (const r of runs) {
    const v = r.scores?.[metric];
    if (typeof v === "number" && Number.isFinite(v)) {
      (buckets[r.arch] ??= []).push(v);
    }
  }
  return Object.fromEntries(Object.entries(buckets).map(([k, v]) => [k, mean(v)]));
}
