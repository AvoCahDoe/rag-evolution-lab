"""Stage 7 - GraphRAG.

RAPTOR fixed breadth: it can see a whole topic at once. It cannot see structure. "Which
Gemini mission did the Apollo 11 commander fly, and what went wrong on it" needs two
facts from two articles joined by a person, and no amount of summarising or reranking
makes a chunk about Gemini 8 similar to a question about Apollo 11.

An explicit entity graph makes that join first-class: match the query to entities, walk
the edges, and hand the generator the relations themselves alongside the source text.

This is a LightRAG-style hybrid rather than Microsoft's graphrag package. Two retrieval
modes run together and are fused:

* local  - entity match, then a bounded traversal, for "who connects to what"
* global - community summaries, for "what is this whole area about"

plus the flat vector hits, because dropping them would lose verbatim detail that entity
descriptions compress away.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from backend.architectures.v1_vanilla import build_result, chunk_previews, inject_poison
from backend.core.base import (
    Architecture,
    Chunk,
    Emitter,
    GraphEdge,
    GraphNode,
    GraphSpec,
    RetrievedChunk,
    RunOptions,
    Step,
)
from backend.core.graph_query import (
    community_search,
    docs_for,
    entities_as_context,
    graph,
    seed_entities,
    subgraph_payload,
    traverse,
)
from backend.core.llm import LLM
from backend.core.prompts import ANSWER_SYSTEM, answer_prompt
from backend.core.retrieval import dense_search, rerank_chunks, rrf_fuse
from backend.core.tracing import Trace

SEED_K = 5
HOPS = 2


class GraphRAG(Architecture):
    id = "v7"
    name = "GraphRAG"
    tagline = "Entity graph plus community summaries: retrieve the connections, not just the passages."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="seeds", label="Entity match", kind="retrieval"),
            GraphNode(id="walk", label="Graph traversal", kind="retrieval"),
            GraphNode(id="global", label="Community summaries", kind="retrieval"),
            GraphNode(id="vector", label="Flat vector search", kind="retrieval"),
            GraphNode(id="fuse", label="Fuse local + global + flat", kind="process"),
            GraphNode(id="rerank", label="Cross-encoder rerank", kind="process"),
            GraphNode(id="generate", label="Generate", kind="llm"),
            GraphNode(id="answer", label="Answer", kind="output"),
        ],
        edges=[
            GraphEdge(source="query", target="seeds"),
            GraphEdge(source="query", target="global"),
            GraphEdge(source="query", target="vector"),
            GraphEdge(source="seeds", target="walk", label="entry points"),
            GraphEdge(source="walk", target="fuse", label="local"),
            GraphEdge(source="global", target="fuse", label="global"),
            GraphEdge(source="vector", target="fuse", label="flat"),
            GraphEdge(source="fuse", target="rerank"),
            GraphEdge(source="rerank", target="generate"),
            GraphEdge(source="generate", target="answer"),
        ],
    )

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)

        yield emit("query", "input", "done", query=query)

        g = graph()
        if g.number_of_nodes() == 0:
            yield emit("seeds", "retrieve", "error",
                       message="graph is empty - run python -m backend.ingestion.graph_build")

        yield emit("seeds", "retrieve", "start", k=SEED_K)
        with trace.span("graph:seeds"):
            seeds = seed_entities(query, SEED_K)
        seed_keys = [s.chunk.meta.get("key", "") for s in seeds]
        yield emit("seeds", "retrieve", "done", n=len(seeds),
                   entities=[s.chunk.title for s in seeds])

        yield emit("walk", "retrieve", "start", hops=HOPS)
        with trace.span("graph:traverse"):
            walked, hops = traverse(seed_keys, HOPS)
            local = entities_as_context(walked)
        trace.extras["hops"] = hops
        trace.extras["seed_entities"] = len(seeds)
        trace.extras["walked_entities"] = len(walked)
        yield emit("walk", "retrieve", "done", hops=hops, entities=len(walked),
                   subgraph=subgraph_payload(walked))

        yield emit("global", "retrieve", "start")
        with trace.span("graph:communities"):
            glob = community_search(query, 3)
        trace.extras["communities_used"] = len(glob)
        yield emit("global", "retrieve", "done", n=len(glob),
                   communities=[c.chunk.title for c in glob])

        yield emit("vector", "retrieve", "start")
        with trace.span("search:dense"):
            flat = dense_search(query, 8)
        yield emit("vector", "retrieve", "done", n=len(flat))

        yield emit("fuse", "retrieve", "start")
        fused = rrf_fuse([local, glob, flat], 24)
        yield emit("fuse", "retrieve", "done", n=len(fused))

        yield emit("rerank", "rerank", "start", candidates=len(fused))
        with trace.span("rerank"):
            hits, backend = rerank_chunks(query, fused, opts.top_k)
        if opts.injected_doc:
            hits = inject_poison(hits, opts.injected_doc)
        trace.extras["reranker"] = backend
        trace.extras["source_mix"] = _mix(hits)
        yield emit("rerank", "rerank", "done", backend=backend,
                   source_mix=trace.extras["source_mix"], chunks=chunk_previews(hits))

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

        result = build_result(self.id, query, answer, hits, trace, docs_fn=graph_docs)
        yield emit("answer", "final", "done", result=result.model_dump())


def graph_docs(chunk: Chunk) -> list[str]:
    return docs_for(chunk)


def _mix(hits: list[RetrievedChunk]) -> dict[str, int]:
    out: dict[str, int] = {}
    for h in hits:
        kind = h.chunk.doc_id if h.chunk.doc_id in {"graph", "community"} else "chunk"
        out[kind] = out.get(kind, 0) + 1
    return out
