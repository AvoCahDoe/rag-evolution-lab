"""Render one SVG architecture diagram per stage into docs/diagrams/.

The layout is declared here rather than derived from `graph_spec` because the specs
carry no coordinates, and hand-placed nodes read far better in documentation than
anything an auto-layout produces at this size.
"""

from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).parent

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


_SHIFT = 0.0  # per-diagram column offset, used to centre the drawing on its canvas


class Node:
    def __init__(self, nid: str, label: str, kind: str, col: float, row: float):
        self.id, self.label, self.kind = nid, label, kind
        self.cx = 150 + (col + _SHIFT) * 250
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
           edges: list[tuple], width: int, height: int, planned: bool = False) -> None:
    kinds, seen = [], set()
    for n in nodes:
        if n.kind not in seen:
            seen.add(n.kind)
            kinds.append(n.kind)
    order = [k for k in PALETTE if k in seen]

    body = "\n".join(edge(*e) for e in edges) + "\n" + "\n".join(n.svg() for n in nodes)
    note = ('dashed = conditional branch' if any(len(e) > 3 and e[3] for e in edges) else '')
    badge = ''
    if planned:
        bx = 52 + 11.2 * len(f"{vid.upper()} \u00b7 {name}")
        badge = (f'<rect x="{bx}" y="30" width="128" height="20" rx="10" fill="#fef3c7" stroke="#fde68a"/>'
                 f'<text x="{bx + 64}" y="44" text-anchor="middle" font-size="10" font-weight="700" '
                 f'letter-spacing="0.6" fill="#b45309">PLANNED STAGE</text>')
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
  {badge}
  <text x="40" y="68" font-size="12.5" fill="#64748b">{tagline}</text>
  <path d="M40 {height - 52} H{width - 40}" stroke="#e2e8f0" stroke-width="1"/>
  {legend(order, 40, height - 30)}
  <text x="{width - 40}" y="{height - 26}" text-anchor="end" font-size="10" fill="#cbd5e1">{note}</text>
{body}
</svg>'''
    (OUT / f"{vid}.svg").write_text(svg, encoding="utf-8")


# --- v1 ----------------------------------------------------------------------
_SHIFT = 0.7
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0, 0),
    ("embed", "Embed query", "process", 0, 1),
    ("search", "Top-k vector search", "retrieval", 0, 2),
    ("stuff", "Stuff context", "process", 0, 3),
    ("generate", "Generate", "llm", 0, 4),
    ("answer", "Answer", "output", 0, 5),
]}
render("v1", "Vanilla RAG", "Embed, top-k cosine, stuff the prompt, generate.", list(n.values()), [
    (n["query"], n["embed"]), (n["embed"], n["search"]),
    (n["search"], n["stuff"], "k chunks"), (n["stuff"], n["generate"]),
    (n["generate"], n["answer"]),
], 620, 700)

# --- v2 ----------------------------------------------------------------------
_SHIFT = 0.3
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0.5, 0),
    ("hyde", "HyDE expansion", "llm", 0, 1),
    ("dense", "Dense search", "retrieval", 0, 2),
    ("bm25", "BM25 search", "retrieval", 1, 2),
    ("fuse", "RRF fusion", "process", 0.5, 3),
    ("rerank", "Cross-encoder rerank", "process", 0.5, 4),
    ("compress", "Contextual compression", "process", 0.5, 5),
    ("generate", "Generate", "llm", 0.5, 6),
    ("answer", "Answer", "output", 0.5, 7),
]}
render("v2", "Advanced RAG", "HyDE query expansion, hybrid dense+BM25 fusion, cross-encoder rerank, compression.",
       list(n.values()), [
    (n["query"], n["hyde"]), (n["query"], n["bm25"], "raw terms"),
    (n["hyde"], n["dense"], "hypothetical doc"),
    (n["dense"], n["fuse"]), (n["bm25"], n["fuse"]),
    (n["fuse"], n["rerank"]), (n["rerank"], n["compress"]),
    (n["compress"], n["generate"]), (n["generate"], n["answer"]),
], 700, 890)

# --- v3 ----------------------------------------------------------------------
_SHIFT = 0.25
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0.5, 0),
    ("gate_retrieve", "Retrieve?", "decision", 0.5, 1),
    ("hyde", "HyDE expansion", "llm", 0, 2),
    ("dense", "Dense search", "retrieval", 0, 3),
    ("bm25", "BM25 search", "retrieval", 1, 3),
    ("fuse", "RRF fusion", "process", 0.5, 4),
    ("rerank", "Cross-encoder rerank", "process", 0.5, 5),
    ("compress", "Contextual compression", "process", 0.5, 6),
    ("grade", "Grade each passage", "decision", 0.5, 7),
    ("generate", "Generate draft", "llm", 0.5, 8),
    ("gate_support", "Is it supported?", "decision", 0.5, 9),
    ("regenerate", "Grounded rewrite", "llm", 1, 10),
    ("answer", "Answer", "output", 0.5, 11),
]}
render("v3", "Self-RAG", "Reflection gates: retrieve-or-not, per-passage relevance, and a support check that can force a rewrite.",
       list(n.values()), [
    (n["query"], n["gate_retrieve"]),
    (n["gate_retrieve"], n["hyde"], "yes", True),
    (n["gate_retrieve"], n["generate"], "no", True, "right", 150),
    (n["hyde"], n["dense"]), (n["hyde"], n["bm25"]),
    (n["dense"], n["fuse"]), (n["bm25"], n["fuse"]),
    (n["fuse"], n["rerank"]), (n["rerank"], n["compress"]),
    (n["compress"], n["grade"]), (n["grade"], n["generate"]),
    (n["generate"], n["gate_support"]),
    (n["gate_support"], n["regenerate"], "unsupported", True),
    (n["gate_support"], n["answer"], "supported", True),
    (n["regenerate"], n["answer"]),
], 720, 1275)

# --- v4 ----------------------------------------------------------------------
_SHIFT = 0.08
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 1, 0),
    ("hyde", "HyDE expansion", "llm", 1, 1),
    ("dense", "Dense search", "retrieval", 0.5, 2),
    ("bm25", "BM25 search", "retrieval", 1.5, 2),
    ("fuse", "RRF fusion", "process", 1, 3),
    ("rerank", "Cross-encoder rerank", "process", 1, 4),
    ("compress", "Contextual compression", "process", 1, 5),
    ("evaluate", "Retrieval evaluator", "decision", 1, 6),
    ("strips", "Knowledge strips", "process", 0, 7),
    ("web", "Web fallback", "tool", 2, 7),
    ("generate", "Generate", "llm", 1, 8),
    ("answer", "Answer", "output", 1, 9),
]}
render("v4", "Corrective RAG", "Grade the whole retrieval, then act: strip filtering, and web fallback when the corpus falls short.",
       list(n.values()), [
    (n["query"], n["hyde"]), (n["hyde"], n["dense"]), (n["hyde"], n["bm25"]),
    (n["dense"], n["fuse"]), (n["bm25"], n["fuse"]),
    (n["fuse"], n["rerank"]), (n["rerank"], n["compress"]),
    (n["compress"], n["evaluate"]),
    (n["evaluate"], n["strips"], "ambiguous", True),
    (n["evaluate"], n["generate"], "correct", True),
    (n["evaluate"], n["web"], "incorrect", True),
    (n["strips"], n["generate"]), (n["web"], n["generate"]),
    (n["generate"], n["answer"]),
], 840, 1085)

# --- v5 ----------------------------------------------------------------------
_SHIFT = 0.15
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0.5, 0),
    ("hyde", "HyDE expansion", "llm", 0, 1),
    ("dense", "Dense search", "retrieval", 0, 2),
    ("bm25", "BM25 search", "retrieval", 1, 2),
    ("fuse", "RRF fusion", "process", 0.5, 3),
    ("rerank", "Cross-encoder rerank", "process", 0.5, 4),
    ("compress", "Contextual compression", "process", 0.5, 5),
    ("sentence", "Draft next sentence", "llm", 0.5, 6),
    ("confidence", "Confidence check", "decision", 0.5, 7),
    ("retrieve_more", "Mid-generation retrieval", "retrieval", 1.35, 8),
    ("revise", "Rewrite sentence", "llm", 1.35, 9),
    ("answer", "Answer", "output", 0.5, 10),
]}
render("v5", "FLARE", "Generate sentence by sentence; when confidence drops, stop and retrieve before continuing.",
       list(n.values()), [
    (n["query"], n["hyde"]), (n["query"], n["bm25"]),
    (n["hyde"], n["dense"]),
    (n["dense"], n["fuse"]), (n["bm25"], n["fuse"]),
    (n["fuse"], n["rerank"]), (n["rerank"], n["compress"]),
    (n["compress"], n["sentence"]),
    (n["confidence"], n["retrieve_more"], "low confidence", True),
    (n["retrieve_more"], n["revise"]),
    (n["sentence"], n["confidence"]),
    (n["confidence"], n["answer"], "done", True),
    (n["revise"], n["sentence"], "continue", False, "right"),
], 760, 1180)

# --- v6 ----------------------------------------------------------------------
_SHIFT = 0.05
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0.5, 0),
    ("tree", "Cluster + summarise tree", "index", 1.5, 1),
    ("hyde", "Embed query", "process", 0.5, 1),
    ("search", "Collapsed-tree search", "retrieval", 0.5, 2),
    ("collapse", "Level attribution", "process", 0.5, 3),
    ("rerank", "Cross-encoder rerank", "process", 0.5, 4),
    ("generate", "Generate", "llm", 0.5, 5),
    ("answer", "Answer", "output", 0.5, 6),
]}
render("v6", "RAPTOR", "Recursive clustering and summarisation build a tree; retrieval can pull leaves or summaries.",
       list(n.values()), [
    (n["query"], n["hyde"]), (n["hyde"], n["search"]),
    (n["tree"], n["search"], "built offline"),
    (n["search"], n["collapse"]), (n["collapse"], n["rerank"]),
    (n["rerank"], n["generate"]), (n["generate"], n["answer"]),
], 740, 800)

# --- v7 ----------------------------------------------------------------------
_SHIFT = 0.8
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0.5, 0),
    ("vectors", "Vector store", "index", -0.7, 1),
    ("entities", "Entity match", "retrieval", 0.5, 1),
    ("graph", "Entity + relation graph", "index", 1.7, 1),
    ("local", "Graph traversal (2 hops)", "retrieval", 0, 2),
    ("globl", "Community summaries", "retrieval", 1, 2),
    ("fuse", "Fuse local + global + flat", "process", 0.5, 3),
    ("rerank", "Cross-encoder rerank", "process", 0.5, 4),
    ("generate", "Generate", "llm", 0.5, 5),
    ("answer", "Answer", "output", 0.5, 6),
]}
render("v7", "GraphRAG", "Entities and relations extracted at ingestion; queries traverse the graph instead of a flat index.",
       list(n.values()), [
    (n["query"], n["entities"]),
    (n["entities"], n["local"]), (n["entities"], n["globl"]),
    (n["vectors"], n["local"], "built offline"),
    (n["graph"], n["globl"], "built offline"),
    (n["local"], n["fuse"]), (n["globl"], n["fuse"]),
    (n["fuse"], n["rerank"]), (n["rerank"], n["generate"]),
    (n["generate"], n["answer"]),
], 960, 800)

# --- v8 ----------------------------------------------------------------------
_SHIFT = 0.3
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0.8, 0),
    ("plan", "Planner", "llm", 0.8, 1),
    ("vector", "Vector / tree search", "retrieval", -0.2, 2),
    ("graphq", "Graph query", "tool", 0.8, 2),
    ("web", "Web search / calculator", "tool", 1.8, 2),
    ("observe", "Observation buffer", "process", 0.8, 3),
    ("enough", "Finish or replan?", "decision", 0.8, 4),
    ("synth", "Synthesise answer", "llm", 0.8, 5),
    ("answer", "Answer", "output", 0.8, 6),
]}
render("v8", "Agentic RAG", "The model plans, picks a tool per step, and loops until it decides it has enough evidence.",
       list(n.values()), [
    (n["query"], n["plan"]),
    (n["plan"], n["vector"], "", True),
    (n["plan"], n["graphq"], "one tool per step", True),
    (n["plan"], n["web"], "", True),
    (n["vector"], n["observe"]), (n["graphq"], n["observe"]), (n["web"], n["observe"]),
    (n["observe"], n["enough"]),
    (n["enough"], n["plan"], "no, replan", True, "right", 275),
    (n["enough"], n["synth"], "yes", True),
    (n["synth"], n["answer"]),
], 920, 800)

# --- v9 ----------------------------------------------------------------------
_SHIFT = 0.25
n = {k: Node(k, l, kd, c, r) for k, l, kd, c, r in [
    ("query", "Query", "input", 0.8, 0),
    ("router", "Router agent", "decision", 0.8, 1),
    ("retriever", "Retriever agent", "retrieval", 0, 2),
    ("tools", "Strategy per question type", "index", 1.6, 2),
    ("guard", "Prompt-injection guardrail", "decision", 0.8, 3),
    ("grader", "Grader agent", "decision", 0.8, 4),
    ("synth", "Synthesiser agent", "llm", 0.8, 5),
    ("critic", "Critic agent", "decision", 0.8, 6),
    ("answer", "Answer", "output", 0.8, 7),
]}
render("v9", "Modular / Multi-Agent RAG", "Specialised agents on a graph, with a guardrail on retrieved content and a critic that overrules a poisoned consensus.",
       list(n.values()), [
    (n["query"], n["router"]),
    (n["router"], n["retriever"], "route", True),
    (n["tools"], n["retriever"], "flat / tree / graph"),
    (n["retriever"], n["guard"]),
    (n["guard"], n["grader"], "clean passages"),
    (n["grader"], n["synth"]),
    (n["synth"], n["critic"]),
    (n["critic"], n["answer"], "approved or corrected", True),
], 850, 900)

print("wrote", ", ".join(sorted(p.name for p in OUT.glob("v*.svg"))))
