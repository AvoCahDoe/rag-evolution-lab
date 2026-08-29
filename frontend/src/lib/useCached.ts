"use client";

/**
 * Client-side access to the recorded runs, for the two interactive pages.
 *
 * The static pages read the same file on the server, but /try and /compare need the whole
 * map available for any (stage, question) the user clicks. Fetching it once (588 KB, well
 * under 150 KB gzipped) keeps it out of the RSC payload so the page paints immediately.
 */

import { useEffect, useState } from "react";

import type { ArchSpec, CachedRun, EvalResults, Question } from "./types";

export interface CachedBundle {
  runs: Record<string, CachedRun>;
  questions: Question[];
  architectures: ArchSpec[];
  generated: string;
}

let cache: CachedBundle | null = null;
let inflight: Promise<CachedBundle> | null = null;

async function load(): Promise<CachedBundle> {
  if (cache) return cache;
  if (inflight) return inflight;
  inflight = (async () => {
    const [results, questions, architectures] = await Promise.all([
      fetch("/data/eval_results.json").then((r) => r.json() as Promise<EvalResults>),
      fetch("/data/questions.json").then((r) => r.json() as Promise<{ questions: Question[] }>),
      fetch("/data/architectures.json").then((r) => r.json() as Promise<ArchSpec[]>),
    ]);
    cache = {
      runs: results.runs ?? {},
      questions: questions.questions ?? [],
      architectures,
      generated: results.generated ?? "",
    };
    return cache;
  })();
  return inflight;
}

export function useCached(): { data: CachedBundle | null; error: string | null } {
  const [data, setData] = useState<CachedBundle | null>(cache);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Already resolved by a previous mount; the initial state above picked it up.
    if (cache) return;
    let alive = true;
    load()
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, []);

  return { data, error };
}

export function cachedRun(
  runs: Record<string, CachedRun>,
  arch: string,
  qid: string,
): CachedRun | null {
  return runs[`${arch}::${qid}`] ?? null;
}
