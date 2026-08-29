"""Query-time access to the knowledge graph, shared by v7 and the agentic stages.

Loads data/graph.json once. Neo4j holds the same graph and is what the project points
at for visualisation, but traversal of a graph this size is faster in memory than over
Bolt, and the in-memory path is also what keeps v7 runnable with no database.
"""

from __future__ import annotations

import functools
import json
from typing import Any

import networkx as nx

from backend.core.base import Chunk, RetrievedChunk
from backend.core.embeddings import embed_query
from backend.core.stores import vector_store
from backend.ingestion.graph_build import COMMUNITY_COLLECTION, ENTITY_COLLECTION, GRAPH_JSON


@functools.lru_cache(maxsize=1)
def graph() -> nx.Graph:
    g = nx.Graph()
    if not GRAPH_JSON.exists():
        return g
    data = json.loads(GRAPH_JSON.read_text(encoding="utf-8"))
    for n in data.get("nodes", []):
        g.add_node(n["key"], **n)
    for e in data.get("edges", []):
        if e["source"] in g and e["target"] in g:
            g.add_edge(e["source"], e["target"], **e)
    return g


@functools.lru_cache(maxsize=1)
def communities() -> list[dict[str, Any]]:
    if not GRAPH_JSON.exists():
        return []
    return json.loads(GRAPH_JSON.read_text(encoding="utf-8")).get("communities", [])


def seed_entities(query: str, k: int = 5) -> list[RetrievedChunk]:
    """Entities whose descriptions best match the query - the entry points for traversal."""
    return vector_store().search(ENTITY_COLLECTION, embed_query(query), k)


def community_search(query: str, k: int = 3) -> list[RetrievedChunk]:
    """Global sensemaking: match the query against whole-community summaries."""
    return vector_store().search(COMMUNITY_COLLECTION, embed_query(query), k)


def traverse(seed_keys: list[str], hops: int = 2, max_nodes: int = 40) -> tuple[list[str], int]:
    """Breadth-first walk from the seeds, following the strongest edges first.

    Returns (entity keys, hops actually taken). Bounded by `max_nodes` because a hub
    entity like NASA is adjacent to most of the graph, and an unbounded walk from it
    would pull in the entire corpus and defeat the point of having a graph.
    """
    g = graph()
    seeds = [s for s in seed_keys if s in g]
    if not seeds:
        return [], 0
    seen: set[str] = set(seeds)
    frontier = list(seeds)
    depth = 0
    for depth in range(1, hops + 1):
        nxt: list[str] = []
        for node in frontier:
            neighbours = sorted(
                g[node].items(), key=lambda kv: kv[1].get("weight", 1), reverse=True
            )
            for nb, _ in neighbours:
                if nb not in seen:
                    seen.add(nb)
                    nxt.append(nb)
                if len(seen) >= max_nodes:
                    break
            if len(seen) >= max_nodes:
                break
        if not nxt or len(seen) >= max_nodes:
            break
        frontier = nxt
    return sorted(seen), depth


def subgraph_payload(keys: list[str], limit: int = 60) -> dict[str, Any]:
    """Nodes and edges of the walked region, for the frontend force-graph."""
    g = graph()
    keys = [k for k in keys if k in g][:limit]
    sub = g.subgraph(keys)
    return {
        "nodes": [
            {"id": k, "label": g.nodes[k].get("name", k), "type": g.nodes[k].get("type", ""),
             "mentions": g.nodes[k].get("mentions", 1)}
            for k in keys
        ],
        "edges": [
            {"source": u, "target": v, "weight": d.get("weight", 1),
             "label": (d.get("description") or "")[:120]}
            for u, v, d in sub.edges(data=True)
        ],
    }


def entities_as_context(keys: list[str], limit: int = 25) -> list[RetrievedChunk]:
    """Turn walked entities and the relations among them into passages.

    Relations are included as text, not just nodes: "Cernan -> Apollo 17: commanded it"
    is precisely the fact a multi-hop question turns on, and it exists nowhere in any
    single source chunk.
    """
    g = graph()
    keys = [k for k in keys if k in g]
    ranked = sorted(keys, key=lambda k: g.nodes[k].get("mentions", 1), reverse=True)[:limit]
    out: list[RetrievedChunk] = []
    for i, k in enumerate(ranked):
        n = g.nodes[k]
        rels = []
        for nb in g[k]:
            if nb in ranked:
                d = g.edges[k, nb]
                rels.append(f"{n['name']} -> {g.nodes[nb]['name']}: {d.get('description', '')}")
        text = f"{n['name']} ({n.get('type', '')}). {n.get('description', '')}"
        if rels:
            text += " Connections: " + " | ".join(rels[:6])
        out.append(
            RetrievedChunk(
                chunk=Chunk(
                    id=f"graph::{k}",
                    doc_id="graph",
                    title=n["name"],
                    text=text,
                    meta={"docs": n.get("docs", []), "key": k},
                ),
                score=float(n.get("mentions", 1)),
                rank=i,
                source="graph",
            )
        )
    return out


def docs_for(chunk: Chunk) -> list[str]:
    """Corpus documents behind a graph or community node, for the retrieval metrics."""
    docs = chunk.meta.get("docs")
    if docs:
        return sorted(set(docs))
    return [chunk.id.split("::", 1)[0]]


def invalidate() -> None:
    graph.cache_clear()
    communities.cache_clear()
