# Architecture diagrams

One diagram per stage, all drawn from the same design system so they can sit side by
side in documentation. `vN.svg` is the source of truth for print and web; `vN.png` is
a 2x raster for slides, GitHub (which sanitises SVG markers), and anything that cannot
embed SVG. The GitHub README embeds every PNG.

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

Every box, label and arrow is read from the `graph_spec` of the corresponding module at
render time, so a diagram cannot describe a stage the code no longer implements. Only the
layout is declared in the generator, keyed by spec node id; if a stage gains, loses or
renames a node, the generator refuses to run until the layout is updated to match.

## Reading the diagrams

Each box is one node of the architecture's `graph_spec`, colour-coded by node kind:
input (slate), transform (blue), retrieval (teal), prebuilt index (indigo), llm call
(violet), decision (amber), external tool (orange), output (green). Solid arrows always
fire; dashed amber arrows are conditional branches taken on the labelled outcome.

Indigo "prebuilt index" nodes are structures built offline at ingestion rather than
steps in the query path - the RAPTOR tree and the GraphRAG entity graph.

Indigo boxes are the one thing not in `graph_spec`: they are prebuilt structures, so they
are declared as `extras` in the generator alongside the layout.

## Regenerating

```bash
python docs/diagrams/generate.py     # SVGs and, if cairosvg is installed, the 2x PNGs
```

Both formats are written in the same pass, because generating the PNGs separately is how
they came to lag a version behind the SVGs. Without `cairosvg` the SVGs are still written
and the script says so rather than leaving stale PNGs unmentioned.
