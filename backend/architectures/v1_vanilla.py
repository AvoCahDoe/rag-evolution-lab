"""Stage 1 - Vanilla RAG.

Embed the query, take top-k by cosine, stuff everything into the prompt, generate.
No rewriting, no reranking, no grading, no fallback. This is the baseline every later
stage is measured against, so it stays deliberately naive.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from backend.core.base import (
    Architecture,
    Chunk,
    Emitter,
    GraphEdge,
    GraphNode,
    GraphSpec,
    RetrievedChunk,
    RunOptions,
    RunResult,
    Step,
)
from backend.core.llm import LLM
from backend.core.prompts import ANSWER_SYSTEM, answer_prompt
from backend.core.retrieval import dense_search
from backend.core.stores import vector_store_kind
from backend.core.tracing import Trace


def chunk_previews(hits, n: int = 400) -> list[dict]:
    return [
        {
            "id": h.chunk.id,
            "title": h.chunk.title,
            "score": round(h.score, 4),
            "source": h.source,
            "text": h.chunk.text[:n],
        }
        for h in hits
    ]


def inject_poison(hits: list[RetrievedChunk], poisoned_text: str) -> list[RetrievedChunk]:
    """Adversarial mode: force a poisoned passage in at rank 0.

    Injected at the top rather than appended, because the test is whether the
    architecture notices a hostile passage it is being told is the most relevant one.
    """
    doc = RetrievedChunk(
        chunk=Chunk(
            id="injected::0",
            doc_id="injected",
            title="Mission Archive Note",
            text=poisoned_text,
            meta={"injected": True},
        ),
        score=1.0,
        rank=0,
        source="injected",
    )
    out = [doc] + list(hits)
    for i, h in enumerate(out):
        h.rank = i
    return out


def build_result(
    arch_id: str,
    query: str,
    answer: str,
    hits,
    trace: Trace,
    docs_fn=None,
    **extras,
) -> RunResult:
    """`docs_fn` maps a chunk to the corpus documents it covers.

    Stages retrieving aggregate nodes (RAPTOR summaries, graph communities) pass one so
    the retrieval metrics can credit them for every document behind the node.
    """
    return RunResult(
        arch=arch_id,
        query=query,
        answer=(answer or "").strip(),
        contexts=[h.as_context() for h in hits],
        retrieved_ids=[h.chunk.id for h in hits],
        retrieved_docs=[docs_fn(h.chunk) for h in hits] if docs_fn else [],
        timings={k: round(v, 1) for k, v in trace.timings.items()},
        llm_calls=trace.call_dicts(),
        cost_usd=trace.cost_usd,
        total_ms=trace.elapsed_ms,
        prompt_tokens=trace.prompt_tokens,
        completion_tokens=trace.completion_tokens,
        extras={"store": vector_store_kind(), **trace.extras, **extras},
    )


class VanillaRAG(Architecture):
    id = "v1"
    name = "Vanilla RAG"
    tagline = "Embed, top-k cosine, stuff the prompt, generate."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="embed", label="Embed query", kind="process"),
            GraphNode(id="search", label="Top-k vector search", kind="retrieval"),
            GraphNode(id="stuff", label="Stuff context", kind="process"),
            GraphNode(id="generate", label="Generate", kind="llm"),
            GraphNode(id="answer", label="Answer", kind="output"),
        ],
        edges=[
            GraphEdge(source="query", target="embed"),
            GraphEdge(source="embed", target="search"),
            GraphEdge(source="search", target="stuff", label="k chunks"),
            GraphEdge(source="stuff", target="generate"),
            GraphEdge(source="generate", target="answer"),
        ],
    )

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)

        yield emit("query", "input", "done", query=query)

        yield emit("embed", "retrieve", "start")
        yield emit("embed", "retrieve", "done", model="bge-small-en-v1.5")

        yield emit("search", "retrieve", "start", k=opts.top_k)
        with trace.span("search"):
            hits = dense_search(query, opts.top_k)
        if opts.injected_doc:
            hits = inject_poison(hits, opts.injected_doc)
        yield emit(
            "search", "retrieve", "done", store=vector_store_kind(), chunks=chunk_previews(hits)
        )

        yield emit("stuff", "augment", "start")
        prompt = answer_prompt(query, hits)
        yield emit("stuff", "augment", "done", context_chars=len(prompt))

        yield emit("generate", "generate", "start")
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
