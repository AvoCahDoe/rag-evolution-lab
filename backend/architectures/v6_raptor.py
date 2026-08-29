"""Stage 6 - RAPTOR, hierarchical retrieval.

Every stage so far searches one flat pool of leaf chunks. That is fine for "what caused
the Apollo 13 accident" and hopeless for "summarise how spacecraft design evolved",
where the answer exists in no single chunk and top-k just returns five arbitrary
fragments of a much larger picture.

RAPTOR indexes a summarisation tree built offline by `ingestion.raptor_build`, then
queries all levels at once - the collapsed-tree strategy, which the paper finds beats
walking the tree top-down. A detail question naturally matches a leaf; an overview
question naturally matches a level-2 or level-3 summary. The tree does the choosing.

`level_hits` in the trace records which levels actually answered, which is the whole
point of the stage and the one plot worth looking at.
"""

from __future__ import annotations

import functools
import json
from collections import Counter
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
from backend.core.config import settings
from backend.core.embeddings import embed_query
from backend.core.llm import LLM
from backend.core.prompts import ANSWER_SYSTEM, answer_prompt
from backend.core.retrieval import rerank_chunks
from backend.core.stores import vector_store
from backend.core.tracing import Trace
from backend.ingestion.raptor_build import TREE_JSON

CANDIDATE_K = 24


@functools.lru_cache(maxsize=1)
def _tree_index() -> dict[str, list[str]]:
    """node id -> child ids, for every summary node."""
    if not TREE_JSON.exists():
        return {}
    data = json.loads(TREE_JSON.read_text(encoding="utf-8"))
    return {n["id"]: n.get("children", []) for n in data.get("nodes", [])}


def level_diverse(ranked: list[RetrievedChunk], k: int) -> list[RetrievedChunk]:
    """Take the best node from each tree level first, then fill by score.

    A cross-encoder is trained to score passage relevance, and an abstract summary reads
    as less relevant than a specific passage almost by construction. Reranking a mixed
    pool by raw score therefore evicts the summary nodes the tree was built to provide,
    which turns v6 back into v2 with extra steps. Reserving one slot per level keeps at
    least one abstraction available to the generator; the remaining slots are still
    awarded on score, so a detail question is not forced to carry summaries it does not
    need beyond the first.
    """
    if not ranked:
        return []
    picked: list[RetrievedChunk] = []
    seen: set[str] = set()
    for level in sorted({r.chunk.level for r in ranked}):
        if len(picked) >= k:
            break
        best = next((r for r in ranked if r.chunk.level == level), None)
        if best is not None:
            picked.append(best)
            seen.add(best.chunk.id)
    for r in ranked:
        if len(picked) >= k:
            break
        if r.chunk.id not in seen:
            picked.append(r)
            seen.add(r.chunk.id)
    picked.sort(key=lambda r: r.score, reverse=True)
    for i, r in enumerate(picked):
        r.rank = i
    return picked[:k]


def source_docs(chunk: Chunk) -> list[str]:
    """Corpus documents a node ultimately draws on.

    A leaf is its own document. A summary node is resolved down through its children
    until leaves are reached, so retrieval metrics credit a level-3 node for the
    documents it actually summarises instead of scoring it as a miss.
    """
    if chunk.level == 0:
        return [chunk.id.split("::", 1)[0]]
    index = _tree_index()
    seen: set[str] = set()
    docs: set[str] = set()
    frontier = list(chunk.meta.get("children") or index.get(chunk.id, []))
    while frontier:
        cid = frontier.pop()
        if cid in seen:
            continue
        seen.add(cid)
        if cid.startswith("raptor::"):
            frontier.extend(index.get(cid, []))
        else:
            docs.add(cid.split("::", 1)[0])
    return sorted(docs)


class RaptorRAG(Architecture):
    id = "v6"
    name = "RAPTOR"
    tagline = "Query a summarisation tree at every level at once, so overview questions meet overview nodes."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="embed", label="Embed query", kind="process"),
            GraphNode(id="collapsed", label="Collapsed-tree search", kind="retrieval"),
            GraphNode(id="levels", label="Level attribution", kind="process"),
            GraphNode(id="rerank", label="Cross-encoder rerank", kind="process"),
            GraphNode(id="generate", label="Generate", kind="llm"),
            GraphNode(id="answer", label="Answer", kind="output"),
        ],
        edges=[
            GraphEdge(source="query", target="embed"),
            GraphEdge(source="embed", target="collapsed"),
            GraphEdge(source="collapsed", target="levels", label="all levels"),
            GraphEdge(source="levels", target="rerank"),
            GraphEdge(source="rerank", target="generate"),
            GraphEdge(source="generate", target="answer"),
        ],
    )

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)
        store = vector_store()

        yield emit("query", "input", "done", query=query)

        yield emit("embed", "retrieve", "start")
        vec = embed_query(query)
        yield emit("embed", "retrieve", "done")

        yield emit("collapsed", "retrieve", "start", k=CANDIDATE_K)
        with trace.span("search:tree"):
            candidates = store.search(settings.raptor_collection, vec, CANDIDATE_K)
        if not candidates:
            # The tree has to be built before this stage means anything; falling back to
            # the flat index silently would make v6 look identical to v1 for no reason.
            yield emit(
                "collapsed", "retrieve", "error",
                message="RAPTOR collection is empty - run python -m backend.ingestion.raptor_build",
            )
        yield emit("collapsed", "retrieve", "done", n=len(candidates))

        yield emit("levels", "retrieve", "start")
        cand_levels = Counter(c.chunk.level for c in candidates)
        yield emit("levels", "retrieve", "done",
                   candidate_levels={str(k): v for k, v in sorted(cand_levels.items())})

        yield emit("rerank", "rerank", "start", candidates=len(candidates))
        with trace.span("rerank"):
            ranked, backend = rerank_chunks(query, candidates, len(candidates))
            hits = level_diverse(ranked, opts.top_k)
        if opts.injected_doc:
            hits = inject_poison(hits, opts.injected_doc)
        level_hits = Counter(h.chunk.level for h in hits)
        trace.extras["level_hits"] = {str(k): v for k, v in sorted(level_hits.items())}
        trace.extras["candidate_levels"] = {str(k): v for k, v in sorted(cand_levels.items())}
        trace.extras["reranker"] = backend
        yield emit("rerank", "rerank", "done", backend=backend,
                   level_hits=trace.extras["level_hits"], chunks=chunk_previews(hits))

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

        result = build_result(self.id, query, answer, hits, trace, docs_fn=source_docs)
        yield emit("answer", "final", "done", result=result.model_dump())
