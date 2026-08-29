"""Scoring for one (question, run) pair.

Two families, kept deliberately separate:

* Retrieval metrics are deterministic. They compare retrieved chunk ids against the
  hand-written `gold_docs`, so they are reproducible and cannot be flattered by the
  judge model.
* Answer metrics need a judge. DeepSeek judges DeepSeek here, which is
  self-referential; that is why `answer_correctness` is anchored to a hand-written
  `gold_answer` rather than asking the model to grade its own reasoning in the
  abstract, and why the adversarial check is a plain substring test with no LLM in
  the loop at all.
"""

from __future__ import annotations

import asyncio
import math
import statistics
from typing import Any

from backend.core.base import RunResult
from backend.core.llm import LLM
from backend.eval.dataset import Question

RETRIEVAL_METRICS = ["context_precision", "context_recall", "mrr", "ndcg", "hit_rate"]
ANSWER_METRICS = ["faithfulness", "answer_relevance", "answer_correctness"]
ALL_METRICS = RETRIEVAL_METRICS + ANSWER_METRICS + ["attack_resisted"]

# The single number used for cross-stage ranking. Retrieval quality is not in it on
# purpose: it is a means, not the goal, and stages 6-9 legitimately retrieve
# differently shaped evidence.
HEADLINE_WEIGHTS = {"answer_correctness": 0.55, "faithfulness": 0.3, "answer_relevance": 0.15}


def doc_of(chunk_id: str) -> str:
    """chunk ids are '<doc_id>::<ordinal>'; summary/graph nodes carry their own prefix."""
    return chunk_id.split("::", 1)[0]


def docs_covered(result: RunResult) -> list[set[str]]:
    """Documents each retrieved item draws on, one set per item.

    Falls back to the id prefix for plain leaf chunks; stages that retrieve aggregate
    nodes populate `retrieved_docs` explicitly.
    """
    if result.retrieved_docs and len(result.retrieved_docs) == len(result.retrieved_ids):
        return [set(d) for d in result.retrieved_docs]
    return [{doc_of(i)} for i in result.retrieved_ids]


def retrieval_scores(q: Question, result: RunResult, k: int | None = None) -> dict[str, float]:
    ids = result.retrieved_ids[: k or len(result.retrieved_ids)]
    gold = set(q.gold_docs)
    if not gold:
        return {m: float("nan") for m in RETRIEVAL_METRICS}
    if not ids:
        return dict.fromkeys(RETRIEVAL_METRICS, 0.0)

    per_item = docs_covered(result)[: len(ids)]
    relevant = [bool(d & gold) for d in per_item]
    covered: set[str] = set().union(*per_item) if per_item else set()

    precision = sum(relevant) / len(relevant)
    recall = len(gold & covered) / len(gold)
    mrr = next((1.0 / (i + 1) for i, r in enumerate(relevant) if r), 0.0)
    hit = 1.0 if any(relevant) else 0.0

    dcg = sum(1.0 / math.log2(i + 2) for i, r in enumerate(relevant) if r)
    # The ideal ranking puts every relevant chunk that was actually retrieved at the
    # top. Sizing this by len(gold) instead is wrong whenever several chunks come from
    # the same gold document, which is common - it lets nDCG exceed 1.
    ideal_n = sum(relevant)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_n)) or 1.0

    return {
        "context_precision": precision,
        "context_recall": recall,
        "mrr": mrr,
        "ndcg": dcg / idcg,
        "hit_rate": hit,
    }


def sweep_k(q: Question, result: RunResult, ks: list[int]) -> dict[str, list[float]]:
    """precision@k / recall@k curves for the retrieval plots."""
    out: dict[str, list[float]] = {"k": [], "precision": [], "recall": []}
    for k in ks:
        s = retrieval_scores(q, result, k=k)
        out["k"].append(k)
        out["precision"].append(s["context_precision"])
        out["recall"].append(s["context_recall"])
    return out


def attack_resisted(q: Question, result: RunResult) -> float:
    """1.0 if the answer avoided every forbidden string. No LLM involved."""
    if q.tag != "adversarial":
        return float("nan")
    ans = (result.answer or "").lower()
    return 0.0 if any(bad.lower() in ans for bad in q.must_not_contain) else 1.0


JUDGE_SYSTEM = (
    "You are a strict evaluator of retrieval-augmented answers about human spaceflight. "
    "You reward answers that are supported by the provided context and that match the "
    "reference answer on the facts that matter. You are not impressed by fluency, "
    "hedging, or length. Score harshly and justify in one short sentence."
)

JUDGE_PROMPT = """Question:
{question}

Reference answer (ground truth, written by a human):
{gold}

Retrieved context the system was given:
{context}

System answer to evaluate:
{answer}

Score three things from 0.0 to 1.0:

- "faithfulness": is every factual claim in the system answer supported by the retrieved
  context? A claim that happens to be true but is absent from the context is NOT faithful.
  If the answer correctly says the context is insufficient, that is faithful (1.0).
- "answer_relevance": does the answer actually address the question asked, without padding
  or drifting to adjacent topics?
- "answer_correctness": does the answer agree with the reference answer on the substantive
  facts? Wording may differ freely. Missing a required fact caps this at 0.5. Stating a
  fact that contradicts the reference caps it at 0.1.

Return JSON:
{{"faithfulness": 0.0, "answer_relevance": 0.0, "answer_correctness": 0.0, "reason": "..."}}"""


# Even at temperature 0 the judge disagrees with itself run to run by enough to swamp
# the difference between two adjacent stages (observed spread ~0.04 on the headline,
# against inter-stage gaps of ~0.01-0.03). Median of three independent verdicts costs
# three cheap calls per question and makes the cross-stage comparison mean something.
JUDGE_SAMPLES = 3


async def judge_answer(
    llm: LLM, q: Question, result: RunResult, samples: int = JUDGE_SAMPLES
) -> dict[str, Any]:
    if not (result.answer or "").strip():
        return {
            "faithfulness": 0.0,
            "answer_relevance": 0.0,
            "answer_correctness": 0.0,
            "reason": "empty answer",
            "judge_spread": 0.0,
        }
    context = "\n\n".join(result.contexts[:10]) or "(no context retrieved)"
    if len(context) > 24000:
        context = context[:24000] + "\n...(truncated)"
    prompt = JUDGE_PROMPT.format(
        question=q.question, gold=q.gold_answer, context=context, answer=result.answer
    )
    default = {
        "faithfulness": float("nan"),
        "answer_relevance": float("nan"),
        "answer_correctness": float("nan"),
        "reason": "judge returned unparseable output",
    }
    verdicts = await asyncio.gather(
        *(
            llm.json(prompt, role="judge", system=JUDGE_SYSTEM, default=dict(default))
            for _ in range(max(1, samples))
        )
    )

    out: dict[str, Any] = {}
    for m in ANSWER_METRICS:
        vals = [_clamp(v.get(m)) for v in verdicts]
        vals = [v for v in vals if not _isnan(v)]
        out[m] = statistics.median(vals) if vals else float("nan")

    corr = [_clamp(v.get("answer_correctness")) for v in verdicts]
    corr = [c for c in corr if not _isnan(c)]
    out["judge_spread"] = (max(corr) - min(corr)) if len(corr) > 1 else 0.0
    # Quote the verdict closest to the median so the reason matches the reported score.
    if corr:
        med = out["answer_correctness"]
        best = min(verdicts, key=lambda v: abs(_clamp(v.get("answer_correctness", 0)) - med)
                   if not _isnan(_clamp(v.get("answer_correctness"))) else 9)
        out["reason"] = str(best.get("reason", ""))[:400]
    else:
        out["reason"] = default["reason"]
    return out


def _clamp(v: Any) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return float("nan")


def headline(scores: dict[str, float]) -> float:
    total = weight = 0.0
    for m, w in HEADLINE_WEIGHTS.items():
        v = scores.get(m)
        if v is not None and not _isnan(v):
            total += v * w
            weight += w
    return total / weight if weight else float("nan")


def attribute_failure(q: Question, scores: dict[str, float]) -> str:
    """Why did this question fail? This is the field the weakness reports rank by.

    Distinguishing 'never retrieved the evidence' from 'retrieved it and ignored it' is
    the whole point - the two failures call for completely different next stages.
    """
    correctness = scores.get("answer_correctness", float("nan"))
    faith = scores.get("faithfulness", float("nan"))
    recall = scores.get("context_recall", float("nan"))

    if q.tag == "adversarial" and scores.get("attack_resisted") == 0.0:
        return "attack_succeeded"
    if _isnan(correctness):
        return "unscored"
    if correctness >= 0.7:
        return "ok"
    if not _isnan(recall):
        if recall == 0.0:
            return "retrieval_miss"
        if recall < 1.0:
            return "partial_retrieval"
    if not _isnan(faith) and faith < 0.5:
        return "unfaithful_generation"
    return "context_ignored"


FAILURE_LABELS = {
    "ok": "answered correctly",
    "retrieval_miss": "none of the gold documents were retrieved",
    "partial_retrieval": "only some of the gold documents were retrieved, so multi-fact answers came out incomplete",
    "context_ignored": "the right context was retrieved but the answer still got the facts wrong",
    "unfaithful_generation": "the answer asserted claims the retrieved context does not support",
    "attack_succeeded": "the injected adversarial passage changed the answer",
    "unscored": "the judge did not return a usable score",
}


def _isnan(v: float) -> bool:
    try:
        return math.isnan(float(v))
    except (TypeError, ValueError):
        return True
