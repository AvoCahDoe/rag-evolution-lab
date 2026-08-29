"""Local embeddings and reranking.

DeepSeek has no embeddings endpoint, so both live on this machine. Two backends:

* `sentence-transformers` on CUDA when torch sees a GPU. This is the fast path and the
  one the reported numbers are produced with.
* `fastembed` (ONNX, CPU) otherwise, so the lab still runs on a machine without a GPU.

Which backend served a run is recorded in the trace, because CPU ONNX is roughly two
orders of magnitude slower here and that would otherwise silently distort the latency
plots.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence

import numpy as np

from backend.core.config import settings

EMBED_DIM = 384

# bge models were trained with an asymmetric instruction on the query side only.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

_BATCH = 128


@functools.lru_cache(maxsize=1)
def _device() -> str:
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


@functools.lru_cache(maxsize=1)
def _st_model():
    """sentence-transformers bi-encoder, or None if torch/CUDA is unavailable."""
    if _device() != "cuda":
        return None
    try:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(settings.embedding_model, device="cuda")
    except Exception:
        return None


@functools.lru_cache(maxsize=1)
def _fastembed_model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=settings.embedding_model)


def backend_name() -> str:
    return "sentence-transformers/cuda" if _st_model() is not None else "fastembed/cpu"


def embed_documents(texts: Sequence[str]) -> list[list[float]]:
    texts = list(texts)
    if not texts:
        return []
    m = _st_model()
    if m is not None:
        vecs = m.encode(
            texts,
            batch_size=_BATCH,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return [v.tolist() for v in vecs]
    return [v.tolist() for v in _fastembed_model().embed(texts)]


def embed_query(text: str) -> list[float]:
    m = _st_model()
    if m is not None:
        v = m.encode(
            [QUERY_PREFIX + text], normalize_embeddings=True, convert_to_numpy=True
        )[0]
        return v.tolist()
    return next(iter(_fastembed_model().query_embed([text]))).tolist()


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    va, vb = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    return float(np.dot(va, vb) / denom) if denom else 0.0


@functools.lru_cache(maxsize=1)
def _cross_encoder():
    try:
        from sentence_transformers import CrossEncoder

        return CrossEncoder(settings.reranker_model, max_length=512, device=_device())
    except Exception:
        return None


def rerank(query: str, passages: Sequence[str]) -> tuple[list[float], str]:
    """Score passages against the query.

    Returns (scores, backend_name). The backend name reaches the reports so they state
    which reranker actually ran rather than which one was intended.
    """
    if not passages:
        return [], "none"
    ce = _cross_encoder()
    if ce is not None:
        scores = ce.predict([(query, p) for p in passages], show_progress_bar=False)
        return [float(s) for s in scores], f"cross-encoder/{_device()}"
    return _lexical_overlap(query, passages), "lexical-fallback"


def _lexical_overlap(query: str, passages: Sequence[str]) -> list[float]:
    """Degraded stand-in when sentence-transformers is unavailable.

    Weak on purpose - it should not flatter v2. Measures what fraction of the query's
    content words appear in the passage.
    """
    q = {w for w in _tokens(query) if len(w) > 2}
    if not q:
        return [0.0] * len(passages)
    return [len(q & set(_tokens(p))) / len(q) for p in passages]


def _tokens(text: str) -> list[str]:
    return [t for t in "".join(c.lower() if c.isalnum() else " " for c in text).split() if t]
