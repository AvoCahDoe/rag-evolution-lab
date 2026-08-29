"""Single place that knows which architectures exist and in what order.

Stages register here as they are built, so `--arch all` always means "every stage that
currently exists" and the evolution plots have a canonical x-axis.
"""

from __future__ import annotations

from backend.core.base import Architecture

_ORDER: list[str] = ["v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9"]
_CACHE: dict[str, Architecture] = {}


def _build(arch_id: str) -> Architecture:
    if arch_id == "v1":
        from backend.architectures.v1_vanilla import VanillaRAG

        return VanillaRAG()
    if arch_id == "v2":
        from backend.architectures.v2_advanced import AdvancedRAG

        return AdvancedRAG()
    if arch_id == "v3":
        from backend.architectures.v3_self_rag import SelfRAG

        return SelfRAG()
    if arch_id == "v4":
        from backend.architectures.v4_crag import CorrectiveRAG

        return CorrectiveRAG()
    if arch_id == "v5":
        from backend.architectures.v5_flare import FlareRAG

        return FlareRAG()
    if arch_id == "v6":
        from backend.architectures.v6_raptor import RaptorRAG

        return RaptorRAG()
    if arch_id == "v7":
        from backend.architectures.v7_graphrag import GraphRAG

        return GraphRAG()
    if arch_id == "v8":
        from backend.architectures.v8_agentic import AgenticRAG

        return AgenticRAG()
    if arch_id == "v9":
        from backend.architectures.v9_modular import ModularRAG

        return ModularRAG()
    raise KeyError(f"unknown architecture: {arch_id}")


def get(arch_id: str) -> Architecture:
    if arch_id not in _CACHE:
        _CACHE[arch_id] = _build(arch_id)
    return _CACHE[arch_id]


def registry_ids() -> list[str]:
    """Only the stages that are actually importable right now."""
    out = []
    for a in _ORDER:
        try:
            get(a)
            out.append(a)
        except Exception:
            continue
    return out


def all_architectures() -> list[Architecture]:
    return [get(a) for a in registry_ids()]
