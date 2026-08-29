import clsx from "clsx";
import Link from "next/link";
import type { ReactNode } from "react";

import { STAGE_BY_ID, stageColor } from "@/lib/stages";
import { TAG_LABELS, type Tag } from "@/lib/types";

export function Card({
  children,
  className,
  title,
  subtitle,
  right,
}: {
  children: ReactNode;
  className?: string;
  title?: ReactNode;
  subtitle?: ReactNode;
  right?: ReactNode;
}) {
  return (
    <section
      className={clsx(
        "rounded-2xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]",
        className,
      )}
    >
      {(title || right) && (
        <header className="mb-4 flex items-start justify-between gap-4">
          <div>
            {title && <h2 className="text-[15px] font-semibold text-slate-900">{title}</h2>}
            {subtitle && <p className="mt-1 text-[13px] leading-relaxed text-slate-500">{subtitle}</p>}
          </div>
          {right}
        </header>
      )}
      {children}
    </section>
  );
}

export function StageBadge({
  id,
  size = "md",
  href,
}: {
  id: string;
  size?: "sm" | "md";
  href?: string;
}) {
  const meta = STAGE_BY_ID[id];
  const inner = (
    <span
      className={clsx(
        "inline-flex items-center gap-1.5 rounded-full border font-medium",
        size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs",
      )}
      style={{ borderColor: `${stageColor(id)}55`, background: `${stageColor(id)}12`, color: "#334155" }}
    >
      <span className="size-2 rounded-full" style={{ background: stageColor(id) }} />
      <span className="font-mono">{id}</span>
      {meta && <span className="text-slate-600">{meta.short}</span>}
    </span>
  );
  return href ? (
    <Link href={href} className="transition-opacity hover:opacity-80">
      {inner}
    </Link>
  ) : (
    inner
  );
}

const TAG_STYLES: Record<Tag, string> = {
  factual: "bg-sky-50 text-sky-700 border-sky-200",
  multihop: "bg-violet-50 text-violet-700 border-violet-200",
  global: "bg-teal-50 text-teal-700 border-teal-200",
  adversarial: "bg-rose-50 text-rose-700 border-rose-200",
};

export function TagBadge({ tag }: { tag: Tag }) {
  return (
    <span
      className={clsx(
        "inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium",
        TAG_STYLES[tag],
      )}
    >
      {TAG_LABELS[tag]}
    </span>
  );
}

export function Metric({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  tone?: "default" | "good" | "bad";
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2">
      <div className="text-[10px] font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div
        className={clsx(
          "mt-0.5 text-lg font-semibold tabular-nums",
          tone === "good" && "text-emerald-600",
          tone === "bad" && "text-rose-600",
          tone === "default" && "text-slate-900",
        )}
      >
        {value}
      </div>
      {hint && <div className="text-[10px] text-slate-400">{hint}</div>}
    </div>
  );
}

/** Score colour ramp shared by every table, grid and heatmap on the site. */
export function scoreColor(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "#f1f5f9";
  const clamped = Math.max(0, Math.min(1, v));
  if (clamped >= 0.85) return "#059669";
  if (clamped >= 0.7) return "#34d399";
  if (clamped >= 0.5) return "#fbbf24";
  if (clamped >= 0.3) return "#fb923c";
  return "#ef4444";
}

export function fmt(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toFixed(digits);
}

export function Bar({ value, color }: { value: number; color?: string }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
      <div
        className="h-full rounded-full transition-[width] duration-500"
        style={{ width: `${pct}%`, background: color ?? scoreColor(value) }}
      />
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center text-[13px] text-slate-500">
      {children}
    </div>
  );
}
