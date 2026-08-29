"""Shared retrieval primitives.

v1 uses `dense_search` only. Everything from v2 on composes the hybrid path. Keeping
these here rather than inside v2 means later stages import one implementation instead
of drifting copies, which is what makes the cross-stage comparison honest.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence

from backend.core.base import Chunk, RetrievedChunk
from backend.core.config import settings
from backend.core.embeddings import embed_query, rerank
from backend.core.stores import vector_store


def dense_search(query: str, k: int, collection: str | None = None) -> list[RetrievedChunk]:
    return vector_store().search(collection or settings.chunk_collection, embed_query(query), k)


@functools.lru_cache(maxsize=2)
def _bm25(collection: str):
    from rank_bm25 import BM25Okapi

    chunks = vector_store().all_chunks(collection)
    corpus = [_tok(c.text) for c in chunks]
    return BM25Okapi(corpus), chunks


def _tok(text: str) -> list[str]:
    return [t for t in "".join(c.lower() if c.isalnum() else " " for c in text).split() if t]


def bm25_search(query: str, k: int, collection: str | None = None) -> list[RetrievedChunk]:
    coll = collection or settings.chunk_collection
    bm, chunks = _bm25(coll)
    scores = bm.get_scores(_tok(query))
    order = sorted(range(len(chunks)), key=lambda i: float(scores[i]), reverse=True)[:k]
    return [
        RetrievedChunk(chunk=chunks[i], score=float(scores[i]), rank=r, source="bm25")
        for r, i in enumerate(order)
    ]


def rrf_fuse(
    runs: Sequence[Sequence[RetrievedChunk]], k: int, c: int = 60
) -> list[RetrievedChunk]:
    """Reciprocal rank fusion.

    Rank-based rather than score-based on purpose: BM25 scores are unbounded and
    cosine scores are in [-1, 1], so averaging them directly would let BM25 dominate
    for reasons that have nothing to do with relevance.
    """
    scores: dict[str, float] = {}
    seen: dict[str, Chunk] = {}
    for run in runs:
        for r in run:
            scores[r.chunk.id] = scores.get(r.chunk.id, 0.0) + 1.0 / (c + r.rank + 1)
            seen[r.chunk.id] = r.chunk
    order = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:k]
    return [
        RetrievedChunk(chunk=seen[cid], score=scores[cid], rank=i, source="rrf")
        for i, cid in enumerate(order)
    ]


def rerank_chunks(
    query: str, candidates: Sequence[RetrievedChunk], k: int
) -> tuple[list[RetrievedChunk], str]:
    if not candidates:
        return [], "none"
    scores, backend = rerank(query, [c.chunk.text for c in candidates])
    order = sorted(range(len(candidates)), key=lambda i: scores[i], reverse=True)[:k]
    return (
        [
            RetrievedChunk(
                chunk=candidates[i].chunk, score=float(scores[i]), rank=r, source="rerank"
            )
            for r, i in enumerate(order)
        ],
        backend,
    )


def hybrid_search(
    query: str, k: int, *, candidate_k: int = 20, do_rerank: bool = True
) -> tuple[list[RetrievedChunk], dict]:
    dense = dense_search(query, candidate_k)
    lexical = bm25_search(query, candidate_k)
    fused = rrf_fuse([dense, lexical], candidate_k)
    meta = {
        "dense_n": len(dense),
        "bm25_n": len(lexical),
        "fused_n": len(fused),
        "reranker": "off",
    }
    if not do_rerank:
        return fused[:k], meta
    reranked, backend = rerank_chunks(query, fused, k)
    meta["reranker"] = backend
    return reranked, meta


def compress(
    query: str, chunks: Sequence[RetrievedChunk], max_sentences: int = 6
) -> list[RetrievedChunk]:
    """Contextual compression: keep only the sentences that overlap the query.

    Extractive and cheap on purpose - an LLM compressor would cost a call per chunk
    and muddy v2's latency numbers, which are part of what the stage is meant to show.
    """
    q = {w for w in _tok(query) if len(w) > 2}
    out: list[RetrievedChunk] = []
    for rc in chunks:
        sents = [s.strip() for s in _split_sentences(rc.chunk.text) if s.strip()]
        if len(sents) <= max_sentences:
            out.append(rc)
            continue
        ranked = sorted(
            range(len(sents)), key=lambda i: len(q & set(_tok(sents[i]))), reverse=True
        )[:max_sentences]
        kept = "  ".join(sents[i] for i in sorted(ranked))
        new_chunk = rc.chunk.model_copy(update={"text": kept})
        out.append(rc.model_copy(update={"chunk": new_chunk}))
    return out


def _split_sentences(text: str) -> list[str]:
    import re

    return re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text)


def invalidate_caches() -> None:
    _bm25.cache_clear()
