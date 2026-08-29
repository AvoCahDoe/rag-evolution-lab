"""Stage 8 - Agentic RAG.

Stages 1-7 each hard-code one retrieval strategy. Each is the right choice for some
questions and the wrong one for others: flat search wins on pointed facts, the tree wins
on overviews, the graph wins on joins. A fixed pipeline has to pick one in advance,
before it knows what the question needs.

Here the model picks, per query, and can pick more than once: retrieval is a tool it
calls in a loop, deciding after each observation whether it has enough. That flexibility
is bought with latency, tokens and non-determinism, and the point of this stage in the
comparison is to show the size of that bill, not only the accuracy.

Written as an explicit async state machine rather than with a graph framework: the loop
is a dozen lines, every transition already has to emit a Step for the UI, and a
framework would add a scheduler between the decision and the event stream without
removing any of the code that matters.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from backend.architectures.v1_vanilla import build_result, chunk_previews, inject_poison
from backend.core.base import (
    Architecture,
    Chunk,
    Emitter,
    GraphEdge,
    GraphNode,
    GraphSpec,
    RetrievedChunk,
    RunOptions,
    Step,
)
from backend.core.config import settings
from backend.core.graph_query import (
    community_search,
    docs_for,
    entities_as_context,
    seed_entities,
    traverse,
)
from backend.core.llm import LLM
from backend.core.prompts import ANSWER_SYSTEM, format_context
from backend.core.retrieval import hybrid_search
from backend.core.search import provider
from backend.core.tracing import Trace
from backend.core.embeddings import embed_query
from backend.core.stores import vector_store

MAX_STEPS = 5

TOOLS = {
    "vector_search": "Search the corpus for passages matching a query string. Best for specific facts stated in one place. args: {\"query\": \"...\"}",
    "tree_search": "Search the hierarchical summary tree, which holds summaries of groups of passages. Best for overviews, comparisons and 'summarise X' questions. args: {\"query\": \"...\"}",
    "graph_query": "Look up entities and the relationships between them. Best when the question links two things via a third (a person who flew two missions, a vehicle used by two programmes). args: {\"entity\": \"...\"}",
    "web_search": "Search the public web. Only useful if the corpus genuinely lacks the answer. args: {\"query\": \"...\"}",
    "calculator": "Evaluate an arithmetic expression. args: {\"expression\": \"12 * 3 + 1\"}",
    "finish": "Stop and write the answer. Use as soon as the evidence is sufficient. args: {}",
}

PLANNER = """You are answering a question about human spaceflight by calling tools.

Question: {q}

Tools:
{tools}

What you have gathered so far:
{observations}

Choose the single next action. Once you have enough evidence, choose finish: each extra
call costs time and money, and repeating a search you have already run gathers nothing.
You may not finish before gathering any evidence - with nothing gathered, retrieve first.

JSON: {{"thought": "one sentence", "tool": "tool_name", "args": {{...}}}}"""


def calculator(expression: str) -> str:
    """Arithmetic only. `eval` on model output would be a remote code execution hole."""
    allowed = set("0123456789+-*/(). %")
    expr = str(expression)
    if not expr or set(expr) - allowed or len(expr) > 120:
        return "refused: expression must be plain arithmetic"
    try:
        return str(eval(expr, {"__builtins__": {}}, {}))  # noqa: S307 - charset-restricted above
    except Exception as e:
        return f"error: {e}"


class AgenticRAG(Architecture):
    id = "v8"
    name = "Agentic RAG"
    tagline = "The model chooses its own retrieval strategy, one tool call at a time, until it has enough."

    graph_spec = GraphSpec(
        nodes=[
            GraphNode(id="query", label="Query", kind="input"),
            GraphNode(id="plan", label="Planner", kind="llm"),
            GraphNode(id="vector_search", label="Vector search", kind="tool"),
            GraphNode(id="tree_search", label="Tree search", kind="tool"),
            GraphNode(id="graph_query", label="Graph query", kind="tool"),
            GraphNode(id="web_search", label="Web search", kind="tool"),
            GraphNode(id="calculator", label="Calculator", kind="tool"),
            GraphNode(id="observe", label="Observation", kind="process"),
            GraphNode(id="generate", label="Synthesise answer", kind="llm"),
            GraphNode(id="answer", label="Answer", kind="output"),
        ],
        edges=[
            GraphEdge(source="query", target="plan"),
            GraphEdge(source="plan", target="vector_search", conditional=True),
            GraphEdge(source="plan", target="tree_search", conditional=True),
            GraphEdge(source="plan", target="graph_query", conditional=True),
            GraphEdge(source="plan", target="web_search", conditional=True),
            GraphEdge(source="plan", target="calculator", conditional=True),
            GraphEdge(source="plan", target="generate", label="finish", conditional=True),
            GraphEdge(source="vector_search", target="observe"),
            GraphEdge(source="tree_search", target="observe"),
            GraphEdge(source="graph_query", target="observe"),
            GraphEdge(source="web_search", target="observe"),
            GraphEdge(source="calculator", target="observe"),
            GraphEdge(source="observe", target="plan", label="loop"),
            GraphEdge(source="generate", target="answer"),
        ],
    )

    def _run_tool(self, tool: str, args: dict[str, Any]) -> tuple[list[RetrievedChunk], str]:
        """Returns (chunks added to the evidence pool, short text observation)."""
        if tool == "vector_search":
            hits, _ = hybrid_search(str(args.get("query", "")), 5, candidate_k=16)
            return hits, f"{len(hits)} passages"
        if tool == "tree_search":
            q = str(args.get("query", ""))
            hits = vector_store().search(settings.raptor_collection, embed_query(q), 4)
            return hits, f"{len(hits)} summary nodes"
        if tool == "graph_query":
            q = str(args.get("entity") or args.get("query", ""))
            seeds = seed_entities(q, 4)
            walked, _ = traverse([s.chunk.meta.get("key", "") for s in seeds], 2)
            hits = entities_as_context(walked, limit=12) or community_search(q, 2)
            return hits, f"{len(hits)} entities and relations"
        if tool == "web_search":
            search = provider()
            if search.name == "none":
                return [], "web search unavailable (no API key configured)"
            hits = search.search(str(args.get("query", "")), 3)
            return hits, f"{len(hits)} web results"
        if tool == "calculator":
            return [], calculator(args.get("expression", ""))
        return [], f"unknown tool {tool}"

    async def run(self, query: str, opts: RunOptions) -> AsyncIterator[Step]:
        trace = Trace()
        emit = Emitter(self.id)
        llm = LLM(trace)
        max_steps = int(opts.overrides.get("max_steps", MAX_STEPS))

        yield emit("query", "input", "done", query=query)

        evidence: list[RetrievedChunk] = []
        seen: set[str] = set()
        observations: list[str] = []
        tools_used: list[str] = []
        calls = 0
        finished = False

        tool_help = "\n".join(f"- {name}: {desc}" for name, desc in TOOLS.items())

        for step_i in range(max_steps):
            yield emit("plan", "plan", "start", iteration=step_i + 1)
            plan = await llm.json(
                PLANNER.format(
                    q=query,
                    tools=tool_help,
                    observations="\n".join(observations) or "(nothing yet)",
                ),
                role="plan",
                model=settings.deepseek_reasoner_model if step_i == 0 else None,
                default={"thought": "fall back to a plain search", "tool": "vector_search",
                         "args": {"query": query}},
                max_tokens=400,
            )
            tool = str(plan.get("tool", "vector_search"))
            args = plan.get("args") if isinstance(plan.get("args"), dict) else {}
            thought = str(plan.get("thought", ""))[:300]
            yield emit("plan", "plan", "done", iteration=step_i + 1, tool=tool,
                       args=args, thought=thought)

            if tool == "finish" and not evidence:
                # A planner that finishes on its first move answers from parametric
                # memory, which is the failure mode retrieval exists to prevent. The
                # prompt asks it not to; this makes it impossible.
                yield emit("plan", "plan", "update", iteration=step_i + 1,
                           overridden="finish with no evidence")
                tool, args = "vector_search", {"query": query}

            if tool == "finish":
                finished = True
                for name in TOOLS:
                    if name not in {"finish", *tools_used}:
                        yield emit.skip(name, "tool", "not chosen by the planner")
                break

            if tool not in TOOLS:
                observations.append(f"[{tool}] unknown tool; falling back to vector_search")
                tool, args = "vector_search", {"query": query}

            calls += 1
            tools_used.append(tool)
            yield emit(tool, "tool", "start", args=args, iteration=step_i + 1)
            with trace.span(f"tool:{tool}"):
                hits, note = self._run_tool(tool, args)
            fresh = [h for h in hits if h.chunk.id not in seen]
            for h in fresh:
                seen.add(h.chunk.id)
            evidence.extend(fresh)
            yield emit(tool, "tool", "done", note=note, added=len(fresh),
                       chunks=chunk_previews(fresh))

            yield emit("observe", "plan", "done", iteration=step_i + 1,
                       observation=note, evidence=len(evidence))
            observations.append(
                f"[{tool} {json.dumps(args)[:120]}] {note}. "
                + " | ".join(h.chunk.title for h in fresh[:5])
            )

        if not finished:
            for name in TOOLS:
                if name not in {"finish", *tools_used}:
                    yield emit.skip(name, "tool", "not chosen by the planner")

        if opts.injected_doc:
            evidence = inject_poison(evidence, opts.injected_doc)

        # The pool can hold everything from five different tools; the generator sees the
        # top slice so the context stays comparable in size to the other stages.
        evidence = evidence[: max(opts.top_k * 3, 12)]
        for i, h in enumerate(evidence):
            h.rank = i

        trace.extras.update(
            {
                "tool_calls": calls,
                "tools_used": tools_used,
                "finished_early": finished,
                "loop_depth": calls,
            }
        )

        yield emit("generate", "generate", "start", evidence=len(evidence))
        prompt = (
            f"Evidence gathered by tool calls:\n{format_context(evidence)[:20000]}\n\n"
            f"Question: {query}\n\nAnswer:"
        )
        answer = ""
        with trace.span("generate"):
            if opts.stream_tokens:
                async for delta in llm.stream(prompt, role="generate", system=ANSWER_SYSTEM):
                    answer += delta
                    yield emit("generate", "generate", "update", delta=delta)
            else:
                answer, _ = await llm.complete(prompt, role="generate", system=ANSWER_SYSTEM)
        yield emit("generate", "generate", "done", chars=len(answer))

        result = build_result(self.id, query, answer, evidence, trace, docs_fn=agent_docs)
        yield emit("answer", "final", "done", result=result.model_dump())


def agent_docs(chunk: Chunk) -> list[str]:
    """Evidence can be a leaf chunk, a tree summary, a graph node or a web result."""
    if chunk.doc_id in {"graph", "community", "entity"}:
        return docs_for(chunk)
    if chunk.id.startswith("raptor::"):
        from backend.architectures.v6_raptor import source_docs

        return source_docs(chunk)
    return [chunk.id.split("::", 1)[0]]
