"""FastAPI surface for the lab.

    uvicorn backend.main:app --reload

The only endpoint that matters is `/run`, which streams every Step an architecture emits
as it emits it. The frontend draws the stage's graph from `/architectures` and then
lights up nodes as their Steps arrive, so the events are the API: the same nine stages
are visibly different because their event streams are different, not because the UI
special-cases them.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.architectures.registry import all_architectures, get, registry_ids
from backend.core.base import RunOptions
from backend.core.config import REPORTS_DIR, settings
from backend.core.embeddings import backend_name
from backend.core.stores import recent_runs, vector_store_kind
from backend.eval.dataset import load_questions

app = FastAPI(title="RAG Evolution Lab", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    # The deployed showcase drives a local backend: browsers treat http://localhost as a
    # secure context, so a page on https://<deploy>.vercel.app can call it. Matching the
    # deploy domain by pattern avoids editing config for every preview URL.
    allow_origin_regex=r"https://[a-z0-9-]+\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    arch: str
    query: str
    top_k: int = 5
    stream_tokens: bool = True
    injected_doc: str | None = Field(
        default=None, description="Adversarial passage to splice into the retrieved set"
    )
    overrides: dict[str, Any] = Field(default_factory=dict)


def sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "architectures": registry_ids(),
        "vector_store": vector_store_kind(),
        "embeddings": backend_name(),
        "llm_model": settings.deepseek_chat_model,
        "deepseek_key_set": bool(settings.deepseek_api_key),
    }


@app.get("/architectures")
async def architectures() -> list[dict[str, Any]]:
    """Id, name, tagline and node/edge graph for each stage - everything the UI needs
    to render a stage before a single query has been run."""
    return [a.describe() for a in all_architectures()]


@app.get("/questions")
async def questions() -> list[dict[str, Any]]:
    return [q.model_dump() for q in load_questions()]


@app.post("/run")
async def run(req: RunRequest) -> StreamingResponse:
    if req.arch not in registry_ids():
        raise HTTPException(404, f"unknown architecture {req.arch}")
    arch = get(req.arch)
    opts = RunOptions(
        top_k=req.top_k,
        stream_tokens=req.stream_tokens,
        injected_doc=req.injected_doc,
        overrides=req.overrides,
    )

    async def gen():
        yield sse("meta", arch.describe())
        try:
            async for step in arch.run(req.query, opts):
                yield sse("step", step.model_dump())
                # Yield to the event loop so tokens reach the browser as they are
                # produced rather than in one burst when the generator finishes.
                await asyncio.sleep(0)
        except Exception as e:  # noqa: BLE001 - the stream must close cleanly
            yield sse("error", {"message": str(e), "type": type(e).__name__})
        yield sse("end", {"arch": arch.id})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/compare")
async def compare(req: RunRequest) -> StreamingResponse:
    """Run every stage on one query, interleaved, so the UI can race them side by side."""
    archs = all_architectures()
    opts = RunOptions(top_k=req.top_k, stream_tokens=req.stream_tokens,
                      injected_doc=req.injected_doc)

    async def gen():
        queue: asyncio.Queue = asyncio.Queue()

        async def drive(a):
            try:
                async for step in a.run(req.query, opts):
                    await queue.put(("step", step.model_dump()))
            except Exception as e:  # noqa: BLE001
                await queue.put(("error", {"arch": a.id, "message": str(e)}))
            await queue.put(("done", {"arch": a.id}))

        tasks = [asyncio.create_task(drive(a)) for a in archs]
        remaining = len(tasks)
        while remaining:
            kind, payload = await queue.get()
            if kind == "done":
                remaining -= 1
            yield sse(kind, payload)
        await asyncio.gather(*tasks, return_exceptions=True)
        yield sse("end", {"archs": [a.id for a in archs]})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/eval/results")
async def eval_results() -> dict[str, Any]:
    path = REPORTS_DIR / "eval_results.json"
    if not path.exists():
        raise HTTPException(404, "no eval results yet - run python -m backend.eval.gate --arch all")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/eval/report/{arch}")
async def eval_report(arch: str) -> dict[str, str]:
    path = REPORTS_DIR / arch / "report.md"
    if not path.exists():
        raise HTTPException(404, f"no report for {arch}")
    return {"arch": arch, "markdown": path.read_text(encoding="utf-8")}


@app.get("/plots")
async def plots() -> list[dict[str, str]]:
    """Plot data is served as JSON so the frontend can redraw natively; the PNGs next to
    them are the same figures for the reports."""
    data_dir = REPORTS_DIR / "plots" / "data"
    if not data_dir.exists():
        return []
    return [{"name": p.stem, "url": f"/plots/{p.stem}"} for p in sorted(data_dir.glob("*.json"))]


@app.get("/plots/{name}")
async def plot(name: str) -> Any:
    path = (REPORTS_DIR / "plots" / "data" / f"{Path(name).name}.json").resolve()
    if not path.is_file() or REPORTS_DIR.resolve() not in path.parents:
        raise HTTPException(404, f"no plot {name}")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/runs")
async def runs(limit: int = 50) -> list[dict[str, Any]]:
    return recent_runs(limit)
