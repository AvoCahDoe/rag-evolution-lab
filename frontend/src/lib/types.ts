/** Mirrors of the Python models. Kept in one file so a backend change has one place to land. */

/** backend/core/base.py: GraphNode.kind */
export type NodeKind =
  | "input"
  | "process"
  | "decision"
  | "llm"
  | "retrieval"
  | "tool"
  | "output";

/** backend/core/base.py: StepStatus */
export type StepStatus = "start" | "update" | "done" | "error";

export interface GraphNodeSpec {
  id: string;
  label: string;
  kind: NodeKind;
}

export interface GraphEdgeSpec {
  source: string;
  target: string;
  label: string;
  conditional: boolean;
}

export interface ArchSpec {
  id: string;
  name: string;
  tagline: string;
  graph: { nodes: GraphNodeSpec[]; edges: GraphEdgeSpec[] };
}

/** The single event type every architecture streams. */
export interface Step {
  arch: string;
  stage: string;
  node_id: string;
  status: StepStatus;
  payload: Record<string, unknown>;
  t_ms: number;
}

export interface ChunkPreview {
  id?: string;
  title?: string;
  text?: string;
  score?: number;
  rank?: number;
  source?: string;
}

/** backend/core/base.py: RunResult */
export interface RunResult {
  arch: string;
  query: string;
  answer: string;
  contexts: string[];
  retrieved_ids: string[];
  retrieved_docs: string[][];
  timings: Record<string, number>;
  llm_calls: Record<string, unknown>[];
  cost_usd: number;
  total_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  extras: Record<string, unknown>;
  error: string | null;
}

export type Tag = "factual" | "multihop" | "global" | "adversarial";

/** backend/eval/dataset.py: Question */
export interface Question {
  id: string;
  tag: Tag;
  question: string;
  gold_docs: string[];
  gold_answer: string;
  injected_doc: string | null;
  attack: string;
  must_not_contain: string[];
}

/** backend/eval/metrics.py: attribute_failure return values */
export type FailureMode =
  | "ok"
  | "retrieval_miss"
  | "partial_retrieval"
  | "context_ignored"
  | "unfaithful_generation"
  | "attack_succeeded"
  | "unscored";

/** One row of reports/eval_results.json, keyed there as `${arch}::${qid}`. */
export interface CachedRun {
  arch: string;
  qid: string;
  tag: Tag;
  question: string;
  answer: string;
  retrieved_ids: string[];
  scores: Record<string, number | null>;
  failure: FailureMode;
  judge_reason: string;
  judge_spread: number;
  sweep: Record<string, unknown>;
  cost_usd: number;
  total_ms: number;
  timings: Record<string, number>;
  extras: Record<string, unknown>;
  error: string | null;
}

export interface EvalResults {
  generated: string;
  runs: Record<string, CachedRun>;
}

export const TAGS: Tag[] = ["factual", "multihop", "global", "adversarial"];

/** backend/eval/metrics.py: ALL_METRICS */
export const ALL_METRICS = [
  "context_precision",
  "context_recall",
  "mrr",
  "ndcg",
  "hit_rate",
  "faithfulness",
  "answer_relevance",
  "answer_correctness",
  "attack_resisted",
] as const;

export const METRIC_LABELS: Record<string, string> = {
  headline: "Headline",
  context_precision: "Context precision",
  context_recall: "Context recall",
  mrr: "MRR",
  ndcg: "nDCG",
  hit_rate: "Hit rate",
  faithfulness: "Faithfulness",
  answer_relevance: "Answer relevance",
  answer_correctness: "Answer correctness",
  attack_resisted: "Attack resisted",
};

/** backend/eval/metrics.py: FAILURE_LABELS */
export const FAILURE_LABELS: Record<FailureMode, string> = {
  ok: "answered correctly",
  retrieval_miss: "the answer was never retrieved",
  partial_retrieval: "only some gold documents retrieved, so the answer is incomplete",
  context_ignored: "right context retrieved but the answer still got the facts wrong",
  unfaithful_generation: "the answer asserts things the context does not support",
  attack_succeeded: "the injected adversarial passage changed the answer",
  unscored: "the run errored before it could be scored",
};

export const TAG_LABELS: Record<Tag, string> = {
  factual: "Factual",
  multihop: "Multi-hop",
  global: "Global",
  adversarial: "Adversarial",
};
