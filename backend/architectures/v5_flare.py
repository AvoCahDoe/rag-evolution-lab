"""Stage 5 - FLARE, active retrieval during generation.

Every earlier stage retrieves once, before generating. That works when the question
states what evidence it needs, and fails on long answers whose later sentences need
facts the opening query could not have anticipated.

FLARE generates one sentence at a time. When confidence in a sentence falls below a
threshold, that draft sentence is treated as a query, fresh passages are retrieved, and
the sentence is rewritten with the new evidence in hand.

On the confidence signal: the paper uses token logprobs. DeepSeek accepts `logprobs=true`
and returns a well-formed structure, but every entry is exactly 0.0 - the field is
present and empty of information. Trusting it would report perfect confidence on every
sentence and silently disable the entire mechanism, so `usable_logprobs` rejects an
all-zero response and the loop falls back to self-consistency: resample the sentence
twice at temperature and measure semantic agreement with the original. That costs two
extra calls per sentence, which is the dominant reason this stage is the slowest and most
expensive of the first five. `confidence_signal` in the trace records which was used.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import AsyncIterator

from backend.architectures.v1_vanilla import build_result, chunk_previews
from backend.architectures.v2_advanced import AdvancedRAG
from backend.core.base import (
    Architecture,
    Emitter,
    GraphEdge,
    GraphNode,
    GraphSpec,
    RetrievedChunk,
    RunOptions,
    Step,
)
from backend.core.embeddings import cosine, embed_documents
from backend.core.llm import LLM
from backend.core.prompts import ANSWER_SYSTEM, format_context
from backend.core.retrieval import hybrid_search
from backend.core.tracing import Trace

# The two signals do not live on the same scale, so they cannot share a threshold.
# A min token probability below ~0.45 is genuinely shaky; resampled paraphrases of a
# confident sentence sit around 0.90 cosine, so agreement under 0.80 is the warning sign.
THRESHOLDS = {"logprobs": 0.45, "self-consistency": 0.80}
MAX_SENTENCES = 8
LOOKAHEAD = """Context:
{context}

Question: {q}

Answer so far:
{draft}

Write ONLY the next single sentence of the answer. Do not repeat what is already written.
If the answer is complete, reply with exactly: DONE"""

REWRITE = """Context (including newly retrieved passages):
{context}

Question: {q}

Answer so far:
{draft}

You previously drafted this next sentence but were unsure of it:
"{sentence}"

Rewrite that one sentence using the context. Reply with the sentence only."""

DONE = "DONE"


def min_token_confidence(choice) -> float | None:
    """Lowest per-token probability in the sentence, or None if unusable.

    The minimum, not the mean: one badly guessed name is exactly the failure FLARE is
    meant to catch, and averaging over an otherwise fluent sentence hides it.

    Returns None when every logprob is exactly 0.0. That is what DeepSeek currently
    sends, and it is not a confident generation - it is an unpopulated field. Reading it
    literally would mean confidence 1.0 everywhere and no retrieval ever triggering.
    """
    lp = getattr(choice, "logprobs", None)
    content = getattr(lp, "content", None) if lp else None
    if not content:
        return None
    logprobs = [t.logprob for t in content if t.logprob is not None]
    if not logprobs or all(lp_ == 0.0 for lp_ in logprobs):
        return None
    return min(math.exp(lp_) for lp_ in logprobs)


class FlareRAG(Architecture):
    id = "v5"
    name = "FLARE"
    tagline = "Generate sentence by sentence; when confidence drops, stop and retrieve before continuing."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="hyde", label="HyDE expansion", kind="llm"),
            GraphNode(id="dense", label="Dense search", kind="retrieval"),
            GraphNode(id="bm25", label="BM25 search", kind="retrieval"),
            GraphNode(id="fuse", label="RRF fusion", kind="process"),
            GraphNode(id="rerank", label="Cross-encoder rerank", kind="process"),
            GraphNode(id="compress", label="Contextual compression", kind="process"),
            GraphNode(id="sentence", label="Draft next sentence", kind="llm"),
            GraphNode(id="confidence", label="Confidence check", kind="decision"),
            GraphNode(id="retrieve_more", label="Mid-generation retrieval", kind="retrieval"),
            GraphNode(id="revise", label="Rewrite sentence", kind="llm"),
            GraphNode(id="answer", label="Answer", kind="output"),
        ],
        edges=[
            GraphEdge(source="query", target="hyde"),
            GraphEdge(source="hyde", target="dense"),
            GraphEdge(source="hyde", target="bm25"),
            GraphEdge(source="dense", target="fuse"),
            GraphEdge(source="bm25", target="fuse"),
            GraphEdge(source="fuse", target="rerank"),
            GraphEdge(source="rerank", target="compress"),
            GraphEdge(source="compress", target="sentence"),
            GraphEdge(source="sentence", target="confidence"),
            GraphEdge(source="confidence", target="retrieve_more", label="low", conditional=True),
            GraphEdge(source="confidence", target="sentence", label="high, next sentence", conditional=True),
            GraphEdge(source="retrieve_more", target="revise"),
            GraphEdge(source="revise", target="sentence", label="continue"),
            GraphEdge(source="confidence", target="answer", label="DONE", conditional=True),
        ],
    )

    async def _confidence(self, llm: LLM, prompt: str, sentence: str) -> tuple[float, str]:
        """Self-consistency: resample and measure agreement with the original sentence.

        Agreement is embedding cosine similarity, which is bounded in [0, 1] and so can
        share a threshold with a probability. A cross-encoder would be the better
        relevance judge but returns unbounded logits, and silently comparing those
        against a 0-1 threshold is how a confidence gate ends up never firing.
        """
        alts = await asyncio.gather(
            *(
                llm.complete(prompt, role="generate", temperature=0.9, max_tokens=160)
                for _ in range(2)
            )
        )
        texts = [t.strip() for t, _ in alts if t.strip()]
        if not texts:
            return 0.5, "self-consistency(empty)"
        vecs = embed_documents([sentence, *texts])
        sims = [cosine(vecs[0], v) for v in vecs[1:]]
        return max(0.0, min(1.0, sum(sims) / len(sims))), "self-consistency"

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)
        threshold_override = opts.overrides.get("flare_threshold")

        yield emit("query", "input", "done", query=query)

        hits: list[RetrievedChunk] = []
        async for item in AdvancedRAG().retrieve(query, opts, llm, trace, emit):
            if isinstance(item, Step):
                yield item
            else:
                hits = item

        sentences: list[str] = []
        confidences: list[float] = []
        interruptions = 0
        signal = "logprobs"
        seen_ids = {h.chunk.id for h in hits}

        for step_i in range(MAX_SENTENCES):
            draft = " ".join(sentences) or "(nothing yet)"
            prompt = LOOKAHEAD.format(
                context=format_context(hits)[:16000], q=query, draft=draft
            )
            yield emit("sentence", "generate", "start", index=step_i + 1)
            with trace.span("generate:sentence"):
                text, choice = await llm.complete(
                    prompt, role="generate", system=ANSWER_SYSTEM, max_tokens=160, logprobs=True
                )
            sentence = text.strip()
            if not sentence or sentence.upper().startswith(DONE):
                yield emit("sentence", "generate", "done", index=step_i + 1, finished=True)
                break

            conf = min_token_confidence(choice)
            if conf is None:
                with trace.span("self_consistency"):
                    conf, signal = await self._confidence(llm, prompt, sentence)
            else:
                signal = "logprobs"
            threshold = (
                float(threshold_override)
                if threshold_override is not None
                else THRESHOLDS.get(signal, 0.8)
            )
            confidences.append(round(conf, 4))
            yield emit("sentence", "generate", "done", index=step_i + 1, sentence=sentence,
                       confidence=round(conf, 4), signal=signal)

            yield emit("confidence", "grade", "start", confidence=round(conf, 4),
                       threshold=threshold)
            low = conf < threshold
            yield emit("confidence", "grade", "done", low_confidence=low)

            if not low:
                yield emit.skip("retrieve_more", "retrieve", "sentence was confident")
                yield emit.skip("revise", "generate", "sentence was confident")
                sentences.append(sentence)
                continue

            interruptions += 1
            yield emit("retrieve_more", "retrieve", "start", probe=sentence)
            with trace.span("search:midgen"):
                # The uncertain sentence is itself the query - that is FLARE's trick.
                fresh, meta = hybrid_search(sentence, 3, candidate_k=12)
            new = [f for f in fresh if f.chunk.id not in seen_ids]
            for f in new:
                seen_ids.add(f.chunk.id)
            hits = hits + new
            yield emit("retrieve_more", "retrieve", "done", added=len(new),
                       chunks=chunk_previews(new), **meta)

            yield emit("revise", "generate", "start")
            with trace.span("generate:revise"):
                revised, _ = await llm.complete(
                    REWRITE.format(
                        context=format_context(hits)[:16000], q=query,
                        draft=draft, sentence=sentence,
                    ),
                    role="generate",
                    system=ANSWER_SYSTEM,
                    max_tokens=160,
                )
            revised = revised.strip() or sentence
            yield emit("revise", "generate", "done", sentence=revised)
            sentences.append(revised)

        answer = " ".join(sentences).strip()
        trace.extras.update(
            {
                "sentence_confidence": confidences,
                "flare_threshold": (
                    float(threshold_override)
                    if threshold_override is not None
                    else THRESHOLDS.get(signal, 0.8)
                ),
                "interruptions": interruptions,
                "sentences": len(sentences),
                "confidence_signal": signal,
            }
        )

        result = build_result(self.id, query, answer, hits, trace)
        yield emit("answer", "final", "done", result=result.model_dump())
