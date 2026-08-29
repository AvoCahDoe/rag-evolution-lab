"use client";

/**
 * The animated pipeline for one architecture.
 *
 * `graph_spec` declares nodes and edges but no coordinates, so dagre lays them out here.
 * That is deliberate on the backend side: a stage should not have to know how it is drawn.
 *
 * Node state comes from the Step stream. The contract in
 * .cursor/rules/architecture-contract.mdc guarantees every declared node emits at least a
 * start and a done - a node that was skipped still emits done with `skipped: true` - so a
 * node left in "pending" after a run means the stage genuinely never reached it.
 */

import { useMemo } from "react";
import dagre from "dagre";
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { KIND_COLORS, KIND_LABELS } from "@/lib/stages";
import type { ArchSpec, NodeKind, Step } from "@/lib/types";

export type NodeState = "pending" | "active" | "done" | "skipped" | "error";

const W = 190;
const H = 56;

interface NodeData extends Record<string, unknown> {
  label: string;
  kind: NodeKind;
  state: NodeState;
  detail: string;
  ms: number | null;
}

function StageNode({ data }: NodeProps<Node<NodeData>>) {
  const c = KIND_COLORS[data.kind];
  const { state } = data;

  const ring =
    state === "active"
      ? "0 0 0 3px rgba(59,130,246,0.45)"
      : state === "error"
        ? "0 0 0 3px rgba(239,68,68,0.45)"
        : "none";

  return (
    <div
      className="relative rounded-xl border px-3 py-2 transition-all duration-300"
      style={{
        width: W,
        height: H,
        background: state === "pending" ? "#fff" : c.bg,
        borderColor: state === "active" ? "#3b82f6" : c.border,
        boxShadow: ring,
        opacity: state === "pending" ? 0.55 : state === "skipped" ? 0.5 : 1,
      }}
      title={data.detail || KIND_LABELS[data.kind]}
    >
      <Handle type="target" position={Position.Top} style={{ opacity: 0 }} />
      <div className="flex h-full flex-col justify-center gap-0.5">
        <div className="flex items-center gap-1.5">
          <span
            className="size-2 shrink-0 rounded-full"
            style={{
              background: c.dot,
              animation: state === "active" ? "pulse 1s ease-in-out infinite" : undefined,
            }}
          />
          <span
            className="truncate text-[13px] font-medium leading-tight"
            style={{ color: c.text, textDecoration: state === "skipped" ? "line-through" : "none" }}
          >
            {data.label}
          </span>
        </div>
        <div className="truncate pl-3.5 text-[10px] text-slate-500">
          {state === "skipped"
            ? "skipped"
            : data.detail || (state === "pending" ? KIND_LABELS[data.kind] : "")}
          {data.ms !== null && state !== "pending" ? ` · ${data.ms} ms` : ""}
        </div>
      </div>
      <Handle type="source" position={Position.Bottom} style={{ opacity: 0 }} />
    </div>
  );
}

const nodeTypes = { stage: StageNode };

function layout(spec: ArchSpec): { nodes: Node<NodeData>[]; edges: Edge[] } {
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: "TB", nodesep: 28, ranksep: 44, marginx: 12, marginy: 12 });
  g.setDefaultEdgeLabel(() => ({}));

  for (const n of spec.graph.nodes) g.setNode(n.id, { width: W, height: H });
  for (const e of spec.graph.edges) {
    // A loop-back edge (v8's replan, v3's retry) would make dagre stack the whole graph
    // into one column if ranked normally, so it is laid out as if absent and drawn curved.
    g.setEdge(e.source, e.target);
  }
  dagre.layout(g);

  const nodes: Node<NodeData>[] = spec.graph.nodes.map((n) => {
    const pos = g.node(n.id);
    return {
      id: n.id,
      type: "stage",
      position: { x: (pos?.x ?? 0) - W / 2, y: (pos?.y ?? 0) - H / 2 },
      data: { label: n.label, kind: n.kind, state: "pending", detail: "", ms: null },
      draggable: false,
      connectable: false,
    };
  });

  const edges: Edge[] = spec.graph.edges.map((e, i) => ({
    id: `e${i}-${e.source}-${e.target}`,
    source: e.source,
    target: e.target,
    label: e.label || undefined,
    animated: false,
    style: {
      stroke: e.conditional ? "#d97706" : "#94a3b8",
      strokeWidth: 1.5,
      strokeDasharray: e.conditional ? "5 4" : undefined,
    },
    labelStyle: { fontSize: 10, fill: "#64748b" },
    labelBgStyle: { fill: "#fff", fillOpacity: 0.85 },
    markerEnd: {
      type: MarkerType.ArrowClosed,
      width: 14,
      height: 14,
      color: e.conditional ? "#d97706" : "#94a3b8",
    },
  }));

  return { nodes, edges };
}

/** Short human note for a node, pulled from whatever the stage put in its payload. */
function detailOf(step: Step): string {
  const p = step.payload ?? {};
  const pick = (...keys: string[]) => {
    for (const k of keys) {
      const v = p[k];
      if (typeof v === "number") return `${k} ${v}`;
      if (typeof v === "string" && v) return v.length > 42 ? `${v.slice(0, 42)}…` : v;
      if (typeof v === "boolean") return `${k}: ${v}`;
    }
    return "";
  };
  if (p.skipped) return "skipped";
  return pick(
    "route",
    "tool",
    "backend",
    "strategy",
    "decision",
    "grade_label",
    "problem",
    "verdict",
    "n",
    "kept",
    "blocked",
    "hops",
    "entities",
    "candidates",
    "chars",
    "note",
  );
}

export interface PipelineGraphProps {
  spec: ArchSpec;
  steps: Step[];
  height?: number;
  /** Highlight the currently-active node by fitting the view to it. */
  className?: string;
}

export function PipelineGraph({ spec, steps, height = 420, className }: PipelineGraphProps) {
  const base = useMemo(() => layout(spec), [spec]);

  // Node appearance is a pure function of the layout and the steps seen so far, so it is
  // derived rather than stored. The fold replays the whole stream every time on purpose: a
  // step for a node can arrive after a later node already finished (v8 loops back to the
  // planner), so incremental mutation would leave nodes in stale states.
  const nodes = useMemo<Node<NodeData>[]>(() => {
    const state = new Map<string, { state: NodeState; detail: string; ms: number | null }>();
    for (const s of steps) {
      const prev = state.get(s.node_id);
      const skipped = Boolean(s.payload?.skipped);
      let next: NodeState =
        s.status === "error"
          ? "error"
          : s.status === "done"
            ? skipped
              ? "skipped"
              : "done"
            : "active";
      // Once a node has genuinely run, a later skip event for it must not undo that.
      if (prev?.state === "done" && next === "skipped") next = "done";
      state.set(s.node_id, {
        state: next,
        detail: detailOf(s) || prev?.detail || "",
        ms: s.status === "done" || s.status === "error" ? s.t_ms : (prev?.ms ?? null),
      });
    }
    return base.nodes.map((n) => {
      const s = state.get(n.id);
      return s ? { ...n, data: { ...n.data, state: s.state, detail: s.detail, ms: s.ms } } : n;
    });
  }, [base.nodes, steps]);

  const activeEdges = useMemo(() => {
    const done = new Set(
      steps.filter((s) => s.status === "done" || s.status === "update").map((s) => s.node_id),
    );
    const running = new Set(steps.filter((s) => s.status === "start").map((s) => s.node_id));
    return base.edges.map((e) => {
      const live = done.has(e.source) && (running.has(e.target) || done.has(e.target));
      return live
        ? {
            ...e,
            animated: true,
            style: { ...e.style, stroke: "#3b82f6", strokeWidth: 2 },
            markerEnd: { ...(e.markerEnd as object), color: "#3b82f6" },
          }
        : e;
    });
  }, [base.edges, steps]);

  return (
    <div className={className} style={{ height }}>
      <ReactFlow
        nodes={nodes}
        edges={activeEdges as Edge[]}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.15 }}
        minZoom={0.25}
        maxZoom={1.6}
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
        panOnScroll
      >
        <Background variant={BackgroundVariant.Dots} gap={16} size={1} color="#e2e8f0" />
        <Controls showInteractive={false} position="bottom-right" />
      </ReactFlow>
    </div>
  );
}

export function KindLegend() {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-[11px] text-slate-500">
      {(Object.keys(KIND_COLORS) as NodeKind[]).map((k) => (
        <span key={k} className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-full" style={{ background: KIND_COLORS[k].dot }} />
          {KIND_LABELS[k]}
        </span>
      ))}
      <span className="inline-flex items-center gap-1.5">
        <span className="inline-block h-0 w-4 border-t border-dashed border-amber-600" />
        conditional branch
      </span>
    </div>
  );
}
