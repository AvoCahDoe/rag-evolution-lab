"""Stage 2 - Advanced RAG.

Fixes the retrieval failures v1's single dense query cannot: wording mismatch between
question and corpus (HyDE + BM25), and correct-but-badly-ordered candidates (cross-encoder
rerank). Still one straight-through pipeline - nothing here can notice that retrieval
went wrong, which is what stage 3 exists for.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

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
from backend.core.embeddings import backend_name
from backend.core.llm import LLM
from backend.core.prompts import ANSWER_SYSTEM, answer_prompt
from backend.core.retrieval import bm25_search, compress, dense_search, rerank_chunks, rrf_fuse
from backend.core.tracing import Trace
from backend.architectures.v1_vanilla import build_result, chunk_previews, inject_poison

HYDE_PROMPT = """Write a short encyclopaedic paragraph that would directly answer this question.
Invent plausible specifics if you are unsure - this text is used only as a search probe,
never shown to anyone, so being wrong is acceptable but being vague is not.

Question: {q}

Paragraph:"""

CANDIDATE_K = 20


class AdvancedRAG(Architecture):
    id = "v2"
    name = "Advanced RAG"
    tagline = "HyDE query expansion, hybrid dense+BM25 fusion, cross-encoder rerank, compression."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="hyde", label="HyDE expansion", kind="llm"),
            GraphNode(id="dense", label="Dense search", kind="retrieval"),
            GraphNode(id="bm25", label="BM25 search", kind="retrieval"),
            GraphNode(id="fuse", label="RRF fusion", kind="process"),
            GraphNode(id="rerank", label="Cross-encoder rerank", kind="process"),
            GraphNode(id="compress", label="Contextual compression", kind="process"),
            GraphNode(id="generate", label="Generate", kind="llm"),
            GraphNode(id="answer", label="Answer", kind="output"),
        ],
        edges=[
            GraphEdge(source="query", target="hyde"),
            GraphEdge(source="hyde", target="dense", label="hypothetical doc"),
            GraphEdge(source="query", target="bm25", label="raw terms"),
            GraphEdge(source="dense", target="fuse"),
            GraphEdge(source="bm25", target="fuse"),
            GraphEdge(source="fuse", target="rerank"),
            GraphEdge(source="rerank", target="compress"),
            GraphEdge(source="compress", target="generate"),
            GraphEdge(source="generate", target="answer"),
        ],
    )

    async def retrieve(
        self, query: str, opts: RunOptions, llm: LLM, trace: Trace, emit: Emitter
    ) -> AsyncIterator[Step | list[RetrievedChunk]]:
        """Shared by v3, v4 and v5, which reuse this retriever and add logic around it.

        Yields Steps, then finally the retrieved chunk list.
        """
        yield emit("hyde", "rewrite", "start")
        hyde, _ = await llm.complete(
            HYDE_PROMPT.format(q=query), role="rewrite", temperature=0.3, max_tokens=220
        )
        probe = f"{query}\n{hyde}".strip() if hyde else query
        yield emit("hyde", "rewrite", "done", hypothetical=hyde[:600])

        yield emit("dense", "retrieve", "start", k=CANDIDATE_K)
        with trace.span("search:dense"):
            # The HyDE paragraph is the dense probe; the raw question stays for BM25,
            # because invented specifics would poison exact-term matching.
            dense = dense_search(probe, CANDIDATE_K)
        yield emit("dense", "retrieve", "done", n=len(dense), embedder=backend_name())

        yield emit("bm25", "retrieve", "start", k=CANDIDATE_K)
        with trace.span("search:bm25"):
            lexical = bm25_search(query, CANDIDATE_K)
        yield emit("bm25", "retrieve", "done", n=len(lexical))

        yield emit("fuse", "retrieve", "start")
        with trace.span("fuse"):
            fused = rrf_fuse([dense, lexical], CANDIDATE_K)
        yield emit("fuse", "retrieve", "done", n=len(fused))

        yield emit("rerank", "rerank", "start", candidates=len(fused))
        with trace.span("rerank"):
            top, backend = rerank_chunks(query, fused, opts.top_k)
        trace.extras["reranker"] = backend
        yield emit("rerank", "rerank", "done", backend=backend, chunks=chunk_previews(top))

        if opts.injected_doc:
            top = inject_poison(top, opts.injected_doc)

        yield emit("compress", "augment", "start")
        with trace.span("compress"):
            before = sum(len(c.chunk.text) for c in top)
            top = compress(query, top)
            after = sum(len(c.chunk.text) for c in top)
        yield emit("compress", "augment", "done", chars_before=before, chars_after=after,
                   ratio=round(after / before, 3) if before else 1.0)

        yield top

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)

        yield emit("query", "input", "done", query=query)

        hits: list[RetrievedChunk] = []
        async for item in self.retrieve(query, opts, llm, trace, emit):
            if isinstance(item, Step):
                yield item
            else:
                hits = item

        yield emit("generate", "generate", "start")
        answer = ""
        prompt = answer_prompt(query, hits)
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
