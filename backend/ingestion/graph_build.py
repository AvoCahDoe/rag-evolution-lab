"""Build the knowledge graph for v7: entity/relation extraction, communities, summaries.

    python -m backend.ingestion.graph_build

One LLM extraction call per leaf chunk pulls out entities and the relations between
them. Mentions of the same entity across chunks are merged by normalised name, which is
what turns 126 independent articles into one connected graph and makes multi-hop
questions answerable at all.

Communities come from Louvain modularity rather than Leiden: Leiden needs igraph and
leidenalg, both awkward wheels on Windows, and at this graph size the partitions are
practically indistinguishable. Each community is then summarised so the graph can answer
broad questions as well as pointed ones.

Writes to Neo4j when it is reachable and always to data/graph.json, so v7 runs either
way. Entity descriptions and community summaries are embedded into their own Qdrant
collections for the query-time entity match.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from typing import Any

import networkx as nx

from backend.core.base import Chunk
from backend.core.config import DATA_DIR
from backend.core.embeddings import embed_documents
from backend.core.llm import LLM
from backend.core.stores import graph_store, vector_store
from backend.core.tracing import Trace
from backend.ingestion.chunk import chunk_corpus

GRAPH_JSON = DATA_DIR / "graph.json"
ENTITY_COLLECTION = "rag_lab_entities"
COMMUNITY_COLLECTION = "rag_lab_communities"

EXTRACT = """Extract the entities and relationships from this passage about human spaceflight.

Entity types: PERSON, MISSION, PROGRAM, VEHICLE, ORGANIZATION, PLACE, EVENT, CONCEPT.

Rules:
- Use the full canonical name ("Neil Armstrong", not "Armstrong"; "Apollo 11", not "the mission").
- Only extract entities the passage actually discusses. Do not infer.
- A relationship must be stated or clearly implied by this passage alone.
- Keep descriptions to one factual sentence.

Passage from "{title}":
{text}

JSON:
{{"entities": [{{"name": "...", "type": "PERSON", "description": "..."}}],
  "relations": [{{"source": "...", "target": "...", "description": "...", "strength": 1-10}}]}}"""

COMMUNITY_SUMMARY = """These entities and relationships form one cluster in a knowledge graph
about human spaceflight. Write a dense factual summary of what this cluster is about,
naming the key entities and how they connect. Preserve names, dates and causes.

Entities:
{entities}

Relationships:
{relations}

Summary:"""

MIN_COMMUNITY = 3


def norm(name: str) -> str:
    """Canonical key for merging mentions of the same entity across chunks."""
    n = re.sub(r"\s+", " ", (name or "").strip())
    n = re.sub(r"^(the|a|an)\s+", "", n, flags=re.I)
    return n.strip(" .,:;\"'").upper()


async def extract_all(llm: LLM, chunks: list[Chunk], concurrency: int) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(concurrency)
    done = 0

    async def one(c: Chunk) -> dict[str, Any]:
        nonlocal done
        async with sem:
            res = await llm.json(
                EXTRACT.format(title=c.title, text=c.text[:4000]),
                role="extract",
                default={"entities": [], "relations": []},
                max_tokens=1400,
            )
            done += 1
            if done % 100 == 0:
                print(f"  extracted {done}/{len(chunks)}", flush=True)
            res["_chunk"] = c
            return res

    return await asyncio.gather(*(one(c) for c in chunks))


def assemble(extractions: list[dict[str, Any]]) -> nx.Graph:
    g = nx.Graph()
    for ex in extractions:
        chunk: Chunk = ex["_chunk"]
        local: dict[str, str] = {}
        for e in ex.get("entities") or []:
            name = str(e.get("name", "")).strip()
            if not name or len(name) > 120:
                continue
            key = norm(name)
            local[key] = name
            if g.has_node(key):
                node = g.nodes[key]
                node["chunks"].add(chunk.id)
                node["docs"].add(chunk.doc_id)
                node["mentions"] += 1
                if len(node["descriptions"]) < 6:
                    node["descriptions"].append(str(e.get("description", ""))[:300])
            else:
                g.add_node(
                    key,
                    name=name,
                    type=str(e.get("type", "CONCEPT")).upper()[:20],
                    descriptions=[str(e.get("description", ""))[:300]],
                    chunks={chunk.id},
                    docs={chunk.doc_id},
                    mentions=1,
                )
        for r in ex.get("relations") or []:
            s, t = norm(str(r.get("source", ""))), norm(str(r.get("target", "")))
            if not s or not t or s == t or s not in g or t not in g:
                # A relation naming an entity that was not extracted is unreliable -
                # usually a hallucinated pronoun resolution. Dropping it keeps the graph
                # honest at the cost of some recall.
                continue
            if g.has_edge(s, t):
                edge = g.edges[s, t]
                edge["weight"] += 1
                if len(edge["descriptions"]) < 5:
                    edge["descriptions"].append(str(r.get("description", ""))[:300])
                edge["chunks"].add(chunk.id)
            else:
                g.add_edge(
                    s, t,
                    weight=1,
                    strength=float(r.get("strength", 5) or 5),
                    descriptions=[str(r.get("description", ""))[:300]],
                    chunks={chunk.id},
                )
    return g


def detect_communities(g: nx.Graph) -> dict[int, list[str]]:
    if g.number_of_nodes() == 0:
        return {}
    try:
        parts = nx.community.louvain_communities(g, weight="weight", seed=42)
    except Exception:
        parts = nx.community.greedy_modularity_communities(g, weight="weight")
    out: dict[int, list[str]] = {}
    for i, part in enumerate(parts):
        if len(part) >= MIN_COMMUNITY:
            out[i] = sorted(part)
    return out


async def summarise_communities(
    llm: LLM, g: nx.Graph, comms: dict[int, list[str]], concurrency: int
) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(concurrency)

    async def one(cid: int, members: list[str]) -> dict[str, Any]:
        async with sem:
            ents = "\n".join(
                f"- {g.nodes[m]['name']} ({g.nodes[m]['type']}): {g.nodes[m]['descriptions'][0]}"
                for m in members[:60]
            )
            rels = "\n".join(
                f"- {g.nodes[u]['name']} -> {g.nodes[v]['name']}: {d['descriptions'][0]}"
                for u, v, d in g.edges(members[:60], data=True)
                if u in members and v in members
            )
            text, _ = await llm.complete(
                COMMUNITY_SUMMARY.format(entities=ents[:12000], relations=rels[:12000]),
                role="summarize",
                max_tokens=650,
            )
            docs = sorted({d for m in members for d in g.nodes[m]["docs"]})
            return {
                "id": f"community::{cid}",
                "members": members,
                "size": len(members),
                "docs": docs,
                "summary": text.strip(),
                "title": ", ".join(g.nodes[m]["name"] for m in members[:3]),
            }

    return await asyncio.gather(*(one(c, m) for c, m in comms.items()))


def write_neo4j(g: nx.Graph, comms: dict[int, list[str]]) -> bool:
    gs = graph_store()
    if gs.driver is None:
        return False
    member_of = {m: cid for cid, members in comms.items() for m in members}
    with gs.driver.session() as s:
        s.run("MATCH (n:Entity) DETACH DELETE n")
        s.run("CREATE INDEX entity_key IF NOT EXISTS FOR (n:Entity) ON (n.key)")
        s.run(
            """UNWIND $rows AS row
               CREATE (n:Entity {key: row.key, name: row.name, type: row.type,
                                 description: row.description, mentions: row.mentions,
                                 community: row.community, docs: row.docs})""",
            rows=[
                {
                    "key": k,
                    "name": d["name"],
                    "type": d["type"],
                    "description": " ".join(d["descriptions"])[:900],
                    "mentions": d["mentions"],
                    "community": member_of.get(k, -1),
                    "docs": sorted(d["docs"]),
                }
                for k, d in g.nodes(data=True)
            ],
        )
        s.run(
            """UNWIND $rows AS row
               MATCH (a:Entity {key: row.s}), (b:Entity {key: row.t})
               CREATE (a)-[:RELATED {weight: row.w, description: row.d}]->(b)""",
            rows=[
                {"s": u, "t": v, "w": d["weight"], "d": " ".join(d["descriptions"])[:600]}
                for u, v, d in g.edges(data=True)
            ],
        )
    return True


async def build(concurrency: int, limit: int | None) -> None:
    t0 = time.perf_counter()
    trace = Trace()
    llm = LLM(trace)

    chunks = chunk_corpus()
    if limit:
        chunks = chunks[:limit]
    print(f"extracting entities from {len(chunks)} chunks (concurrency {concurrency})")

    extractions = await extract_all(llm, chunks, concurrency)
    g = assemble(extractions)
    print(f"graph: {g.number_of_nodes()} entities, {g.number_of_edges()} relations")

    comms = detect_communities(g)
    print(f"communities: {len(comms)} (>= {MIN_COMMUNITY} members)")
    summaries = await summarise_communities(llm, g, comms, concurrency)

    in_neo4j = write_neo4j(g, comms)
    print(f"neo4j: {'written' if in_neo4j else 'unavailable, using graph.json only'}")

    GRAPH_JSON.write_text(
        json.dumps(
            {
                "nodes": [
                    {
                        "key": k,
                        "name": d["name"],
                        "type": d["type"],
                        "description": " ".join(d["descriptions"])[:900],
                        "mentions": d["mentions"],
                        "chunks": sorted(d["chunks"]),
                        "docs": sorted(d["docs"]),
                    }
                    for k, d in g.nodes(data=True)
                ],
                "edges": [
                    {"source": u, "target": v, "weight": d["weight"],
                     "description": " ".join(d["descriptions"])[:600],
                     "chunks": sorted(d["chunks"])}
                    for u, v, d in g.edges(data=True)
                ],
                "communities": summaries,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    store = vector_store()
    ent_chunks, ent_texts = [], []
    for k, d in g.nodes(data=True):
        text = f"{d['name']} ({d['type']}). " + " ".join(d["descriptions"])[:800]
        ent_chunks.append(
            Chunk(id=f"entity::{k}", doc_id="entity", title=d["name"], text=text,
                  meta={"key": k, "type": d["type"], "docs": sorted(d["docs"]),
                        "chunks": sorted(d["chunks"])})
        )
        ent_texts.append(text)
    for i in range(0, len(ent_chunks), 256):
        store.upsert(ENTITY_COLLECTION, ent_chunks[i : i + 256],
                     embed_documents(ent_texts[i : i + 256]))

    com_chunks = [
        Chunk(id=c["id"], doc_id="community", title=c["title"], text=c["summary"],
              meta={"members": c["members"][:80], "docs": c["docs"], "size": c["size"]})
        for c in summaries if c["summary"]
    ]
    if com_chunks:
        store.upsert(COMMUNITY_COLLECTION, com_chunks,
                     embed_documents([c.text for c in com_chunks]))

    print(f"\nindexed {len(ent_chunks)} entities, {len(com_chunks)} communities")
    print(f"{trace.cost_usd * 1000:.1f} mUSD, {time.perf_counter() - t0:.0f}s")
    print(f"graph json: {GRAPH_JSON}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--limit", type=int, default=None, help="only the first N chunks (smoke test)")
    asyncio.run(build(ap.parse_args().concurrency, ap.parse_args().limit))
