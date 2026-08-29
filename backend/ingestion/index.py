"""Embed and index the corpus.

    python -m backend.ingestion.index
"""

from __future__ import annotations

import argparse
import time

from backend.core.config import settings
from backend.core.embeddings import embed_documents
from backend.core.stores import vector_store, vector_store_kind
from backend.ingestion.chunk import chunk_corpus


def build(batch: int = 64) -> None:
    t0 = time.perf_counter()
    chunks = chunk_corpus()
    print(f"chunked corpus -> {len(chunks)} chunks")

    store = vector_store()
    print(f"vector store: {vector_store_kind()}")

    for i in range(0, len(chunks), batch):
        part = chunks[i : i + batch]
        vecs = embed_documents([c.text for c in part])
        store.upsert(settings.chunk_collection, part, vecs)
        print(f"  indexed {min(i + batch, len(chunks))}/{len(chunks)}", end="\r")

    n = store.count(settings.chunk_collection)
    print(f"\ndone: {n} vectors in '{settings.chunk_collection}' ({time.perf_counter() - t0:.1f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=64)
    build(ap.parse_args().batch)
