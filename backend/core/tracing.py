from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from backend.core.config import price_for


@dataclass
class LLMCall:
    model: str
    role: str  # "generate" | "judge" | "rewrite" | "grade" | "plan" | "summarize"
    prompt_tokens: int
    completion_tokens: int
    ms: float

    @property
    def cost_usd(self) -> float:
        p = price_for(self.model)
        return (self.prompt_tokens * p["input"] + self.completion_tokens * p["output"]) / 1_000_000


@dataclass
class Trace:
    """Collects timings and LLM usage for one run.

    Every plot that mentions cost or latency reads from here, so anything that spends
    time or tokens must be recorded through `span()` or `add_call()`.
    """

    t0: float = field(default_factory=time.perf_counter)
    timings: dict[str, float] = field(default_factory=dict)
    calls: list[LLMCall] = field(default_factory=list)
    extras: dict[str, Any] = field(default_factory=dict)

    @contextmanager
    def span(self, name: str):
        start = time.perf_counter()
        try:
            yield
        finally:
            self.timings[name] = self.timings.get(name, 0.0) + (time.perf_counter() - start) * 1000

    def add_call(self, call: LLMCall) -> None:
        self.calls.append(call)
        self.timings["llm:" + call.role] = self.timings.get("llm:" + call.role, 0.0) + call.ms

    def bump(self, key: str, amount: float = 1) -> None:
        self.extras[key] = self.extras.get(key, 0) + amount

    @property
    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.t0) * 1000

    @property
    def cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.calls)

    @property
    def prompt_tokens(self) -> int:
        return sum(c.prompt_tokens for c in self.calls)

    @property
    def completion_tokens(self) -> int:
        return sum(c.completion_tokens for c in self.calls)

    def call_dicts(self) -> list[dict[str, Any]]:
        return [
            {
                "model": c.model,
                "role": c.role,
                "prompt_tokens": c.prompt_tokens,
                "completion_tokens": c.completion_tokens,
                "ms": round(c.ms, 1),
                "cost_usd": c.cost_usd,
            }
            for c in self.calls
        ]
