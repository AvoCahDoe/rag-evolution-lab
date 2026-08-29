"use client";

/**
 * Every chart redraws from the JSON twin that backend/eval/plots.py writes next to each
 * PNG, so the site and the committed reports can never disagree about a number.
 */

import type { NameType, ValueType } from "recharts/types/component/DefaultTooltipContent";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";

import { STAGE_BY_ID, stageColor } from "@/lib/stages";
import { METRIC_LABELS } from "@/lib/types";

const AXIS = { fontSize: 11, fill: "#64748b" };
const GRID = "#e2e8f0";

const TOOLTIP_STYLE = {
  contentStyle: {
    fontSize: 12,
    borderRadius: 10,
    border: "1px solid #e2e8f0",
    boxShadow: "0 4px 12px rgba(15,23,42,0.08)",
  },
  labelStyle: { fontSize: 11, color: "#64748b" },
} as const;

function label(id: string) {
  const m = STAGE_BY_ID[id];
  return m ? `${id} ${m.short}` : id;
}

/** Recharts hands formatters a loose ValueType, so narrow once here rather than at each call. */
function num(v: ValueType | undefined, digits = 3): string {
  return typeof v === "number" && Number.isFinite(v) ? v.toFixed(digits) : "—";
}

const fmtScore = (v: ValueType | undefined) => num(v);

const fmtScoreNamed = (
  v: ValueType | undefined,
  n: NameType | undefined,
): [string, string] => [num(v), METRIC_LABELS[String(n)] ?? String(n)];

/** Headline (or any metric) across the nine stages, in build order. */
export function EvolutionChart({
  archs,
  series,
  height = 300,
}: {
  archs: string[];
  series: Record<string, Record<string, number>>;
  height?: number;
}) {
  const keys = Object.keys(series);
  const data = archs.map((a) => ({
    arch: a,
    name: label(a),
    ...Object.fromEntries(keys.map((k) => [k, series[k]?.[a] ?? null])),
  }));

  const colors: Record<string, string> = {
    headline: "#0f172a",
    answer_correctness: "#ef4444",
    faithfulness: "#0d9488",
  };

  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: -18 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="name" tick={AXIS} axisLine={{ stroke: GRID }} tickLine={false} />
        <YAxis domain={[0.4, 1]} tick={AXIS} axisLine={false} tickLine={false} />
        <Tooltip {...TOOLTIP_STYLE} formatter={fmtScoreNamed} />
        <Legend
          wrapperStyle={{ fontSize: 11 }}
          formatter={(v: string) => METRIC_LABELS[v] ?? v}
        />
        {keys.map((k) => (
          <Line
            key={k}
            type="monotone"
            dataKey={k}
            stroke={colors[k] ?? "#94a3b8"}
            strokeWidth={k === "headline" ? 2.5 : 1.6}
            dot={{ r: 3 }}
            activeDot={{ r: 5 }}
            connectNulls
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

export function RadarAll({
  metrics,
  values,
  archs,
  height = 340,
}: {
  metrics: string[];
  values: Record<string, number[]>;
  archs: string[];
  height?: number;
}) {
  const data = metrics.map((m, i) => ({
    metric: METRIC_LABELS[m] ?? m,
    ...Object.fromEntries(archs.map((a) => [a, values[a]?.[i] ?? 0])),
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <RadarChart data={data} outerRadius="72%">
        <PolarGrid stroke={GRID} />
        <PolarAngleAxis dataKey="metric" tick={{ fontSize: 10, fill: "#64748b" }} />
        <PolarRadiusAxis domain={[0, 1]} tick={{ fontSize: 9, fill: "#94a3b8" }} angle={90} />
        <Tooltip {...TOOLTIP_STYLE} formatter={fmtScore} />
        <Legend wrapperStyle={{ fontSize: 11 }} formatter={label} />
        {archs.map((a) => (
          <Radar
            key={a}
            name={a}
            dataKey={a}
            stroke={stageColor(a)}
            fill={stageColor(a)}
            fillOpacity={0.06}
            strokeWidth={1.8}
          />
        ))}
      </RadarChart>
    </ResponsiveContainer>
  );
}

/** Grouped bars, one group per question tag. */
export function TagBars({
  tags,
  values,
  archs,
  height = 300,
}: {
  tags: string[];
  values: Record<string, number[]>;
  archs: string[];
  height?: number;
}) {
  const data = tags.map((t, i) => ({
    tag: t,
    ...Object.fromEntries(archs.map((a) => [a, values[a]?.[i] ?? 0])),
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -18 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="tag" tick={AXIS} axisLine={{ stroke: GRID }} tickLine={false} />
        <YAxis domain={[0, 1]} tick={AXIS} axisLine={false} tickLine={false} />
        <Tooltip {...TOOLTIP_STYLE} formatter={fmtScore} />
        <Legend wrapperStyle={{ fontSize: 11 }} formatter={label} />
        {archs.map((a) => (
          <Bar key={a} dataKey={a} fill={stageColor(a)} radius={[2, 2, 0, 0]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Quality against cost. The frontier is the set of stages nothing else dominates. */
export function ParetoChart({
  points,
  frontier,
  height = 320,
}: {
  points: { arch: string; cost_musd: number; headline: number }[];
  frontier: string[];
  height?: number;
}) {
  const data = points.map((p) => ({ ...p, onFrontier: frontier.includes(p.arch) }));
  const line = data
    .filter((p) => p.onFrontier)
    .sort((a, b) => a.cost_musd - b.cost_musd);

  return (
    <ResponsiveContainer width="100%" height={height}>
      <ScatterChart margin={{ top: 12, right: 20, bottom: 18, left: -14 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" />
        <XAxis
          type="number"
          dataKey="cost_musd"
          name="cost"
          tick={AXIS}
          axisLine={{ stroke: GRID }}
          tickLine={false}
          label={{ value: "cost per query (mUSD)", position: "insideBottom", offset: -10, style: AXIS }}
        />
        <YAxis
          type="number"
          dataKey="headline"
          domain={[0.6, 0.95]}
          tick={AXIS}
          axisLine={false}
          tickLine={false}
        />
        <ZAxis range={[120, 120]} />
        <Tooltip
          {...TOOLTIP_STYLE}
          content={({ payload }) => {
            const p = payload?.[0]?.payload as (typeof data)[number] | undefined;
            if (!p) return null;
            return (
              <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-md">
                <div className="font-medium text-slate-900">{label(p.arch)}</div>
                <div className="text-slate-500">headline {p.headline.toFixed(3)}</div>
                <div className="text-slate-500">{p.cost_musd.toFixed(2)} mUSD / query</div>
                {p.onFrontier && <div className="mt-1 text-emerald-600">on the frontier</div>}
              </div>
            );
          }}
        />
        {line.length > 1 && (
          <Scatter data={line} line={{ stroke: "#94a3b8", strokeDasharray: "4 4" }} shape={() => <g />} />
        )}
        <Scatter data={data}>
          {data.map((p) => (
            <Cell
              key={p.arch}
              fill={stageColor(p.arch)}
              stroke={p.onFrontier ? "#0f172a" : "none"}
              strokeWidth={p.onFrontier ? 2 : 0}
            />
          ))}
        </Scatter>
      </ScatterChart>
    </ResponsiveContainer>
  );
}

export function CostLatencyChart({
  cost,
  latency,
  archs,
  height = 300,
}: {
  cost: Record<string, number>;
  latency: Record<string, number>;
  archs: string[];
  height?: number;
}) {
  const data = archs.map((a) => ({
    name: label(a),
    arch: a,
    cost_musd: (cost[a] ?? 0) * 1000,
    seconds: (latency[a] ?? 0) / 1000,
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -20 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="name" tick={AXIS} axisLine={{ stroke: GRID }} tickLine={false} />
        <YAxis yAxisId="l" tick={AXIS} axisLine={false} tickLine={false} />
        <YAxis yAxisId="r" orientation="right" tick={AXIS} axisLine={false} tickLine={false} />
        <Tooltip
          {...TOOLTIP_STYLE}
          formatter={(v: ValueType | undefined, n: NameType | undefined): [string, string] =>
            String(n) === "cost_musd"
              ? [`${num(v, 2)} mUSD`, "cost / query"]
              : [`${num(v, 2)} s`, "latency"]
          }
        />
        <Legend
          wrapperStyle={{ fontSize: 11 }}
          formatter={(v: string) => (v === "cost_musd" ? "cost per query (mUSD)" : "latency (s)")}
        />
        <Bar yAxisId="l" dataKey="cost_musd" fill="#6366f1" radius={[3, 3, 0, 0]} />
        <Bar yAxisId="r" dataKey="seconds" fill="#f59e0b" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Precision and recall as k grows, one line pair per selected stage. */
export function RetrievalCurves({
  curves,
  archs,
  metric,
  height = 300,
}: {
  curves: Record<string, { k: number[]; precision: number[]; recall: number[] }>;
  archs: string[];
  metric: "precision" | "recall";
  height?: number;
}) {
  const ks = curves[archs[0]]?.k ?? [];
  const data = ks.map((k, i) => ({
    k,
    ...Object.fromEntries(archs.map((a) => [a, curves[a]?.[metric]?.[i] ?? null])),
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 14, left: -18 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" />
        <XAxis
          dataKey="k"
          tick={AXIS}
          axisLine={{ stroke: GRID }}
          tickLine={false}
          label={{ value: "top k", position: "insideBottom", offset: -8, style: AXIS }}
        />
        <YAxis domain={[0, 1]} tick={AXIS} axisLine={false} tickLine={false} />
        <Tooltip {...TOOLTIP_STYLE} formatter={fmtScore} />
        <Legend wrapperStyle={{ fontSize: 11 }} formatter={label} />
        {archs.map((a) => (
          <Line
            key={a}
            type="monotone"
            dataKey={a}
            stroke={stageColor(a)}
            strokeWidth={1.8}
            dot={{ r: 2 }}
            connectNulls
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Stacked failure-mode counts per stage. */
export function FailureModeChart({
  modes,
  archs,
  height = 320,
}: {
  modes: Record<string, Record<string, number>>;
  archs: string[];
  height?: number;
}) {
  const keys = Array.from(
    new Set(archs.flatMap((a) => Object.keys(modes[a] ?? {}))),
  ).filter((k) => k !== "ok");

  const colors: Record<string, string> = {
    retrieval_miss: "#ef4444",
    partial_retrieval: "#f97316",
    context_ignored: "#f59e0b",
    unfaithful_generation: "#a855f7",
    attack_succeeded: "#e11d48",
    unscored: "#94a3b8",
  };

  const data = archs.map((a) => ({
    name: label(a),
    ...Object.fromEntries(keys.map((k) => [k, modes[a]?.[k] ?? 0])),
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -22 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="name" tick={AXIS} axisLine={{ stroke: GRID }} tickLine={false} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} />
        <Tooltip {...TOOLTIP_STYLE} />
        <Legend
          wrapperStyle={{ fontSize: 10 }}
          formatter={(v: string) => v.replace(/_/g, " ")}
        />
        {keys.map((k) => (
          <Bar key={k} dataKey={k} stackId="f" fill={colors[k] ?? "#cbd5e1"} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Judge self-disagreement per stage, against the gate's regression tolerance. */
export function JudgeReliabilityChart({
  spread,
  archs,
  tolerance = 0.02,
  height = 260,
}: {
  spread: Record<string, number>;
  archs: string[];
  tolerance?: number;
  height?: number;
}) {
  const data = archs.map((a) => ({ name: label(a), arch: a, spread: spread[a] ?? 0 }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -20 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="name" tick={AXIS} axisLine={{ stroke: GRID }} tickLine={false} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} />
        <Tooltip {...TOOLTIP_STYLE} formatter={(v) => num(v, 4)} />
        <ReferenceLine
          y={tolerance}
          stroke="#ef4444"
          strokeDasharray="4 4"
          label={{ value: `gate tolerance ${tolerance}`, fontSize: 10, fill: "#ef4444" }}
        />
        <Bar dataKey="spread" radius={[3, 3, 0, 0]}>
          {data.map((d) => (
            <Cell key={d.arch} fill={stageColor(d.arch)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Simple labelled bar list, for the small stage-specific figures. */
export function MiniBars({
  data,
  height = 220,
  color = "#6366f1",
}: {
  data: { name: string; value: number }[];
  height?: number;
  color?: string;
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -22 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="name" tick={AXIS} axisLine={{ stroke: GRID }} tickLine={false} />
        <YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
        <Tooltip {...TOOLTIP_STYLE} />
        <Bar dataKey="value" fill={color} radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** FLARE's per-sentence confidence traces against its retrieval threshold. */
export function ConfidenceTraces({
  traces,
  threshold = 0.8,
  height = 260,
}: {
  traces: number[][];
  threshold?: number;
  height?: number;
}) {
  const longest = Math.max(...traces.map((t) => t.length), 1);
  const data = Array.from({ length: longest }, (_, i) => ({
    step: i + 1,
    ...Object.fromEntries(traces.slice(0, 10).map((t, j) => [`t${j}`, t[i] ?? null])),
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 14, left: -18 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" />
        <XAxis
          dataKey="step"
          tick={AXIS}
          axisLine={{ stroke: GRID }}
          tickLine={false}
          label={{ value: "sentence", position: "insideBottom", offset: -8, style: AXIS }}
        />
        <YAxis domain={[0, 1]} tick={AXIS} axisLine={false} tickLine={false} />
        <Tooltip {...TOOLTIP_STYLE} formatter={fmtScore} />
        <ReferenceLine
          y={threshold}
          stroke="#ef4444"
          strokeDasharray="4 4"
          label={{ value: "retrieval threshold", fontSize: 10, fill: "#ef4444" }}
        />
        {traces.slice(0, 10).map((_, j) => (
          <Line
            key={j}
            type="monotone"
            dataKey={`t${j}`}
            stroke="#a78bfa"
            strokeWidth={1.4}
            dot={{ r: 2 }}
            connectNulls
            legendType="none"
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
