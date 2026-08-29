"""Build the RAPTOR tree: recursive clustering + summarisation over the leaf chunks.

    python -m backend.ingestion.raptor_build

Leaf chunks (level 0) are clustered; each cluster is summarised by an LLM into a level-1
node; those summaries are clustered and summarised again, and so on until the level fits
in a single cluster. Every node - leaf and summary alike - is embedded into one
collection with a `level` field, so retrieval can hit any level of abstraction with a
single query instead of choosing a granularity up front.

This is the expensive part of the lab: one LLM call per cluster per level. It runs once
and the result is reused by every v6 query.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time

import numpy as np

from backend.core.base import Chunk
from backend.core.config import DATA_DIR, settings
from backend.core.embeddings import embed_documents
from backend.core.llm import LLM
from backend.core.stores import vector_store, vector_store_kind
from backend.core.tracing import Trace
from backend.ingestion.chunk import chunk_corpus

SUMMARY_PROMPT = """Summarise the following related passages about human spaceflight into a
single dense paragraph. Preserve concrete facts: names, missions, dates, causes and
numbers. Do not editorialise and do not add anything the passages do not say. Write for a
reader who will see only your summary and not the passages.

Passages:
{passages}

Summary:"""

MAX_LEVELS = 3
MIN_CLUSTER = 2
TARGET_CLUSTER_SIZE = 6
TREE_JSON = DATA_DIR / "raptor_tree.json"


def cluster(vectors: np.ndarray, target_size: int = TARGET_CLUSTER_SIZE) -> list[int]:
    """UMAP to a low dimension, then a Gaussian mixture, as in the RAPTOR paper.

    UMAP first because GMMs degrade badly in 384 dimensions - covariance estimation
    needs far more points than we have. Falls back to KMeans if UMAP is unavailable or
    the level is too small for it.
    """
    n = len(vectors)
    k = max(2, min(n // target_size or 2, n - 1))
    if n <= MIN_CLUSTER:
        return [0] * n

    reduced = vectors
    if n > 12:
        try:
            import umap

            reduced = umap.UMAP(
                n_neighbors=min(15, n - 1),
                n_components=min(10, n - 2),
                metric="cosine",
                random_state=42,
            ).fit_transform(vectors)
        except Exception:
            reduced = vectors

    try:
        from sklearn.mixture import GaussianMixture

        gm = GaussianMixture(n_components=k, covariance_type="diag", random_state=42, n_init=2)
        return gm.fit_predict(reduced).tolist()
    except Exception:
        from sklearn.cluster import KMeans

        return KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(reduced).tolist()


async def summarise_clusters(
    llm: LLM, groups: list[list[Chunk]], level: int, concurrency: int
) -> list[Chunk]:
    sem = asyncio.Semaphore(concurrency)

    async def one(i: int, members: list[Chunk]) -> Chunk:
        async with sem:
            passages = "\n\n".join(f"- {m.text[:1500]}" for m in members)
            text, _ = await llm.complete(
                SUMMARY_PROMPT.format(passages=passages[:24000]),
                role="summarize",
                max_tokens=600,
            )
            titles = sorted({m.title for m in members})
            return Chunk(
                id=f"raptor::L{level}::{i}",
                doc_id="raptor",
                title=" / ".join(titles[:3]) + (" +" if len(titles) > 3 else ""),
                text=text.strip(),
                ordinal=i,
                level=level,
                meta={
                    "children": [m.id for m in members],
                    "source_docs": titles,
                    "n_children": len(members),
                },
            )

    return await asyncio.gather(*(one(i, g) for i, g in enumerate(groups)))


async def build(concurrency: int = 6) -> None:
    t0 = time.perf_counter()
    trace = Trace()
    llm = LLM(trace)
    store = vector_store()
    print(f"vector store: {vector_store_kind()}")

    leaves = chunk_corpus()
    print(f"level 0: {len(leaves)} leaf chunks")

    all_nodes: list[Chunk] = list(leaves)
    current = leaves
    current_vecs = np.asarray(embed_documents([c.text for c in current]), dtype=np.float32)
    leaf_vecs = current_vecs

    for level in range(1, MAX_LEVELS + 1):
        labels = cluster(current_vecs)
        groups: dict[int, list[Chunk]] = {}
        for chunk_, label in zip(current, labels, strict=True):
            groups.setdefault(int(label), []).append(chunk_)
        groups_list = [g for g in groups.values() if g]
        print(f"level {level}: clustering {len(current)} nodes -> {len(groups_list)} clusters")

        summaries = await summarise_clusters(llm, groups_list, level, concurrency)
        summaries = [s for s in summaries if s.text]
        if not summaries:
            break
        all_nodes.extend(summaries)
        current = summaries
        current_vecs = np.asarray(embed_documents([c.text for c in current]), dtype=np.float32)
        print(f"level {level}: wrote {len(summaries)} summary nodes")
        if len(current) <= MIN_CLUSTER:
            break

    vecs = np.vstack([leaf_vecs, np.asarray(
        embed_documents([c.text for c in all_nodes[len(leaves):]]), dtype=np.float32
    )]) if len(all_nodes) > len(leaves) else leaf_vecs

    for i in range(0, len(all_nodes), 256):
        store.upsert(
            settings.raptor_collection,
            all_nodes[i : i + 256],
            [v.tolist() for v in vecs[i : i + 256]],
        )

    by_level: dict[int, int] = {}
    for node in all_nodes:
        by_level[node.level] = by_level.get(node.level, 0) + 1

    TREE_JSON.write_text(
        json.dumps(
            {
                "levels": by_level,
                "nodes": [
                    {"id": n.id, "level": n.level, "title": n.title,
                     "children": n.meta.get("children", []),
                     "text": n.text[:1500]}
                    for n in all_nodes
                    if n.level > 0
                ],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"\ntree: {by_level}")
    print(f"{len(all_nodes)} nodes in '{settings.raptor_collection}', "
          f"{trace.cost_usd * 1000:.1f} mUSD, {time.perf_counter() - t0:.0f}s")
    print(f"tree json: {TREE_JSON}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=6)
    asyncio.run(build(ap.parse_args().concurrency))
