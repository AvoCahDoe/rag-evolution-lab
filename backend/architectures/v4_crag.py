"""Stage 4 - Corrective RAG.

v3 can tell that retrieval went wrong but has no way to do anything about it. CRAG adds
the missing action: a retrieval evaluator that labels the whole retrieval
correct / ambiguous / incorrect, and a correction branch that decomposes passages into
knowledge strips, keeps only the strips that bear on the question, and reaches outside
the corpus when the corpus clearly does not contain the answer.

With no Tavily key the external branch is a no-op and correction degrades to strip
filtering. `web_used` in the trace records which actually happened.
"""

from __future__ import annotations

import asyncio
import re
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
from backend.core.prompts import ANSWER_SYSTEM, answer_prompt
from backend.core.search import provider
from backend.core.tracing import Trace

EVALUATOR = """Question: {q}

Retrieved passages:
{passages}

Judge the retrieval as a whole:

- "correct": the passages together contain everything needed to answer fully.
- "ambiguous": they contain part of what is needed, but something required is missing.
- "incorrect": they do not contain what is needed at all.

Also give a confidence from 0.0 to 1.0 that the question can be answered from these
passages alone.

JSON: {{"label": "correct|ambiguous|incorrect", "confidence": 0.0, "missing": "what is missing, or empty", "reason": "..."}}"""

STRIP_FILTER = """Question: {q}

Numbered statements extracted from retrieved passages:
{strips}

Return the numbers of the statements that carry information needed to answer the question.
Drop everything else. Keep a statement if it supplies any needed fact, even partially.

JSON: {{"keep": [1, 2, 3]}}"""

WEB_QUERY = """Question: {q}
Missing information: {missing}

Write one short web search query that would find the missing information. Return only the
query text.

JSON: {{"query": "..."}}"""

CONFIDENCE_FLOOR = 0.6


def to_strips(chunks: list[RetrievedChunk]) -> list[tuple[int, str, RetrievedChunk]]:
    """Split passages into sentence-level knowledge strips.

    CRAG's point is that a passage is rarely uniformly useful - filtering at passage
    granularity keeps a lot of distracting text that the generator then has to ignore.
    """
    strips: list[tuple[int, str, RetrievedChunk]] = []
    n = 0
    for rc in chunks:
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z(0-9])", rc.chunk.text):
            s = sent.strip()
            if len(s) < 40:  # fragments and headings carry no standalone fact
                continue
            n += 1
            strips.append((n, s, rc))
    return strips


class CorrectiveRAG(Architecture):
    id = "v4"
    name = "Corrective RAG"
    tagline = "Grade the whole retrieval, then act: strip filtering, and web fallback when the corpus falls short."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="hyde", label="HyDE expansion", kind="llm"),
            GraphNode(id="dense", label="Dense search", kind="retrieval"),
            GraphNode(id="bm25", label="BM25 search", kind="retrieval"),
            GraphNode(id="fuse", label="RRF fusion", kind="process"),
            GraphNode(id="rerank", label="Cross-encoder rerank", kind="process"),
            GraphNode(id="compress", label="Contextual compression", kind="process"),
            GraphNode(id="evaluate", label="Retrieval evaluator", kind="decision"),
            GraphNode(id="strips", label="Knowledge strips", kind="process"),
            GraphNode(id="web", label="Web fallback", kind="tool"),
            GraphNode(id="generate", label="Generate", kind="llm"),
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
            GraphEdge(source="compress", target="evaluate"),
            GraphEdge(source="evaluate", target="generate", label="correct", conditional=True),
            GraphEdge(source="evaluate", target="strips", label="ambiguous", conditional=True),
            GraphEdge(source="evaluate", target="web", label="incorrect", conditional=True),
            GraphEdge(source="strips", target="generate"),
            GraphEdge(source="web", target="generate"),
            GraphEdge(source="generate", target="answer"),
        ],
    )

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)

        yield emit("query", "input", "done", query=query)

        hits: list[RetrievedChunk] = []
        async for item in AdvancedRAG().retrieve(query, opts, llm, trace, emit):
            if isinstance(item, Step):
                yield item
            else:
                hits = item

        yield emit("evaluate", "grade", "start", n=len(hits))
        verdict = await llm.json(
            EVALUATOR.format(
                q=query,
                passages="\n\n".join(
                    f"[{i + 1}] {h.chunk.title}: {h.chunk.text[:1200]}" for i, h in enumerate(hits)
                ) or "(nothing retrieved)",
            ),
            role="grade",
            default={"label": "ambiguous", "confidence": 0.5, "missing": "", "reason": "evaluator failed open"},
        )
        label = str(verdict.get("label", "ambiguous")).lower()
        if label not in {"correct", "ambiguous", "incorrect"}:
            label = "ambiguous"
        confidence = float(verdict.get("confidence") or 0.0)
        missing = str(verdict.get("missing", ""))
        corrective = label != "correct" or confidence < CONFIDENCE_FLOOR

        trace.extras["grade_label"] = label
        trace.extras["grade_confidence"] = confidence
        trace.extras["correction_triggered"] = corrective
        yield emit("evaluate", "grade", "done", label=label, confidence=confidence,
                   missing=missing, corrective=corrective, reason=verdict.get("reason", ""))

        if not corrective:
            yield emit.skip("strips", "correct", "retrieval graded correct")
            yield emit.skip("web", "correct", "retrieval graded correct")
        else:
            yield emit("strips", "correct", "start")
            strips = to_strips(hits)
            kept_strips = strips
            if strips:
                sel = await llm.json(
                    STRIP_FILTER.format(
                        q=query,
                        strips="\n".join(f"{i}. {s}" for i, s, _ in strips[:120]),
                    ),
                    role="grade",
                    default={"keep": [i for i, _, _ in strips]},
                    max_tokens=500,
                )
                keep = {int(x) for x in sel.get("keep", []) if str(x).isdigit()}
                if keep:
                    kept_strips = [s for s in strips if s[0] in keep]
            # Rebuild one chunk per source document from its surviving strips, so
            # provenance (and therefore the retrieval metrics) stays intact.
            by_chunk: dict[str, list[str]] = {}
            origin: dict[str, RetrievedChunk] = {}
            for _, text, rc in kept_strips:
                by_chunk.setdefault(rc.chunk.id, []).append(text)
                origin[rc.chunk.id] = rc
            rebuilt = [
                RetrievedChunk(
                    chunk=origin[cid].chunk.model_copy(update={"text": " ".join(texts)}),
                    score=origin[cid].score,
                    rank=origin[cid].rank,
                    source="strip",
                )
                for cid, texts in by_chunk.items()
            ]
            if rebuilt:
                hits = sorted(rebuilt, key=lambda h: h.rank)
            trace.extras["strips_total"] = len(strips)
            trace.extras["strips_kept"] = len(kept_strips)
            yield emit("strips", "correct", "done", total=len(strips), kept=len(kept_strips),
                       chunks=chunk_previews(hits))

            search = provider()
            trace.extras["web_provider"] = search.name
            if label == "incorrect" and search.name != "none":
                yield emit("web", "correct", "start", provider=search.name)
                q = await llm.json(
                    WEB_QUERY.format(q=query, missing=missing or "the answer"),
                    role="rewrite",
                    default={"query": query},
                    max_tokens=120,
                )
                with trace.span("web_search"):
                    web_hits = await asyncio.to_thread(search.search, str(q.get("query", query)), 3)
                hits = hits + web_hits
                trace.extras["web_used"] = bool(web_hits)
                yield emit("web", "correct", "done", n=len(web_hits),
                           query=q.get("query", query), chunks=chunk_previews(web_hits))
            else:
                trace.extras["web_used"] = False
                reason = ("no web provider configured" if search.name == "none"
                          else f"retrieval graded {label}, not incorrect")
                yield emit.skip("web", "correct", reason)

        yield emit("generate", "generate", "start")
        prompt = answer_prompt(query, hits)
        answer = ""
        with trace.span("generate"):
            if opts.stream_tokens:
                async for delta in llm.stream(prompt, role="generate", system=ANSWER_SYSTEM):
                    answer += delta
                    yield emit("generate", "generate", "update", delta=delta)
            else:
                answer, _ = await llm.complete(prompt, role="generate", system=ANSWER_SYSTEM)
        yield emit("generate", "generate", "done", chars=len(answer))

        result = build_result(self.id, query, answer, hits, trace)
        yield emit("answer", "final", "done", result=result.model_dump())
