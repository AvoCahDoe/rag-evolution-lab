from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any, Literal

from pydantic import BaseModel, Field

StepStatus = Literal["start", "update", "done", "error"]


class Chunk(BaseModel):
    """A unit of corpus text as stored in the vector index."""

    id: str
    doc_id: str
    title: str
    text: str
    ordinal: int = 0
    # RAPTOR uses level > 0 for summary nodes; leaf chunks are level 0.
    level: int = 0
    meta: dict[str, Any] = Field(default_factory=dict)


class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float
    rank: int
    # Which retriever produced it: "dense" | "bm25" | "rrf" | "rerank" | "graph" | "web"
    source: str = "dense"

    def as_context(self) -> str:
        return f"[{self.chunk.title}] {self.chunk.text}"


class GraphNode(BaseModel):
    id: str
    label: str
    kind: Literal["input", "process", "decision", "llm", "retrieval", "tool", "output"] = "process"


class GraphEdge(BaseModel):
    source: str
    target: str
    label: str = ""
    conditional: bool = False


class GraphSpec(BaseModel):
    """Static shape of an architecture, declared once, rendered by the frontend."""

    nodes: list[GraphNode]
    edges: list[GraphEdge]


class Step(BaseModel):
    """The single event type every architecture streams."""

    arch: str = ""
    stage: str
    node_id: str
    status: StepStatus = "update"
    payload: dict[str, Any] = Field(default_factory=dict)
    t_ms: int = 0


class Emitter:
    """Builds Steps with the architecture id and a run-relative timestamp filled in.

    Every architecture creates one at the top of `run` and calls it for each event, so
    `t_ms` is consistently measured from the same origin across all nine stages.
    """

    def __init__(self, arch_id: str) -> None:
        self.arch = arch_id
        self.t0 = time.perf_counter()

    def __call__(self, node_id: str, stage: str, status: StepStatus = "update", **payload: Any) -> Step:
        return Step(
            arch=self.arch,
            stage=stage,
            node_id=node_id,
            status=status,
            payload=payload,
            t_ms=int((time.perf_counter() - self.t0) * 1000),
        )

    def skip(self, node_id: str, stage: str, reason: str = "") -> Step:
        """A node that did not run still has to close, or the UI leaves it spinning."""
        return self(node_id, stage, "done", skipped=True, reason=reason)


class RunOptions(BaseModel):
    top_k: int = 5
    stream_tokens: bool = True
    # Injected adversarial document, used by the robustness eval.
    injected_doc: str | None = None
    # Free-form per-architecture overrides (thresholds, max loops...).
    overrides: dict[str, Any] = Field(default_factory=dict)


class RunResult(BaseModel):
    """Terminal payload of a run, also what the eval harness scores."""

    arch: str
    query: str
    answer: str = ""
    contexts: list[str] = Field(default_factory=list)
    retrieved_ids: list[str] = Field(default_factory=list)
    # Which corpus documents each retrieved item covers, aligned with retrieved_ids.
    # Leaf chunks cover exactly one document and can be inferred from the id, but a
    # RAPTOR summary or a GraphRAG community node covers many, and scoring those by id
    # prefix would report zero retrieval quality for stages that are working correctly.
    retrieved_docs: list[list[str]] = Field(default_factory=list)
    # Per-substep milliseconds: {"embed": 12, "search": 30, "rerank": 210, ...}
    timings: dict[str, float] = Field(default_factory=dict)
    llm_calls: list[dict[str, Any]] = Field(default_factory=list)
    cost_usd: float = 0.0
    total_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # Anything stage-specific the plots need (correction rate, hop count, tool calls...).
    extras: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class Architecture(ABC):
    """Base class for all nine stages. See .cursor/rules/architecture-contract.mdc."""

    id: str = "vX"
    name: str = ""
    tagline: str = ""
    graph_spec: GraphSpec

    @abstractmethod
    def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        """Async generator yielding Steps. Must end with a stage='final' Step."""
        raise NotImplementedError

    def describe(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "tagline": self.tagline,
            "graph": self.graph_spec.model_dump(),
        }


async def collect(arch: Architecture, query: str, opts: RunOptions | None = None) -> RunResult:
    """Drain an architecture's stream and return just the terminal RunResult.

    The eval harness uses this; the API streams the Steps instead.
    """
    opts = opts or RunOptions()
    result: RunResult | None = None
    async for step in arch.run(query, opts):
        if step.stage == "final":
            result = RunResult(**step.payload["result"])
    if result is None:
        result = RunResult(arch=arch.id, query=query, error="no final step emitted")
    return result
