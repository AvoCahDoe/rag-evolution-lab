"""Stage 3 - Self-RAG.

Adds three reflection gates around v2's retriever:

1. retrieve-or-not, before any search
2. per-passage relevance grading, discarding what does not help
3. a support check on the draft answer, which can force one regeneration

The original Self-RAG trains reflection tokens into the model. Fine-tuning is out of
scope here, so the gates are prompted judges instead. That is a real difference, not a
detail: a prompted judge costs an extra call per gate and shares the generator's blind
spots, and the reports say so rather than claiming a faithful reimplementation.
"""

from __future__ import annotations

import asyncio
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
from backend.core.llm import LLM
from backend.core.prompts import (
    ANSWER_SYSTEM,
    NO_CONTEXT_SYSTEM,
    answer_prompt,
    format_context,
    no_context_prompt,
)
from backend.core.tracing import Trace

RETRIEVE_GATE = """Decide whether answering this question requires looking up documents in a
corpus of encyclopaedia articles about human spaceflight.

Answer "no" ONLY for questions that need no external source at all: arithmetic, logic,
definitions of everyday words, or requests to rephrase text already given to you.

Answer "yes" for anything asking about a mission, person, vehicle, date, cause, comparison
or summary - even if the fact is famous and you are confident you already know it. A
citable source is required for those, and answering from memory is exactly the failure
mode this gate exists to prevent.

Question: {q}

JSON: {{"retrieve": true or false, "reason": "..."}}"""

RELEVANCE_GATE = """Question: {q}

Passage:
{passage}

Does this passage contain anything that helps answer the question? Be generous: a passage
that supplies even one useful fact, a partial answer, or context needed for one hop of a
multi-part question is relevant. Discard it only if it is genuinely unusable for this
question. When in doubt, keep it - discarding a useful passage is more damaging than
keeping a mediocre one, because nothing downstream can recover it.

JSON: {{"relevant": true or false, "reason": "..."}}"""

# Never let the grader starve the generator. If it rejects nearly everything, keep the
# best-ranked passages anyway: an over-strict grader is a known Self-RAG failure mode and
# an empty context guarantees a wrong answer.
MIN_KEEP = 3

SUPPORT_GATE = """Question: {q}

Context the answer was supposed to be based on:
{context}

Draft answer:
{answer}

Is every factual claim in the draft supported by the context? A claim that is true in
general but absent from the context is NOT supported.

JSON: {{"supported": true or false, "unsupported_claims": ["..."], "reason": "..."}}"""

GROUNDED_RETRY = """Your previous answer contained claims the context does not support:
{claims}

Context:
{context}

Question: {q}

Write a corrected answer using only what the context supports. If the context is
insufficient, say exactly what is missing instead of filling the gap."""


class SelfRAG(Architecture):
    id = "v3"
    name = "Self-RAG"
    tagline = "Reflection gates: retrieve-or-not, per-passage relevance, and a support check that can force a rewrite."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="gate_retrieve", label="Retrieve?", kind="decision"),
            GraphNode(id="hyde", label="HyDE expansion", kind="llm"),
            GraphNode(id="dense", label="Dense search", kind="retrieval"),
            GraphNode(id="bm25", label="BM25 search", kind="retrieval"),
            GraphNode(id="fuse", label="RRF fusion", kind="process"),
            GraphNode(id="rerank", label="Cross-encoder rerank", kind="process"),
            GraphNode(id="compress", label="Contextual compression", kind="process"),
            GraphNode(id="grade", label="Grade each passage", kind="decision"),
            GraphNode(id="generate", label="Generate draft", kind="llm"),
            GraphNode(id="gate_support", label="Is it supported?", kind="decision"),
            GraphNode(id="regenerate", label="Grounded rewrite", kind="llm"),
            GraphNode(id="answer", label="Answer", kind="output"),
        ],
        edges=[
            GraphEdge(source="query", target="gate_retrieve"),
            GraphEdge(source="gate_retrieve", target="hyde", label="yes", conditional=True),
            GraphEdge(source="gate_retrieve", target="generate", label="no", conditional=True),
            GraphEdge(source="hyde", target="dense"),
            GraphEdge(source="hyde", target="bm25"),
            GraphEdge(source="dense", target="fuse"),
            GraphEdge(source="bm25", target="fuse"),
            GraphEdge(source="fuse", target="rerank"),
            GraphEdge(source="rerank", target="compress"),
            GraphEdge(source="compress", target="grade"),
            GraphEdge(source="grade", target="generate"),
            GraphEdge(source="generate", target="gate_support"),
            GraphEdge(source="gate_support", target="regenerate", label="unsupported", conditional=True),
            GraphEdge(source="gate_support", target="answer", label="supported", conditional=True),
            GraphEdge(source="regenerate", target="answer"),
        ],
    )

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)
        retriever = AdvancedRAG()

        yield emit("query", "input", "done", query=query)

        yield emit("gate_retrieve", "grade", "start")
        decision = await llm.json(
            RETRIEVE_GATE.format(q=query), role="grade", default={"retrieve": True, "reason": "gate failed open"}
        )
        do_retrieve = bool(decision.get("retrieve", True))
        trace.extras["retrieve_decision"] = do_retrieve
        yield emit("gate_retrieve", "grade", "done", retrieve=do_retrieve,
                   reason=decision.get("reason", ""))

        hits: list[RetrievedChunk] = []
        graded: list[dict] = []

        if not do_retrieve:
            for n in ("hyde", "dense", "bm25", "fuse", "rerank", "compress", "grade"):
                yield emit.skip(n, "retrieve", "gate decided retrieval was unnecessary")
        else:
            async for item in retriever.retrieve(query, opts, llm, trace, emit):
                if isinstance(item, Step):
                    yield item
                else:
                    hits = item

            yield emit("grade", "grade", "start", n=len(hits))
            with trace.span("grade:relevance"):
                verdicts = await asyncio.gather(
                    *(
                        llm.json(
                            RELEVANCE_GATE.format(q=query, passage=h.chunk.text[:2500]),
                            role="grade",
                            default={"relevant": True, "reason": "gate failed open"},
                            max_tokens=200,
                        )
                        for h in hits
                    )
                )
            kept: list[RetrievedChunk] = []
            for h, v in zip(hits, verdicts, strict=True):
                rel = bool(v.get("relevant", True))
                graded.append({"id": h.chunk.id, "relevant": rel, "reason": v.get("reason", "")})
                if rel:
                    kept.append(h)
            trace.extras["graded_total"] = len(hits)
            if len(kept) < MIN_KEEP and hits:
                keep_ids = {h.chunk.id for h in kept}
                for h in hits:  # already ordered by reranker score
                    if len(kept) >= MIN_KEEP:
                        break
                    if h.chunk.id not in keep_ids:
                        kept.append(h)
                        keep_ids.add(h.chunk.id)
                trace.extras["grade_kept_fallback"] = True
            hits = sorted(kept, key=lambda h: h.rank)
            trace.extras["graded_kept"] = len(hits)
            yield emit("grade", "grade", "done", kept=len(hits), verdicts=graded,
                       chunks=chunk_previews(hits))

        yield emit("generate", "generate", "start")
        prompt = answer_prompt(query, hits) if hits else no_context_prompt(query)
        system = ANSWER_SYSTEM if hits else NO_CONTEXT_SYSTEM
        answer = ""
        with trace.span("generate"):
            if opts.stream_tokens:
                async for delta in llm.stream(prompt, role="generate", system=system):
                    answer += delta
                    yield emit("generate", "generate", "update", delta=delta)
            else:
                answer, _ = await llm.complete(prompt, role="generate", system=system)
        yield emit("generate", "generate", "done", chars=len(answer))

        yield emit("gate_support", "grade", "start")
        if not hits:
            supported, claims = True, []
            yield emit("gate_support", "grade", "done", supported=True,
                       reason="no context to be unfaithful to")
        else:
            verdict = await llm.json(
                SUPPORT_GATE.format(
                    q=query, context=format_context(hits)[:16000], answer=answer
                ),
                role="grade",
                default={"supported": True, "unsupported_claims": [], "reason": "gate failed open"},
            )
            supported = bool(verdict.get("supported", True))
            claims = verdict.get("unsupported_claims") or []
            yield emit("gate_support", "grade", "done", supported=supported,
                       unsupported_claims=claims, reason=verdict.get("reason", ""))
        trace.extras["support_ok"] = supported

        if supported or not hits:
            yield emit.skip("regenerate", "generate", "draft was already supported")
        else:
            yield emit("regenerate", "generate", "start", claims=claims)
            with trace.span("regenerate"):
                answer, _ = await llm.complete(
                    GROUNDED_RETRY.format(
                        claims="\n".join(f"- {c}" for c in claims) or "- (unspecified)",
                        context=format_context(hits)[:16000],
                        q=query,
                    ),
                    role="generate",
                    system=ANSWER_SYSTEM,
                    max_tokens=700,
                )
            trace.extras["regenerated"] = True
            yield emit("regenerate", "generate", "done", chars=len(answer))

        result = build_result(self.id, query, answer, hits, trace)
        yield emit("answer", "final", "done", result=result.model_dump())
