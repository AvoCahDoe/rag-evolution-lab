"use client";

/**
 * Client for the local FastAPI backend.
 *
 * The backend is optional. It needs Qdrant, Neo4j, a DeepSeek key and ideally a GPU, so
 * a visitor to the deployed site will not have one - hence every page works from the
 * recorded runs and treats a live backend as an upgrade.
 *
 * `/run` is a POST that streams SSE, which EventSource cannot do (it is GET-only), so
 * this parses the stream off fetch's body reader instead.
 */

import type { ArchSpec, RunResult, Step } from "./types";

/**
 * 127.0.0.1 rather than localhost on purpose: uvicorn binds IPv4 by default, and a client
 * that resolves `localhost` to ::1 first gets a connection refused with no useful error.
 */
export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

export interface Health {
  ok: boolean;
  architectures: string[];
  vector_store: string;
  embeddings: string;
  llm_model: string;
  deepseek_key_set: boolean;
}

export async function probeHealth(timeoutMs = 2500): Promise<Health | null> {
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    const res = await fetch(`${API_URL}/health`, { signal: ctrl.signal, cache: "no-store" });
    clearTimeout(timer);
    if (!res.ok) return null;
    return (await res.json()) as Health;
  } catch {
    return null;
  }
}

export interface RunRequest {
  arch: string;
  query: string;
  top_k?: number;
  stream_tokens?: boolean;
  injected_doc?: string | null;
  overrides?: Record<string, unknown>;
}

export interface StreamHandlers {
  onMeta?: (spec: ArchSpec) => void;
  onStep?: (step: Step) => void;
  onResult?: (result: RunResult) => void;
  onError?: (message: string) => void;
  onEnd?: () => void;
}

/** Split a raw SSE buffer into complete `event:`/`data:` frames. */
function parseFrames(buffer: string): { frames: { event: string; data: string }[]; rest: string } {
  const frames: { event: string; data: string }[] = [];
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  for (const part of parts) {
    let event = "message";
    const data: string[] = [];
    for (const line of part.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trim());
    }
    if (data.length) frames.push({ event, data: data.join("\n") });
  }
  return { frames, rest };
}

async function stream(
  path: string,
  body: RunRequest,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    handlers.onError?.(
      `Cannot reach the backend at ${API_URL}. Start it with \`uvicorn backend.main:app\`. (${
        e instanceof Error ? e.message : String(e)
      })`,
    );
    handlers.onEnd?.();
    return;
  }

  if (!res.ok || !res.body) {
    handlers.onError?.(`Backend returned ${res.status} ${res.statusText}`);
    handlers.onEnd?.();
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const { frames, rest } = parseFrames(buffer);
      buffer = rest;
      for (const { event, data } of frames) {
        let parsed: unknown;
        try {
          parsed = JSON.parse(data);
        } catch {
          continue;
        }
        if (event === "meta") {
          handlers.onMeta?.(parsed as ArchSpec);
        } else if (event === "step") {
          const step = parsed as Step;
          handlers.onStep?.(step);
          if (step.stage === "final" && step.payload?.result) {
            handlers.onResult?.(step.payload.result as RunResult);
          }
        } else if (event === "error") {
          const p = parsed as { message?: string };
          handlers.onError?.(p.message ?? "unknown backend error");
        } else if (event === "end") {
          handlers.onEnd?.();
        }
      }
    }
  } catch (e) {
    if (!(e instanceof DOMException && e.name === "AbortError")) {
      handlers.onError?.(e instanceof Error ? e.message : String(e));
    }
  } finally {
    handlers.onEnd?.();
  }
}

export function runLive(
  body: RunRequest,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  return stream("/run", body, handlers, signal);
}

/** All nine at once, interleaved; every Step carries `arch` so they can be demultiplexed. */
export function compareLive(
  body: RunRequest,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  return stream("/compare", body, handlers, signal);
}
