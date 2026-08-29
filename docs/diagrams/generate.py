"""Render one SVG architecture diagram per stage into docs/diagrams/.

    python docs/diagrams/generate.py

Only the *layout* is declared here. Node labels, kinds and every edge come from each
stage's own `graph_spec`, because the alternative - restating them - is how four of these
diagrams silently came to disagree with the code they documented.

So each stage supplies nothing but a (column, row) per spec node id, and `stage()` refuses
to render if those ids are not exactly the spec's: a renamed or added node fails loudly
here instead of producing a plausible, wrong picture.

Boxes for things built ahead of time (the RAPTOR tree, the entity graph, the vector store)
are the one exception. They are not runtime nodes and deliberately do not appear in
`graph_spec`, so they are passed in as `extras` and drawn in a distinct colour.
"""

from __future__ import annotations

import sys
from pathlib import Path

OUT = Path(__file__).parent
sys.path.insert(0, str(OUT.parent.parent))

from backend.architectures.registry import all_architectures  # noqa: E402

SPECS = {a.id: a.describe() for a in all_architectures()}

W, H = 208, 52          # node box
RX = 10                 # node corner radius
BAR = 5                 # colour bar width

PALETTE = {
    "input":     ("#e2e8f0", "#cbd5e1", "#475569", "#334155"),
    "process":   ("#eff6ff", "#bfdbfe", "#2563eb", "#1e3a8a"),
    "retrieval": ("#ecfdf5", "#a7f3d0", "#0d9488", "#115e59"),
    "index":     ("#eef2ff", "#c7d2fe", "#4f46e5", "#312e81"),
    "llm":       ("#f5f3ff", "#ddd6fe", "#7c3aed", "#4c1d95"),
    "decision":  ("#fffbeb", "#fde68a", "#d97706", "#78350f"),
    "tool":      ("#fff7ed", "#fed7aa", "#ea580c", "#7c2d12"),
    "output":    ("#f0fdf4", "#bbf7d0", "#16a34a", "#14532d"),
}

KIND_LABEL = {
    "input": "input", "process": "transform", "retrieval": "retrieval",
    "index": "prebuilt index", "llm": "llm call", "decision": "decision",
    "tool": "external tool", "output": "output",
}

FONT = "'Segoe UI', Inter, -apple-system, Helvetica, Arial, sans-serif"


def icon(kind: str, cx: float, cy: float, c: str) -> str:
    s = f'stroke="{c}" stroke-width="1.7" fill="none" stroke-linecap="round" stroke-linejoin="round"'
    if kind == "input":
        return f'<circle cx="{cx}" cy="{cy}" r="5.5" {s}/><circle cx="{cx}" cy="{cy}" r="2" fill="{c}"/>'
    if kind == "retrieval":
        return (f'<circle cx="{cx-1.5}" cy="{cy-1.5}" r="5" {s}/>'
                f'<path d="M{cx+2.2} {cy+2.2} L{cx+6} {cy+6}" {s}/>')
    if kind == "llm":
        return (f'<path d="M{cx} {cy-7} L{cx+2} {cy-2} L{cx+7} {cy} L{cx+2} {cy+2} '
                f'L{cx} {cy+7} L{cx-2} {cy+2} L{cx-7} {cy} L{cx-2} {cy-2} Z" fill="{c}"/>')
    if kind == "process":
        return "".join(
            f'<path d="M{cx-6} {cy+dy} H{cx+6}" {s}/><circle cx="{cx+dx}" cy="{cy+dy}" r="2" fill="{c}"/>'
            for dy, dx in ((-5, 2), (0, -2), (5, 3))
        )
    if kind == "index":
        return (f'<ellipse cx="{cx}" cy="{cy-4.5}" rx="6.5" ry="2.6" {s}/>'
                f'<path d="M{cx-6.5} {cy-4.5} V{cy+4.5} A6.5 2.6 0 0 0 {cx+6.5} {cy+4.5} V{cy-4.5}" {s}/>'
                f'<path d="M{cx-6.5} {cy} A6.5 2.6 0 0 0 {cx+6.5} {cy}" {s}/>')
    if kind == "decision":
        return f'<path d="M{cx} {cy-7} L{cx+7} {cy} L{cx} {cy+7} L{cx-7} {cy} Z" {s}/>'
    if kind == "tool":
        return (f'<circle cx="{cx}" cy="{cy}" r="6.5" {s}/><path d="M{cx-6.5} {cy} H{cx+6.5}" {s}/>'
                f'<path d="M{cx} {cy-6.5} C{cx-4} {cy-2} {cx-4} {cy+2} {cx} {cy+6.5} '
                f'C{cx+4} {cy+2} {cx+4} {cy-2} {cx} {cy-6.5}" {s}/>')
    return f'<path d="M{cx-6} {cy} L{cx-1.5} {cy+4.5} L{cx+6.5} {cy-4.5}" {s}/>'


class Node:
    def __init__(self, nid: str, label: str, kind: str, col: float, row: float,
                 shift: float = 0.0, step: float = 250):
        self.id, self.label, self.kind = nid, label, kind
        self.cx = 150 + (col + shift) * step
        self.cy = 120 + row * 96

    @property
    def top(self): return (self.cx, self.cy - H / 2)

    @property
    def bottom(self): return (self.cx, self.cy + H / 2)

    @property
    def left(self): return (self.cx - W / 2, self.cy)

    @property
    def right(self): return (self.cx + W / 2, self.cy)

    def svg(self) -> str:
        bg, border, accent, text = PALETTE[self.kind]
        x, y = self.cx - W / 2, self.cy - H / 2
        return f'''  <g>
    <rect x="{x}" y="{y}" width="{W}" height="{H}" rx="{RX}" fill="{bg}" stroke="{border}"/>
    <path d="M{x + RX} {y} H{x + BAR} A{RX} {RX} 0 0 0 {x} {y + RX} V{y + H - RX} A{RX} {RX} 0 0 0 {x + BAR} {y + H} H{x + RX} Z" fill="{accent}"/>
    {icon(self.kind, x + 26, self.cy, accent)}
    <text x="{x + 42}" y="{self.cy - 3}" font-family="{FONT}" font-size="13.5" font-weight="600" fill="{text}">{self.label}</text>
    <text x="{x + 42}" y="{self.cy + 12}" font-family="{FONT}" font-size="9.5" font-weight="600" letter-spacing="0.6" fill="{accent}" opacity="0.85">{KIND_LABEL[self.kind].upper()}</text>
  </g>'''


def edge(a: Node, b: Node, label: str = "", dashed: bool = False,
         route: str = "auto", clearance: float = 46) -> str:
    colour = "#d97706" if dashed else "#94a3b8"
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    lx = ly = None

    if route in ("right", "left"):
        sign = 1 if route == "right" else -1
        sx, sy = (a.right if sign > 0 else a.left)
        tx, ty = (b.right if sign > 0 else b.left)
        off = sx + sign * clearance
        d = f"M{sx} {sy} H{off} V{ty} H{tx}"
        lx, ly = off + sign * 6, (sy + ty) / 2
        anchor = "start" if sign > 0 else "end"
    else:
        sx, sy = a.bottom
        tx, ty = b.top
        anchor = "middle"
        if abs(sx - tx) < 1:
            d = f"M{sx} {sy} V{ty}"
            lx, ly = sx + 8, (sy + ty) / 2 + 4
            anchor = "start"
        else:
            my = (sy + ty) / 2
            d = f"M{sx} {sy} V{my} H{tx} V{ty}"
            lx, ly = (sx + tx) / 2, my - 7

    out = f'  <path d="{d}" fill="none" stroke="{colour}" stroke-width="1.6"{dash} marker-end="url(#arrow{"D" if dashed else ""})"/>'
    if label:
        common = (f'x="{lx}" y="{ly}" text-anchor="{anchor}" font-family="{FONT}" '
                  f'font-size="10.5" font-weight="600"')
        # Two passes rather than paint-order, which several SVG rasterizers ignore.
        out += (f'\n  <text {common} fill="none" stroke="#ffffff" stroke-width="4" stroke-linejoin="round">{label}</text>'
                f'\n  <text {common} fill="{colour}">{label}</text>')
    return out


def legend(kinds: list[str], x: float, y: float) -> str:
    parts, cx = [], x
    for k in kinds:
        _, _, accent, _ = PALETTE[k]
        parts.append(f'{icon(k, cx + 7, y, accent)}'
                     f'<text x="{cx + 19}" y="{y + 4}" font-family="{FONT}" font-size="10.5" fill="#64748b">{KIND_LABEL[k]}</text>')
        cx += 26 + 6.2 * len(KIND_LABEL[k])
    return "\n  ".join(parts)


def render(vid: str, name: str, tagline: str, nodes: list[Node],
           edges: list[tuple], width: int, height: int) -> None:
    kinds, seen = [], set()
    for n in nodes:
        if n.kind not in seen:
            seen.add(n.kind)
            kinds.append(n.kind)
    order = [k for k in PALETTE if k in seen]

    body = "\n".join(edge(*e) for e in edges) + "\n" + "\n".join(n.svg() for n in nodes)
    note = ('dashed = conditional branch' if any(len(e) > 3 and e[3] for e in edges) else '')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{FONT}">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0 1 L9 5 L0 9 z" fill="#94a3b8"/>
    </marker>
    <marker id="arrowD" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0 1 L9 5 L0 9 z" fill="#d97706"/>
    </marker>
  </defs>
  <rect width="{width}" height="{height}" fill="#ffffff"/>
  <text x="40" y="46" font-size="21" font-weight="700" fill="#0f172a">{vid.upper()} &#183; {name}</text>
  <text x="40" y="68" font-size="12.5" fill="#64748b">{tagline}</text>
  <path d="M40 {height - 52} H{width - 40}" stroke="#e2e8f0" stroke-width="1"/>
  {legend(order, 40, height - 30)}
  <text x="{width - 40}" y="{height - 26}" text-anchor="end" font-size="10" fill="#cbd5e1">{note}</text>
{body}
</svg>'''
    (OUT / f"{vid}.svg").write_text(svg, encoding="utf-8")


def stage(vid: str, positions: dict[str, tuple[float, float]], *, width: int, height: int,
          shift: float = 0.0, step: float = 250,
          extras: tuple[tuple[str, str, str, float, float], ...] = (),
          extra_edges: tuple[tuple[str, str, str], ...] = (),
          routes: dict[tuple[str, str], tuple[str, float]] | None = None) -> None:
    """Draw one stage from its own graph_spec, positioned by `positions`.

    `positions` maps spec node id -> (column, row) and must cover the spec exactly.
    `extras` are prebuilt-artifact boxes (id, label, kind, col, row) that are not runtime
    nodes; `extra_edges` connects them as (extra_id, spec_node_id, label).
    `routes` overrides the path taken by a spec edge, keyed (source, target) -> (side,
    clearance), which loops need so they do not run straight through the boxes between.
    """
    spec = SPECS[vid]
    graph = spec["graph"]
    declared = {n["id"] for n in graph["nodes"]}

    missing, unknown = declared - positions.keys(), positions.keys() - declared
    if missing or unknown:
        raise SystemExit(
            f"{vid}: layout disagrees with graph_spec.\n"
            f"  spec nodes with no position: {sorted(missing) or 'none'}\n"
            f"  positions for unknown nodes: {sorted(unknown) or 'none'}\n"
            f"  (update the layout in this file, or the graph_spec in "
            f"backend/architectures/)"
        )

    nodes = {
        n["id"]: Node(n["id"], n["label"], n["kind"], *positions[n["id"]], shift, step)
        for n in graph["nodes"]
    }
    for eid, label, kind, col, row in extras:
        nodes[eid] = Node(eid, label, kind, col, row, shift, step)

    routes = routes or {}
    edges: list[tuple] = []
    for e in graph["edges"]:
        a, b = nodes[e["source"]], nodes[e["target"]]
        side, clearance = routes.get((e["source"], e["target"]), ("auto", 46))
        edges.append((a, b, e["label"], e["conditional"], side, clearance))
    for src, dst, label in extra_edges:
        edges.append((nodes[src], nodes[dst], label))

    render(vid, spec["name"], spec["tagline"], list(nodes.values()), edges, width, height)


# --- v1 -----------------------------------------------------------------------
stage("v1", {
    "query": (0, 0),
    "embed": (0, 1),
    "search": (0, 2),
    "stuff": (0, 3),
    "generate": (0, 4),
    "answer": (0, 5),
}, shift=0.7, width=620, height=700)

# --- v2 -----------------------------------------------------------------------
stage("v2", {
    "query": (0.5, 0),
    "hyde": (0, 1),
    "dense": (0, 2),
    "bm25": (1, 2),
    "fuse": (0.5, 3),
    "rerank": (0.5, 4),
    "compress": (0.5, 5),
    "generate": (0.5, 6),
    "answer": (0.5, 7),
}, shift=0.3, width=700, height=890)

# --- v3 -----------------------------------------------------------------------
stage("v3", {
    "query": (0.5, 0),
    "gate_retrieve": (0.5, 1),
    "hyde": (0, 2),
    "dense": (0, 3),
    "bm25": (1, 3),
    "fuse": (0.5, 4),
    "rerank": (0.5, 5),
    "compress": (0.5, 6),
    "grade": (0.5, 7),
    "generate": (0.5, 8),
    "gate_support": (0.5, 9),
    # Offset far enough right that the "supported" label on the straight-through edge
    # beside it is not covered by this box.
    "regenerate": (1.3, 10),
    "answer": (0.5, 11),
}, shift=0.25, width=720, height=1275,
    # The skip-retrieval branch jumps eight rows; sent down the right margin so it does
    # not run through the whole retrieval stack it is bypassing.
    routes={("gate_retrieve", "generate"): ("right", 150)})

# --- v4 -----------------------------------------------------------------------
stage("v4", {
    "query": (1, 0),
    "hyde": (1, 1),
    "dense": (0.5, 2),
    "bm25": (1.5, 2),
    "fuse": (1, 3),
    "rerank": (1, 4),
    "compress": (1, 5),
    "evaluate": (1, 6),
    "strips": (0, 7),
    "web": (2, 7),
    "generate": (1, 8),
    "answer": (1, 9),
}, shift=0.08, width=840, height=1085)

# --- v5 -----------------------------------------------------------------------
stage("v5", {
    "query": (0.5, 0),
    "hyde": (0, 1),
    "dense": (0, 2),
    "bm25": (1, 2),
    "fuse": (0.5, 3),
    "rerank": (0.5, 4),
    "compress": (0.5, 5),
    "sentence": (0.5, 6),
    "confidence": (0.5, 7),
    "retrieve_more": (1.35, 8),
    "revise": (1.35, 9),
    "answer": (0.5, 10),
}, shift=0.15, width=860, height=1180,
    # Both loops climb back to the sentence drafter; stacked at different clearances on
    # the right so they stay separable.
    routes={
        ("confidence", "sentence"): ("right", 190),
        ("revise", "sentence"): ("right", 46),
    })

# --- v6 -----------------------------------------------------------------------
stage("v6", {
    "query": (0.5, 0),
    "embed": (0.5, 1),
    "collapsed": (0.5, 2),
    "levels": (0.5, 3),
    "rerank": (0.5, 4),
    "generate": (0.5, 5),
    "answer": (0.5, 6),
}, shift=0.05, width=740, height=800,
    extras=(("tree", "Cluster + summarise tree", "index", 1.5, 1),),
    extra_edges=(("tree", "collapsed", "built offline"),))

# --- v7 -----------------------------------------------------------------------
# The three retrieval branches share row 2 so that all three edges into the fuse node run
# in the gap between rows. With the flat search a row higher, its edge to fuse turned into
# a horizontal line straight through the community-summaries box.
stage("v7", {
    "query": (1, 0),
    "seeds": (0, 1),
    "walk": (0, 2),
    "global": (1, 2),
    "vector": (2, 2),
    "fuse": (1, 3),
    "rerank": (1, 4),
    "generate": (1, 5),
    "answer": (1, 6),
}, shift=1.0, width=1340, height=800,
    extras=(
        ("graph", "Entity + relation graph", "index", -1, 1),
        ("vectors", "Vector store", "index", 3, 1),
    ),
    extra_edges=(
        ("graph", "walk", "built offline"),
        ("vectors", "vector", "built offline"),
    ))

# --- v8 -----------------------------------------------------------------------
# All five tools sit on one row: any loop back over them has to leave the row's whole
# width, so both the replan loop and the finish jump run down the right margin.
stage("v8", {
    "query": (1.9, 0),
    "plan": (1.9, 1),
    "vector_search": (0, 2),
    "tree_search": (0.95, 2),
    "graph_query": (1.9, 2),
    "web_search": (2.85, 2),
    "calculator": (3.8, 2),
    "observe": (1.9, 3),
    "generate": (1.9, 4),
    "answer": (1.9, 5),
}, width=1400, height=700, step=237.5,
    routes={
        ("plan", "generate"): ("right", 480),
        ("observe", "plan"): ("right", 570),
    })

# --- v9 -----------------------------------------------------------------------
stage("v9", {
    "query": (0.8, 0),
    "router": (0.8, 1),
    "retrieve": (0.8, 2),
    "guardrail": (0.8, 3),
    "grade": (0.8, 4),
    "synthesise": (0.8, 5),
    "critic": (0.8, 6),
    "answer": (0.8, 7),
}, shift=0.25, width=850, height=900)

svgs = sorted(OUT.glob("v*.svg"))
print("wrote", ", ".join(p.name for p in svgs))

# Rasterise in the same pass. Doing this as a separate step is what left the PNGs behind
# describing an older version of the SVGs.
try:
    import cairosvg
except ImportError:
    print("cairosvg not installed; PNGs left untouched and are now stale "
          "(pip install cairosvg)")
else:
    for svg in svgs:
        cairosvg.svg2png(url=str(svg), write_to=str(svg.with_suffix(".png")), scale=2)
    print("wrote", ", ".join(p.with_suffix(".png").name for p in svgs))
