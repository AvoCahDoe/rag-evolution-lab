from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from backend.core.base import Chunk
from backend.core.config import CORPUS_DIR

CHUNK_TOKENS = 512
OVERLAP_TOKENS = 64


@functools.lru_cache(maxsize=1)
def _enc():
    import tiktoken

    return tiktoken.get_encoding("cl100k_base")


def n_tokens(text: str) -> int:
    return len(_enc().encode(text))


def load_docs(corpus_dir: Path | None = None) -> list[dict]:
    d = corpus_dir or CORPUS_DIR
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))]
    if not docs:
        raise SystemExit(f"no corpus in {d} - run: python -m backend.ingestion.fetch_corpus")
    return docs


def split_paragraphs(text: str) -> list[str]:
    """Paragraph-level units, keeping the section heading attached to what follows.

    Vanilla RAG is supposed to demonstrate the cost of naive fixed-size chunking, but
    slicing mid-word would be a strawman. Packing whole paragraphs to a token budget
    is the fair baseline: it still cuts across ideas, just not across words.
    """
    parts: list[str] = []
    heading = ""
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        if block.startswith("## "):
            heading = block[3:].strip()
            continue
        parts.append(f"{heading}: {block}" if heading else block)
    return parts


def chunk_doc(doc: dict, max_tokens: int = CHUNK_TOKENS, overlap: int = OVERLAP_TOKENS) -> list[Chunk]:
    enc = _enc()
    chunks: list[Chunk] = []
    buf: list[str] = []
    buf_tokens = 0

    def flush() -> None:
        nonlocal buf, buf_tokens
        if not buf:
            return
        text = "\n\n".join(buf).strip()
        chunks.append(
            Chunk(
                id=f"{doc['doc_id']}::{len(chunks)}",
                doc_id=doc["doc_id"],
                title=doc["title"],
                text=text,
                ordinal=len(chunks),
                level=0,
                meta={"url": doc.get("url", ""), "tokens": n_tokens(text)},
            )
        )
        if overlap and len(buf) > 1:
            tail = buf[-1]
            keep = enc.decode(enc.encode(tail)[-overlap:])
            buf, buf_tokens = [keep], n_tokens(keep)
        else:
            buf, buf_tokens = [], 0

    for para in split_paragraphs(doc["text"]):
        t = n_tokens(para)
        if t > max_tokens:  # single oversized paragraph: hard-split it
            ids = enc.encode(para)
            for i in range(0, len(ids), max_tokens):
                flush()
                buf, buf_tokens = [enc.decode(ids[i : i + max_tokens])], max_tokens
                flush()
            continue
        if buf_tokens + t > max_tokens:
            flush()
        buf.append(para)
        buf_tokens += t
    flush()
    return chunks


def chunk_corpus(corpus_dir: Path | None = None) -> list[Chunk]:
    out: list[Chunk] = []
    for doc in load_docs(corpus_dir):
        out.extend(chunk_doc(doc))
    return out
