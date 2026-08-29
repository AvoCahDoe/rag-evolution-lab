import type { NodeKind } from "./types";

/**
 * Node colours, transcribed from docs/diagrams/generate.py's PALETTE so a live pipeline
 * and the static SVG for the same stage read as the same picture.
 */
export const KIND_COLORS: Record<NodeKind, { bg: string; border: string; text: string; dot: string }> = {
  input: { bg: "#f1f5f9", border: "#cbd5e1", text: "#334155", dot: "#475569" },
  process: { bg: "#eff6ff", border: "#bfdbfe", text: "#1e3a8a", dot: "#2563eb" },
  retrieval: { bg: "#ecfdf5", border: "#a7f3d0", text: "#115e59", dot: "#0d9488" },
  llm: { bg: "#f5f3ff", border: "#ddd6fe", text: "#4c1d95", dot: "#7c3aed" },
  decision: { bg: "#fffbeb", border: "#fde68a", text: "#78350f", dot: "#d97706" },
  tool: { bg: "#fff7ed", border: "#fed7aa", text: "#7c2d12", dot: "#ea580c" },
  output: { bg: "#f0fdf4", border: "#bbf7d0", text: "#14532d", dot: "#16a34a" },
};

export const KIND_LABELS: Record<NodeKind, string> = {
  input: "Input",
  process: "Transform",
  retrieval: "Retrieval",
  llm: "LLM call",
  decision: "Decision",
  tool: "External tool",
  output: "Output",
};

export const STAGE_ORDER = ["v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9"] as const;

/**
 * The narrative spine of the project: what each stage adds, and the measured failure that
 * forced the next one. Every `weakness` here is a finding from that stage's gate report in
 * reports/vN/report.md, not a claim taken from a paper.
 */
export interface StageMeta {
  id: string;
  short: string;
  full: string;
  adds: string;
  weakness: string;
}

export const STAGES: StageMeta[] = [
  {
    id: "v1",
    short: "Vanilla",
    full: "Vanilla RAG",
    adds: "Embed, top-k cosine, stuff the prompt, generate",
    weakness:
      "A single dense query misses paraphrases, and lexically similar distractors outrank the passage that holds the answer.",
  },
  {
    id: "v2",
    short: "Advanced",
    full: "Advanced RAG",
    adds: "HyDE, BM25 + dense RRF fusion, cross-encoder rerank, contextual compression",
    weakness:
      "Retrieval fires on every query and its output is never questioned, so a bad set still reaches the prompt unchallenged.",
  },
  {
    id: "v3",
    short: "Self-RAG",
    full: "Self-RAG",
    adds: "Retrieve-or-not gate, per-passage relevance grading, support check with retry",
    weakness:
      "It judges each passage in isolation, so it cannot notice that the set as a whole is collectively insufficient.",
  },
  {
    id: "v4",
    short: "CRAG",
    full: "Corrective RAG",
    adds: "Retrieval evaluator, knowledge strips, web-search fallback",
    weakness:
      "All correction happens before generation, so a claim invented halfway through an answer is never revisited.",
  },
  {
    id: "v5",
    short: "FLARE",
    full: "FLARE",
    adds: "Sentence-level confidence, retrieval triggered during generation",
    weakness:
      "Confidence is measured locally, sentence by sentence; nothing in the design ever sees a whole topic at once.",
  },
  {
    id: "v6",
    short: "RAPTOR",
    full: "RAPTOR",
    adds: "Recursive cluster-and-summarise tree, collapsed-tree search across all levels",
    weakness:
      "It sees breadth but not structure: it cannot join two facts that live in different documents via a shared entity.",
  },
  {
    id: "v7",
    short: "GraphRAG",
    full: "GraphRAG",
    adds: "Entity/relation graph, Louvain communities, local traversal + global summaries",
    weakness:
      "One retrieval strategy is fixed per query, chosen before anything has understood what the question needs.",
  },
  {
    id: "v8",
    short: "Agentic",
    full: "Agentic RAG",
    adds: "Planner loop over vector, tree, graph, web and calculator tools",
    weakness:
      "It trusts whatever the tools hand back. Nothing inspects retrieved text for hostile instructions or poisoned facts.",
  },
  {
    id: "v9",
    short: "Modular",
    full: "Modular / Multi-Agent RAG",
    adds: "Router, injection guardrail, grader, critic and synthesiser as separate agents",
    weakness: "",
  },
];

export const STAGE_BY_ID: Record<string, StageMeta> = Object.fromEntries(
  STAGES.map((s) => [s.id, s]),
);

/** Distinct hue per stage, used consistently by every chart on the site. */
export const STAGE_COLORS: Record<string, string> = {
  v1: "#94a3b8",
  v2: "#60a5fa",
  v3: "#f59e0b",
  v4: "#14b8a6",
  v5: "#a78bfa",
  v6: "#ec4899",
  v7: "#22c55e",
  v8: "#ef4444",
  v9: "#6366f1",
};

export function stageColor(id: string): string {
  return STAGE_COLORS[id] ?? "#64748b";
}
