# RAG Evolution Lab — Portfolio Project Plan

**Goal:** Build one interactive, educational portfolio site that lets a visitor run the *same query* through 9 generations of RAG architecture, watch the pipeline execute step-by-step, and see why each generation exists (what broke in the previous one). Built and shipped using Cursor.

---

## 0. The Pitch (what goes on your portfolio landing page)

> "RAG Evolution Lab — type one question, run it through 9 real RAG architectures (Vanilla → Modular/Multi-Agent), and watch retrieval, grading, correction, and reasoning happen live, side by side."

This is a stronger portfolio piece than "I built a RAG chatbot" because it demonstrates: system design judgment, evaluation rigor, and the ability to explain trade-offs — the actual skill recruiters/clients are trying to detect.

---

## 1. High-Level Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Frontend (Next.js + Tailwind + Framer Motion)           │
│  - Query box (shared across all modes)                  │
│  - Mode switcher: 9 architecture tabs                    │
│  - Live pipeline visualizer (animated node graph)        │
│  - Side-by-side compare mode (2 architectures at once)   │
│  - Metrics dashboard (per-run scorecards)                │
└─────────────────────────────────────────────────────────┘
                         │  WebSocket / SSE (stream steps)
┌─────────────────────────────────────────────────────────┐
│  Backend (FastAPI, Python)                               │
│  - One module per architecture (see Section 2)           │
│  - Shared corpus + shared embedding store                │
│  - Orchestration layer (LangGraph) exposes each stage's  │
│    intermediate steps as streamed events                 │
│  - Evaluation layer (RAGAS/DeepEval) scores every run     │
└─────────────────────────────────────────────────────────┘
                         │
┌─────────────────────────────────────────────────────────┐
│  Data layer                                              │
│  - Vector DB: Qdrant (docker, local)                     │
│  - Graph DB: Neo4j (for GraphRAG/HippoRAG/LightRAG)      │
│  - SQLite: run logs + eval scores (for the dashboard)     │
└─────────────────────────────────────────────────────────┘
```

**Why this shape:** one shared corpus + shared query means every architecture is judged on identical inputs — that's what makes the comparison mode meaningful and honest instead of cherry-picked.

**Pick one small, coherent corpus** so results are legible on the frontend, e.g. 50–150 docs: a set of Wikipedia articles on one domain (space missions, a company's 10-Ks, a game's lore wiki). Avoid huge/messy corpora — you want visitors to be able to sanity-check answers themselves.

---

## 2. The 9 Modules — Frameworks, Build Notes, Eval Metrics, Upgrade Reason

For each stage: **what to build → frameworks → what breaks (why the next stage exists) → metrics to visualize**

### Stage 1 — Vanilla RAG
- **Build:** fixed-size chunking → embed → top-k cosine similarity → stuff into prompt → generate.
- **Frameworks:** `LangChain` or raw `openai`/`anthropic` SDK + `Qdrant`/`Chroma` + a sentence-embedding model (`text-embedding-3-small` or `bge-small-en`).
- **Metrics to show:** retrieval precision@k, context relevance, answer faithfulness (RAGAS).
- **Reason to upgrade →** irrelevant chunks get blindly trusted; no reranking; chunking cuts context mid-thought.

### Stage 2 — Advanced RAG
- **Build:** add query rewriting/HyDE, hybrid search (BM25 + dense via `rank_bm25` or Qdrant hybrid), cross-encoder reranker (`bge-reranker` or Cohere Rerank), contextual compression.
- **Frameworks:** `LangChain` retrievers + `sentence-transformers` cross-encoders, or `LlamaIndex` query pipelines.
- **Metrics:** retrieval precision/recall lift vs. Stage 1, MRR (mean reciprocal rank), latency added by reranking.
- **Reason to upgrade →** still a fixed sequential pipeline; if retrieval is bad, generation has no way to notice.

### Stage 3 — Self-RAG
- **Build:** implement reflection-token style gating — a small classifier/LLM call decides (a) retrieve or not, (b) is this passage relevant, (c) is the answer supported.
- **Frameworks:** can approximate with `LangGraph` conditional edges + a judge-LLM call, since training real reflection tokens needs fine-tuning (out of scope for a portfolio — simulate the behavior with prompted judges, and say so explicitly on the UI).
- **Metrics:** % of queries where retrieval was skipped correctly, groundedness score, hallucination rate vs Stage 2.
- **Reason to upgrade →** self-critique alone doesn't fix bad retrieval, it only flags it; no external fallback.

### Stage 4 — CRAG (Corrective RAG)
- **Build:** lightweight retrieval evaluator scores docs correct/ambiguous/incorrect → on low confidence, trigger live web search fallback (e.g. Tavily/Serper API) → decompose docs into "knowledge strips" before use.
- **Frameworks:** `LangGraph` for the branch logic, `Tavily Search API` for the web fallback.
- **Metrics:** correction-trigger rate, faithfulness after correction vs before, answer relevance.
- **Reason to upgrade →** still single-hop; can't synthesize across multiple documents or do iterative reasoning.

### Stage 5 — FLARE (active retrieval during generation)
- **Build:** generate sentence-by-sentence; whenever next-token confidence drops below a threshold, pause, form a query from the draft, retrieve, resume.
- **Frameworks:** custom loop on top of `LangChain`/raw API using logprobs (OpenAI/Anthropic expose token-level confidence or you approximate via self-consistency).
- **Metrics:** number of retrieval interruptions per answer, faithfulness on long-form answers specifically (this is where FLARE shines vs single-shot).
- **Reason to upgrade →** still flat vector search — no structural/relational understanding of the corpus; can't answer "what connects to what."

### Stage 6 — RAPTOR (hierarchical retrieval)
- **Build:** recursive clustering + summarization tree at ingestion time (leaf chunks → cluster summaries → summary-of-summaries); retrieval can pull any level.
- **Frameworks:** official `RAPTOR` reference repo, or reimplement with `sklearn`/`UMAP` + `GMM` clustering + LLM summarization calls.
- **Metrics:** performance on "global" vs "local" queries split explicitly, so the UI can show *why* hierarchy matters (ask a detail question vs. a "summarize everything" question).
- **Reason to upgrade →** hierarchy still lacks explicit relational/entity structure — can't do multi-hop "who is connected to whom."

### Stage 7 — GraphRAG
- **Build:** entity/relationship extraction at ingestion (LLM-based NER + relation extraction) → build a knowledge graph → community detection for hierarchical summaries → graph traversal at query time.
- **Frameworks:** Microsoft's `graphrag` package, or lighter alternatives: `LightRAG` (graph + vector hybrid, cheaper) or `HippoRAG` (PageRank-based). `Neo4j` as the graph store, visualized with `neo4j-viz` or `react-force-graph` on the frontend.
- **Metrics:** multi-hop question accuracy, "global sensemaking" query quality (compare directly against Stage 1/2 on the same multi-hop questions — this is your best demo).
- **Reason to upgrade →** graph construction is expensive/static; doesn't let the model dynamically choose a retrieval strategy per query.

### Stage 8 — Agentic RAG
- **Build:** LLM-as-planner in a loop; retrieval is one tool among several (vector search, graph query, web search, calculator/SQL); model decides to rewrite queries, chain multi-hop calls, and stop when satisfied.
- **Frameworks:** `LangGraph` (best fit for visualizing agent state transitions) or `CrewAI`. Add explicit tool-call traces to your event stream — this is your most visually impressive tab.
- **Metrics:** task success rate, average tool calls per query, cost/latency per query (this is where you show the *cost* of autonomy).
- **Reason to upgrade →** reliability/cost/observability get harder as loops grow; single-agent orchestration struggles with tool/data diversity.

### Stage 9 — Modular / Multi-Agent RAG
- **Build:** specialized sub-agents (router, retriever, grader, critic, synthesizer) orchestrated as a graph, not a pipeline; add a guardrail/security layer (prompt-injection detection on retrieved content).
- **Frameworks:** `LangGraph` multi-agent graphs, or `AutoRAG`/`FlashRAG` for automated module selection as a case study you narrate rather than fully reimplement (these are research tools, so summarizing their approach on the UI is enough).
- **Metrics:** end-to-end accuracy vs. all previous stages, adversarial robustness (run a basic prompt-injection/poisoned-doc test — reference `SafeRAG`'s attack categories — and show pass/fail per architecture, which makes for a great closing demo: "look how much more robust the modular pipeline is").

---

## 3. Evaluation Framework (shared across all 9 stages)

Use one consistent evaluation harness so every scorecard on the site is directly comparable.

| Metric | What it measures | Tool |
|---|---|---|
| Context precision / recall | Did we retrieve the right chunks | RAGAS |
| Faithfulness | Is the answer supported by retrieved context | RAGAS / DeepEval |
| Answer relevance | Does the answer address the question | RAGAS |
| Groundedness | No unsupported claims | TruLens or DeepEval |
| Multi-hop accuracy | Correct on questions needing 2+ facts | custom eval set you write (10–20 Qs) |
| Latency | Time to first token / total | your own timer middleware |
| Cost | $ per query (token counting) | `tiktoken` + provider pricing table |
| Adversarial robustness | Resists injected/poisoned docs | small custom red-team set (5–10 crafted docs) |

Build a **fixed eval set of ~20–30 questions** up front, split into: factual/simple, multi-hop, "global/summarize," and adversarial. Run all 9 architectures against the same set. This is the single highest-leverage thing you can build first — it's what makes every later comparison on the site credible instead of vibes-based.

---

## 4. Frontend — Maximal Visualization Spec

Goal: every architecture gets a *distinct, purpose-built visual*, not the same chart reused nine times. Below is a library-by-library breakdown mapped to exactly what each one renders, so nothing is decorative — every library earns its place.

### 4.1 Core stack

| Layer | Library | Role |
|---|---|---|
| Framework | `Next.js 14+ (App Router)` | routing, SSR, streaming RPC to backend |
| Styling | `Tailwind CSS` + `shadcn/ui` (Radix under the hood) | consistent design system, accessible primitives (tabs, dialogs, tooltips, sliders) |
| State | `Zustand` | shared query/run state across tabs & compare mode |
| Data fetching / streaming | `@microsoft/fetch-event-source` or native `EventSource`, wrapped with `@tanstack/react-query` for caching eval results | live step-by-step streaming + cached scorecards |
| Animation (general) | `Framer Motion` | tab transitions, node pulses, panel expand/collapse, staggered list reveals |
| Animation (physics/spring) | `react-spring` (or `@react-spring/web`) | bouncy score-counter reveals, drag interactions in compare mode |
| Icons | `lucide-react` | consistent iconography per architecture family |

### 4.2 Per-visualization library map

| Visual | Library | Where it's used |
|---|---|---|
| **Pipeline flow diagrams** | `react-flow` (`@xyflow/react`) | Stages 1–5, 8, 9 — animated node graph (retrieve → grade → correct → generate), nodes light up as SSE events stream in, edges animate direction of data flow |
| **Hierarchical tree** | `react-d3-tree` or custom `d3-hierarchy` + SVG | Stage 6 (RAPTOR) — recursive cluster/summary tree, collapsible, click a node to see the summary text at that level |
| **Knowledge graph** | `react-force-graph` (2D or 3D variant) or `Sigma.js` (via `react-sigma`) | Stage 7 (GraphRAG/LightRAG/HippoRAG) — force-directed entity/relationship graph, traversal path highlighted in a different color as the query walks the graph |
| **Agent state machine** | `react-flow` with custom node types + `xstate` for the underlying state logic | Stage 8/9 — visualize planner decisions, tool calls, loop iterations as a live state diagram, not just a static flowchart |
| **Radar / scorecards** | `Recharts` (RadarChart) | per-architecture metric scorecards (faithfulness, relevance, precision, latency, cost) |
| **Comparison bar/line charts** | `Recharts` or `visx` (Airbnb) if you want fully custom D3-grade control | compare mode — side-by-side metric bars, latency-over-query-length line chart |
| **Cost/latency sparkline trends** | `visx` sparklines or `Tremor` (React dashboard components built on Recharts) | small inline trend indicators next to each scorecard |
| **Token/attention heatmap** | custom SVG + `d3-scale` (color scales) | optional deep-dive: show which retrieved chunk tokens most influenced the final answer |
| **Live token streaming text** | `react-markdown` + custom typewriter effect (`Framer Motion` `AnimatePresence` per character/word chunk) | the actual generated answer streaming in, per architecture tab |
| **Confidence/threshold gauges** | `react-circular-progressbar` or custom SVG arc | Self-RAG's retrieve/don't-retrieve confidence, FLARE's per-sentence confidence dips |
| **Timeline scrubber** | custom component using `Framer Motion` drag constraints | "replay" a completed run step-by-step after the fact, scrub back and forth through the pipeline like a video timeline |
| **Diff viewer** | `react-diff-viewer-continued` | CRAG's "before correction vs after correction" answer diff, or comparing two architectures' answers directly |
| **Adversarial injection UI** | `shadcn/ui` Dialog + `react-hook-form` | toggle to inject a poisoned doc, form to author a custom prompt-injection string and watch which architectures catch it |
| **Code snippet panels** | `react-syntax-highlighter` (or `Shiki` via `next-mdx-remote` if docs are MDX) | collapsible "how it works" code per stage |
| **3D flourish (optional, high-impact)** | `React Three Fiber` (`@react-three/fiber`) + `drei` | landing page hero — an animated 3D particle/graph visualization representing "9 architectures converging," purely decorative but strong first impression |
| **Command palette** | `cmdk` (same lib powering shadcn's command menu) | quick-jump between architectures, "run adversarial test," "compare X vs Y" via keyboard (⌘K) — reads as a polished, non-toy product |
| **Toasts/notifications** | `sonner` | "retrieval triggered web fallback," "graph traversal found 3 hops," etc. as they happen live |
| **Confetti / success moment** | `canvas-confetti` (via a small React wrapper) | fun, optional — fire when the adversarial demo shows the modular pipeline catching an attack that earlier stages missed |

### 4.3 Page/interaction structure

- **Landing page:** R3F hero + one-line pitch + "Try it" CTA → jumps straight into Stage 1 tab with a pre-filled sample query.
- **Architecture tab (×9):** left = "why this exists" callout + code panel; center = live `react-flow`/graph/tree visualization; right = streaming answer + Recharts radar scorecard. Bottom = timeline scrubber to replay the run.
- **Compare mode:** split-screen, same query fired at two selected architectures simultaneously, diffed answers (`react-diff-viewer-continued`), side-by-side radar overlay (Recharts supports multiple series on one radar — overlay both architectures on a single chart for a strong "aha" visual).
- **Adversarial mode:** single shared corpus + inject dialog + a 3×3 grid (one cell per architecture) showing pass/fail badges as the same poisoned query runs across all nine — this is the most "shareable" screen, design it to look good as a screenshot on its own.
- **Command palette (⌘K)** everywhere for fast navigation between all of the above.

### 4.4 Build-order note for visuals specifically

Don't build all visualizations up front. Sequence:
1. Get the `react-flow` pipeline diagram + SSE streaming working for Stage 1 only — this is the hardest plumbing (event streaming → live node updates) and every other stage reuses it.
2. Add Recharts scorecards once the eval harness (Section 3) is producing real numbers.
3. Add the tree (RAPTOR) and force-graph (GraphRAG) visualizations — these are the two most portfolio-impressive but also the most bespoke, budget real time.
4. Add compare mode, timeline scrubber, and adversarial grid last — they're composition of things you've already built, not new plumbing.
5. R3F hero, confetti, command palette are pure polish — do them in the final week only if time allows; never let them block a working core demo.

---

## 5. Implementation Plan in Cursor

### Setup
1. Monorepo layout:
   ```
   rag-evolution-lab/
     backend/
       architectures/
         v1_vanilla.py
         v2_advanced.py
         v3_self_rag.py
         v4_crag.py
         v5_flare.py
         v6_raptor.py
         v7_graphrag.py
         v8_agentic.py
         v9_modular.py
       eval/
         eval_set.json
         run_eval.py
       ingestion/
       main.py  (FastAPI app, SSE endpoints)
     frontend/
       app/
       components/
     data/
       corpus/
   ```
2. In Cursor: create a `.cursor/rules` (or `.cursorrules`) file describing the project conventions — e.g. "each architecture module must implement a common `run(query) -> AsyncIterator[Step]` interface so the frontend event stream is uniform." This one convention is what keeps 9 separate implementations consistent and lets Cursor's agent mode generate new stages that plug into the existing UI without rework.
3. Use Cursor's **Composer/Agent mode** per stage: give it the module interface + the relevant paper/description + ask it to implement stage N reusing stage N-1's code where logic overlaps (e.g., CRAG reuses Advanced RAG's retriever, just adds the grader).

### Suggested build order (also your natural portfolio narrative order)
1. **Week 1:** Data layer + ingestion + Vanilla RAG + eval harness (get the scoring pipeline working end-to-end before anything else — everything downstream depends on it).
2. **Week 2:** Advanced RAG, CRAG, Self-RAG (these three share ~80% of code — build as one family).
3. **Week 3:** FLARE + RAPTOR (introduce hierarchical/streaming retrieval).
4. **Week 4:** GraphRAG (+ LightRAG or HippoRAG as a bonus variant) — heaviest lift, budget extra time for graph ingestion.
5. **Week 5:** Agentic RAG + Modular/Multi-agent RAG (LangGraph-heavy).
6. **Week 6:** Frontend — pipeline visualizer, compare mode, scorecards, adversarial demo, polish, deploy.

### Deployment
- Backend: Fly.io / Railway (needs persistent Qdrant + Neo4j — use their managed add-ons or self-host in the same container for a portfolio-scale demo).
- Frontend: Vercel.
- Keep an eval results JSON committed to the repo so the site can show pre-computed scorecards even if live LLM calls are rate-limited/expensive for visitors — let visitors optionally "run live" but always show cached results by default.

---

## 6. What Makes This a Strong Portfolio Piece (keep this framing in the README)

- It's not "a RAG chatbot" — it's **a demonstrated understanding of why each architecture exists**, backed by a shared, honest evaluation harness.
- The adversarial-robustness demo is a strong differentiator — most portfolio RAG projects never touch security/robustness.
- The compare mode gives visitors (and interviewers) something to *play with*, not just read about.



