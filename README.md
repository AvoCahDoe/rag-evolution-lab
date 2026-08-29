# RAG Evolution Lab

Nine RAG architectures, built in order, each one motivated by a measured failure of the
one before it. Same corpus, same questions, same judge, same day — so the comparison
between them means something.

The argument the repo is trying to make is not "here are nine techniques". It is: **each
technique exists because a specific, reproducible failure made it necessary**, and you
can watch that failure appear in the numbers before the fix arrives.

```
v1 Vanilla ──▶ v2 Advanced ──▶ v3 Self-RAG ──▶ v4 CRAG ──▶ v5 FLARE
                                                                │
        v9 Modular ◀── v8 Agentic ◀── v7 GraphRAG ◀── v6 RAPTOR ◀┘
```

Architecture diagrams: [`docs/diagrams`](docs/diagrams). Per-stage evidence:
[`reports/vN/report.md`](reports).

## The chain of weaknesses

Every row is a failure found by the stage gate, not a claim from a paper.

| Stage | What it adds | The weakness that forced the next stage |
| --- | --- | --- |
| **v1** Vanilla | Embed, top-k, stuff, generate | Single dense query misses paraphrases; lexically identical distractors outrank the answer |
| **v2** Advanced | HyDE, BM25+dense RRF, cross-encoder rerank, compression | Retrieval fires on every query and its output is never questioned, so a bad set still reaches the prompt |
| **v3** Self-RAG | Retrieve-or-not gate, per-passage grading, support check | Judges each passage alone; cannot tell that the *set* is collectively insufficient |
| **v4** CRAG | Retrieval evaluator, knowledge strips, web fallback | All correction happens before generation; a claim invented mid-answer is never revisited |
| **v5** FLARE | Sentence-level confidence, retrieval during generation | Confidence is local; no mechanism sees a whole topic at once |
| **v6** RAPTOR | Recursive cluster+summarise tree, collapsed-tree search | Sees breadth, not structure; cannot join two facts through a shared entity |
| **v7** GraphRAG | Entity/relation graph, communities, local+global hybrid | One fixed strategy per query, chosen before the question is understood |
| **v8** Agentic | Planner loop over vector/tree/graph/web/calculator tools | Trusts whatever the tools return; no defence against poisoned retrieval |
| **v9** Modular | Router, guardrail, grader, critic as separate agents | — |

## Results

Full numbers in [`reports/`](reports); figures in [`reports/plots/`](reports/plots).
28 questions tagged `factual`, `multihop`, `global`, `adversarial`, scored by a DeepSeek
judge run three times per answer with the median taken.

![evolution](reports/plots/evolution.png)

The headline metric is a weighted blend of retrieval quality, faithfulness, relevance and
correctness — deliberately blunt, because the interesting numbers are the per-tag and
per-failure-mode breakdowns, not one score.

Two results worth stating plainly because they cut against the tidy story:

- **v9 does not beat v8 on the headline score.** It buys perfect adversarial resistance
  (1.00 vs 0.80) and the best faithfulness in the lab at a small cost in breadth. The
  last stage is a robustness stage, not an accuracy stage.
- **Later stages are not uniformly better.** Every stage has questions where an earlier,
  cheaper stage wins. Those regressions are listed per stage in the reports rather than
  averaged away.

## Running it

Requires Python 3.11+, Docker (Qdrant + Neo4j), and a DeepSeek API key. A CUDA GPU is
optional; embeddings and reranking fall back to CPU at roughly 100x the latency.

```bash
docker compose up -d                      # Qdrant :6333, Neo4j :7474/:7687
python -m venv .venv && .venv/Scripts/activate
pip install torch --index-url https://download.pytorch.org/whl/cu124   # GPU path
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env      # then add DEEPSEEK_API_KEY
```

Ingestion, in order. The last two are expensive and only needed for v6+ and v7+:

```bash
python -m backend.ingestion.fetch_corpus   # 126 Wikipedia articles on human spaceflight
python -m backend.ingestion.index          # 2302 chunks -> Qdrant
python -m backend.ingestion.raptor_build   # summary tree      (~4 min, ~$0.40)
python -m backend.ingestion.graph_build    # entity graph      (~9 min, ~$2.50)
```

Then either serve it or evaluate it:

```bash
uvicorn backend.main:app --reload           # SSE API on :8000
python -m backend.eval.gate --arch v9       # score all 9 stages, write reports + plots
python -m backend.eval.gate --arch v3 --only-prev   # one stage against its predecessor
```

## The showcase

`frontend/` is a Next.js app that browses every recorded run and, optionally, drives the
backend live.

```bash
cd frontend
npm install
npm run dev        # http://localhost:3000
```

It needs nothing else running. `npm run dev` and `npm run build` both begin by copying
`reports/` into `public/data`, so the site always shows the numbers currently committed to
the repo, and all 252 runs — answers, judge reasoning, scores, per-stage telemetry — are
browsable with no API key, no GPU and no database.

If a backend is reachable at `http://127.0.0.1:8000`, a **Run live** control appears and
runs stream over SSE with the pipeline animating node by node. Point it elsewhere with
`NEXT_PUBLIC_API_URL`. Since the deployed site is served over HTTPS and a local backend
over HTTP, the API allows any `*.vercel.app` origin so a deployed page can drive your own
machine; browsers make an exception to mixed-content rules for `127.0.0.1`.

When a `graph_spec` changes, refresh the pipeline shapes the frontend draws:

```bash
python -m backend.export_static     # -> frontend/public/data/architectures.json
```

That file is committed because the deploy environment has no Python. Everything else under
`public/data` is generated at build time and gitignored.

## The stage gate

`backend/eval/gate.py` is the rule the project is built around: a stage is not finished
until the gate has run it, re-run every earlier stage on the same corpus and judge,
regenerated every figure, and written `reports/vN/report.md` with its ranked weaknesses.
It exits non-zero if a stage scores below its predecessor, which does not mean the stage
is wrong — but it does mean the report has to say why before the next stage starts.

This is what keeps the comparison honest. Re-running the earlier stages every time is
the expensive part and the whole point: comparing today's v7 against a v1 scored last
week is how misleading charts get made.

## Layout

```
backend/
  core/          Step/Architecture contract, DeepSeek client, embeddings, stores, retrieval
  ingestion/     fetch -> chunk -> index, plus the RAPTOR tree and the entity graph
  architectures/ v1..v9, one module each, all behind the same streaming interface
  eval/          question set, metrics, judge, plots, stage gate, report writer
  main.py        FastAPI: /run streams every Step as SSE, /compare races all nine
  export_static.py  writes the graph specs the frontend draws from
docs/diagrams/   one SVG per stage, generated from each module's graph_spec
reports/         per-stage reports, plots as PNG + JSON
frontend/        Next.js showcase: recorded runs always, live streaming when the API is up
```

Every architecture implements one interface — an async generator of `Step` events ending
in a `RunResult` — so the API, the eval harness and the frontend never special-case
a stage. The contract is written down in
[`.cursor/rules/architecture-contract.mdc`](.cursor/rules/architecture-contract.mdc).

## Notes on the setup

- **DeepSeek is the only LLM.** It has no embeddings endpoint, so embedding
  (`bge-small-en-v1.5`) and reranking (`bge-reranker-base`) run locally.
- **Costs are upper bounds.** The pricing table uses DeepSeek's cache-miss input rate.
- **Judge variance is measured, not ignored.** Three judge passes per answer, median
  taken, and the spread is plotted in `reports/plots/judge_reliability.png`. Run-to-run
  movement under about 0.02 on the headline score is noise, which is why the gate's
  regression tolerance is set there.
- **DeepSeek returns all-zero logprobs**, so v5's confidence signal falls back to
  embedding-based self-consistency across samples. Noted in the v5 report.
