from __future__ import annotations

import json
import re
import time
from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncOpenAI
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from backend.core.config import settings
from backend.core.tracing import LLMCall, Trace

_client: AsyncOpenAI | None = None


def client() -> AsyncOpenAI:
    """DeepSeek speaks the OpenAI wire format, so we reuse the OpenAI SDK."""
    global _client
    if _client is None:
        if not settings.deepseek_api_key:
            raise RuntimeError("DEEPSEEK_API_KEY is not set - see backend/.env.example")
        _client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            timeout=180.0,
            max_retries=0,  # tenacity handles retries so we can log them
        )
    return _client


class LLMError(RuntimeError):
    pass


def _usage(resp: Any) -> tuple[int, int]:
    u = getattr(resp, "usage", None)
    if u is None:
        return 0, 0
    return int(u.prompt_tokens or 0), int(u.completion_tokens or 0)


class LLM:
    """Thin DeepSeek wrapper that records every call into a Trace.

    Architectures must call through this rather than the SDK directly, otherwise the
    cost and latency plots silently under-report.
    """

    def __init__(self, trace: Trace, model: str | None = None) -> None:
        self.trace = trace
        self.model = model or settings.deepseek_chat_model

    @retry(
        reraise=True,
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1.5, min=2, max=30),
        retry=retry_if_exception_type(Exception),
    )
    async def _create(self, **kwargs: Any) -> Any:
        return await client().chat.completions.create(**kwargs)

    async def complete(
        self,
        prompt: str,
        *,
        role: str = "generate",
        system: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        model: str | None = None,
        logprobs: bool = False,
        stop: list[str] | None = None,
    ) -> tuple[str, Any]:
        """Returns (text, raw_choice). raw_choice exposes logprobs for FLARE."""
        model = model or self.model
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}
        ]
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if stop:
            kwargs["stop"] = stop
        if logprobs:
            kwargs["logprobs"] = True
            kwargs["top_logprobs"] = 1
        t = time.perf_counter()
        resp = await self._create(**kwargs)
        ms = (time.perf_counter() - t) * 1000
        pt, ct = _usage(resp)
        self.trace.add_call(LLMCall(model=model, role=role, prompt_tokens=pt, completion_tokens=ct, ms=ms))
        choice = resp.choices[0]
        return (choice.message.content or ""), choice

    async def stream(
        self,
        prompt: str,
        *,
        role: str = "generate",
        system: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        model: str | None = None,
    ) -> AsyncIterator[str]:
        """Yields text deltas. Usage is recorded once the stream closes."""
        model = model or self.model
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}
        ]
        t = time.perf_counter()
        stream = await self._create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
            stream_options={"include_usage": True},
        )
        pt = ct = 0
        async for chunk in stream:
            if getattr(chunk, "usage", None):
                pt, ct = _usage(chunk)
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
        ms = (time.perf_counter() - t) * 1000
        self.trace.add_call(LLMCall(model=model, role=role, prompt_tokens=pt, completion_tokens=ct, ms=ms))

    async def json(
        self,
        prompt: str,
        *,
        role: str = "judge",
        system: str | None = None,
        default: dict[str, Any] | None = None,
        max_tokens: int = 700,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Structured call. Falls back to `default` rather than raising, because a
        single malformed judge response should not abort a 25-question sweep."""
        sys = (system or "") + "\nRespond with a single valid JSON object and nothing else."
        text, _ = await self.complete(
            prompt,
            role=role,
            system=sys.strip(),
            temperature=0.0,
            max_tokens=max_tokens,
            model=model,
        )
        parsed = extract_json(text)
        if parsed is None:
            return dict(default or {})
        return parsed


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    candidates = [text]
    m = _FENCE.search(text)
    if m:
        candidates.insert(0, m.group(1))
    brace = text.find("{")
    if brace != -1:
        candidates.append(text[brace : text.rfind("}") + 1])
    for c in candidates:
        try:
            v = json.loads(c.strip())
            if isinstance(v, dict):
                return v
        except Exception:
            continue
    return None
