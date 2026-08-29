from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "backend"
DATA_DIR = REPO_ROOT / "data"
CORPUS_DIR = DATA_DIR / "corpus"
REPORTS_DIR = REPO_ROOT / "reports"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-chat"
    deepseek_reasoner_model: str = "deepseek-reasoner"

    tavily_api_key: str = ""

    qdrant_url: str = "http://localhost:6333"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "ragevolution"

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "BAAI/bge-reranker-base"

    max_concurrency: int = 4

    # Dev frontends (Vite, Next). Override with CORS_ORIGINS in .env when deploying.
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Collections
    chunk_collection: str = "rag_lab_chunks"
    raptor_collection: str = "rag_lab_raptor"

    @property
    def db_path(self) -> Path:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return DATA_DIR / "runs.db"


settings = Settings()

# USD per 1M tokens. DeepSeek publishes cache-hit/cache-miss input tiers; we use the
# cache-miss (worst case) rate so reported cost is an upper bound rather than a
# flattering one. Update if pricing changes - every cost plot depends on this table.
PRICING: dict[str, dict[str, float]] = {
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek-reasoner": {"input": 0.55, "output": 2.19},
}
DEFAULT_PRICING = {"input": 0.27, "output": 1.10}


def price_for(model: str) -> dict[str, float]:
    return PRICING.get(model, DEFAULT_PRICING)
