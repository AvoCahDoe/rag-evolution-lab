"""External web search, behind a protocol so CRAG runs with or without an API key.

Without a key the lab still executes the full corrective branch - it just has nothing
external to fall back to. The provider name is recorded in the trace so a report never
claims a web-corrected answer that came from a stub.
"""

from __future__ import annotations

from typing import Protocol

from backend.core.base import Chunk, RetrievedChunk
from backend.core.config import settings


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, k: int = 3) -> list[RetrievedChunk]: ...


class NullSearch:
    name = "none"

    def search(self, query: str, k: int = 3) -> list[RetrievedChunk]:
        return []


class TavilySearch:
    name = "tavily"

    def __init__(self, api_key: str) -> None:
        from tavily import TavilyClient

        self.client = TavilyClient(api_key=api_key)

    def search(self, query: str, k: int = 3) -> list[RetrievedChunk]:
        try:
            res = self.client.search(query=query, max_results=k, search_depth="basic")
        except Exception:
            return []
        out = []
        for i, r in enumerate(res.get("results", [])[:k]):
            out.append(
                RetrievedChunk(
                    chunk=Chunk(
                        id=f"web::{i}",
                        doc_id="web",
                        title=r.get("title", "web result"),
                        text=r.get("content", ""),
                        meta={"url": r.get("url", "")},
                    ),
                    score=float(r.get("score", 0.0)),
                    rank=i,
                    source="web",
                )
            )
        return out


_provider: SearchProvider | None = None


def provider() -> SearchProvider:
    global _provider
    if _provider is None:
        if settings.tavily_api_key:
            try:
                _provider = TavilySearch(settings.tavily_api_key)
            except Exception:
                _provider = NullSearch()
        else:
            _provider = NullSearch()
    return _provider
