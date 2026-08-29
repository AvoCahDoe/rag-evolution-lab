# Architecture diagrams

One diagram per stage, all drawn from the same design system so they can sit side by
side in documentation. `vN.svg` is the source of truth for print and web; `vN.png` is
a 2x raster for slides and anything that cannot embed SVG.

| Stage | Diagram | Architecture | Status |
| --- | --- | --- | --- |
| v1 | [v1.svg](v1.svg) | Vanilla RAG | built |
| v2 | [v2.svg](v2.svg) | Advanced RAG | built |
| v3 | [v3.svg](v3.svg) | Self-RAG | built |
| v4 | [v4.svg](v4.svg) | Corrective RAG | built |
| v5 | [v5.svg](v5.svg) | FLARE | built |
| v6 | [v6.svg](v6.svg) | RAPTOR | built |
| v7 | [v7.svg](v7.svg) | GraphRAG | built |
| v8 | [v8.svg](v8.svg) | Agentic RAG | built |
| v9 | [v9.svg](v9.svg) | Modular / Multi-Agent RAG | built |

Every diagram is transcribed from the `graph_spec` of the corresponding module, so a
change to a stage's node set needs the matching block here updated too.

## Reading the diagrams

Each box is one node of the architecture's `graph_spec`, colour-coded by node kind:
input (slate), transform (blue), retrieval (teal), prebuilt index (indigo), llm call
(violet), decision (amber), external tool (orange), output (green). Solid arrows always
fire; dashed amber arrows are conditional branches taken on the labelled outcome.

Indigo "prebuilt index" nodes are structures built offline at ingestion rather than
steps in the query path - the RAPTOR tree and the GraphRAG entity graph.

## Regenerating

Node labels, kinds and edges mirror `backend/architectures/vN_*.py`. Layout coordinates
are hand-declared, so a new stage needs a new block in the generator.

```bash
python docs/diagrams/generate.py                    # writes the SVGs
python -c "import cairosvg; [cairosvg.svg2png(url=f'docs/diagrams/v{i}.svg', write_to=f'docs/diagrams/v{i}.png', scale=2) for i in range(1,10)]"
```

`cairosvg` is only needed for the PNG export.
