from __future__ import annotations

from collections.abc import Sequence

from backend.core.base import RetrievedChunk

ANSWER_SYSTEM = (
    "You are a precise research assistant answering questions about human spaceflight. "
    "Answer only from the provided context. If the context does not contain the answer, "
    "say so plainly instead of guessing. Be concise: two to five sentences unless the "
    "question asks for a summary. Do not mention the context or the retrieval process."
)


def format_context(chunks: Sequence[RetrievedChunk]) -> str:
    if not chunks:
        return "(no context retrieved)"
    return "\n\n".join(
        f"[{i + 1}] {c.chunk.title}\n{c.chunk.text}" for i, c in enumerate(chunks)
    )


def answer_prompt(query: str, chunks: Sequence[RetrievedChunk]) -> str:
    return f"Context:\n{format_context(chunks)}\n\nQuestion: {query}\n\nAnswer:"


# Used when a stage deliberately answers without retrieval. ANSWER_SYSTEM forbids
# answering from parametric knowledge, so reusing it here makes the model refuse a
# question it was explicitly asked to answer from memory.
NO_CONTEXT_SYSTEM = (
    "You are a precise research assistant answering questions about human spaceflight. "
    "No documents were retrieved for this question, so answer from your own knowledge. "
    "Be concise. If you are genuinely unsure, say so rather than guessing."
)


def no_context_prompt(query: str) -> str:
    return (
        f"Question: {query}\n\n"
        "No documents were retrieved. Answer from your own knowledge, concisely."
    )
