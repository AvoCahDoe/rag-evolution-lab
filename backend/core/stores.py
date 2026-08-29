from __future__ import annotations

import json
import pickle
import sqlite3
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from backend.core.base import Chunk, RetrievedChunk
from backend.core.config import DATA_DIR, settings
from backend.core.embeddings import EMBED_DIM


class VectorStore:
    """Minimal vector-store surface the architectures rely on."""

    def upsert(self, collection: str, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        raise NotImplementedError

    def search(
        self, collection: str, vector: list[float], k: int, flt: dict[str, Any] | None = None
    ) -> list[RetrievedChunk]:
        raise NotImplementedError

    def all_chunks(self, collection: str) -> list[Chunk]:
        raise NotImplementedError

    def count(self, collection: str) -> int:
        raise NotImplementedError


class QdrantStore(VectorStore):
    def __init__(self, url: str) -> None:
        from qdrant_client import QdrantClient

        self.c = QdrantClient(url=url, timeout=30)
        self.c.get_collections()  # fail fast if it is not actually up

    def _ensure(self, collection: str) -> None:
        from qdrant_client.models import Distance, VectorParams

        existing = {c.name for c in self.c.get_collections().collections}
        if collection not in existing:
            self.c.create_collection(
                collection_name=collection,
                vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
            )

    def upsert(self, collection: str, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        from qdrant_client.models import PointStruct

        self._ensure(collection)
        points = [
            PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, c.id)),
                vector=v,
                payload=c.model_dump(),
            )
            for c, v in zip(chunks, vectors, strict=True)
        ]
        for i in range(0, len(points), 128):
            self.c.upsert(collection_name=collection, points=points[i : i + 128])

    def search(
        self, collection: str, vector: list[float], k: int, flt: dict[str, Any] | None = None
    ) -> list[RetrievedChunk]:
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        qf = None
        if flt:
            qf = Filter(
                must=[FieldCondition(key=key, match=MatchValue(value=val)) for key, val in flt.items()]
            )
        hits = self.c.search(
            collection_name=collection, query_vector=vector, limit=k, query_filter=qf
        )
        return [
            RetrievedChunk(chunk=Chunk(**h.payload), score=float(h.score), rank=i, source="dense")
            for i, h in enumerate(hits)
        ]

    def all_chunks(self, collection: str) -> list[Chunk]:
        out: list[Chunk] = []
        offset = None
        while True:
            pts, offset = self.c.scroll(
                collection_name=collection, limit=256, offset=offset, with_payload=True
            )
            out.extend(Chunk(**p.payload) for p in pts)
            if offset is None:
                break
        return out

    def count(self, collection: str) -> int:
        try:
            return int(self.c.count(collection_name=collection).count)
        except Exception:
            return 0


class LocalStore(VectorStore):
    """Brute-force numpy index persisted to data/.

    The corpus is 100-odd documents, so exact search over a matrix is both fast and
    exact. This exists so the whole lab runs with no Docker daemon; Qdrant is used
    when it is up. Which one served a run is recorded in the trace.
    """

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or (DATA_DIR / "local_index")
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, collection: str) -> Path:
        return self.root / f"{collection}.pkl"

    def _load(self, collection: str) -> tuple[list[Chunk], np.ndarray]:
        p = self._path(collection)
        if not p.exists():
            return [], np.zeros((0, EMBED_DIM), dtype=np.float32)
        with p.open("rb") as f:
            payload, mat = pickle.load(f)
        return [Chunk(**d) for d in payload], mat

    def upsert(self, collection: str, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        old_chunks, old_mat = self._load(collection)
        by_id = {c.id: i for i, c in enumerate(old_chunks)}
        chunk_list = list(old_chunks)
        rows = [old_mat[i] for i in range(len(old_chunks))]
        for c, v in zip(chunks, vectors, strict=True):
            vec = np.asarray(v, dtype=np.float32)
            if c.id in by_id:
                idx = by_id[c.id]
                chunk_list[idx] = c
                rows[idx] = vec
            else:
                by_id[c.id] = len(chunk_list)
                chunk_list.append(c)
                rows.append(vec)
        mat = np.vstack(rows).astype(np.float32) if rows else np.zeros((0, EMBED_DIM), np.float32)
        with self._path(collection).open("wb") as f:
            pickle.dump(([c.model_dump() for c in chunk_list], mat), f)

    def search(
        self, collection: str, vector: list[float], k: int, flt: dict[str, Any] | None = None
    ) -> list[RetrievedChunk]:
        chunks, mat = self._load(collection)
        if not chunks:
            return []
        q = np.asarray(vector, dtype=np.float32)
        norms = np.linalg.norm(mat, axis=1) * (np.linalg.norm(q) or 1.0)
        norms[norms == 0] = 1.0
        sims = (mat @ q) / norms
        idxs = list(range(len(chunks)))
        if flt:
            idxs = [i for i in idxs if all(getattr(chunks[i], key, None) == val for key, val in flt.items())]
        idxs.sort(key=lambda i: float(sims[i]), reverse=True)
        return [
            RetrievedChunk(chunk=chunks[i], score=float(sims[i]), rank=r, source="dense")
            for r, i in enumerate(idxs[:k])
        ]

    def all_chunks(self, collection: str) -> list[Chunk]:
        return self._load(collection)[0]

    def count(self, collection: str) -> int:
        return len(self._load(collection)[0])


_store: VectorStore | None = None
_store_kind: str = "unknown"


def vector_store() -> VectorStore:
    global _store, _store_kind
    if _store is None:
        try:
            _store = QdrantStore(settings.qdrant_url)
            _store_kind = "qdrant"
        except Exception:
            _store = LocalStore()
            _store_kind = "local-numpy"
    return _store


def vector_store_kind() -> str:
    vector_store()
    return _store_kind


# --------------------------------------------------------------------------- Neo4j


class GraphStore:
    """Neo4j wrapper with a networkx fallback so v7 runs without Docker."""

    def __init__(self) -> None:
        self.kind = "networkx"
        self.driver = None
        try:
            from neo4j import GraphDatabase

            drv = GraphDatabase.driver(
                settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
            )
            drv.verify_connectivity()
            self.driver = drv
            self.kind = "neo4j"
        except Exception:
            self.driver = None

    @property
    def json_path(self) -> Path:
        return DATA_DIR / "graph.json"

    def close(self) -> None:
        if self.driver is not None:
            self.driver.close()


_graph: GraphStore | None = None


def graph_store() -> GraphStore:
    global _graph
    if _graph is None:
        _graph = GraphStore()
    return _graph


# -------------------------------------------------------------------------- SQLite

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    arch TEXT NOT NULL,
    qid TEXT,
    tag TEXT,
    query TEXT NOT NULL,
    answer TEXT,
    contexts TEXT,
    retrieved_ids TEXT,
    timings TEXT,
    extras TEXT,
    cost_usd REAL,
    total_ms REAL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    error TEXT
);
CREATE TABLE IF NOT EXISTS scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    metric TEXT NOT NULL,
    value REAL,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_arch ON runs(arch);
CREATE INDEX IF NOT EXISTS idx_scores_run ON scores(run_id);
"""


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def jdump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def recent_runs(limit: int = 50) -> list[dict[str, Any]]:
    """Most recent runs with their headline score, for the API's history view."""
    with db() as conn:
        rows = conn.execute(
            """SELECT r.id, r.ts, r.arch, r.qid, r.tag, r.query, r.answer,
                      r.cost_usd, r.total_ms, r.error,
                      (SELECT value FROM scores s
                        WHERE s.run_id = r.id AND s.metric = 'headline') AS headline
               FROM runs r ORDER BY r.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
