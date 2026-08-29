"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import clsx from "clsx";
import { Activity, CircleSlash } from "lucide-react";

import { API_URL, probeHealth, type Health } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Overview" },
  { href: "/try", label: "Playground" },
  { href: "/compare", label: "Compare" },
  { href: "/results", label: "Results" },
  { href: "/attack", label: "Adversarial" },
];

/**
 * Probes the optional local backend once per mount and shows the outcome, so it is always
 * obvious whether the numbers on screen are recorded or live.
 */
export function BackendStatus() {
  const [health, setHealth] = useState<Health | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    let alive = true;
    probeHealth().then((h) => {
      if (!alive) return;
      setHealth(h);
      setChecked(true);
    });
    return () => {
      alive = false;
    };
  }, []);

  if (!checked) {
    return <span className="text-[11px] text-slate-400">checking backend…</span>;
  }

  if (!health) {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-500"
        title={`No backend at ${API_URL}. Everything on this site is served from the committed evaluation results.`}
      >
        <CircleSlash className="size-3" />
        Cached results
      </span>
    );
  }

  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-700"
      title={`${health.llm_model} · ${health.vector_store} · ${health.embeddings}`}
    >
      <Activity className="size-3" />
      Backend live
    </span>
  );
}

export function Nav() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-50 border-b border-slate-200 bg-white/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-5">
        <Link href="/" className="flex shrink-0 items-center gap-2">
          <span className="grid size-7 place-items-center rounded-lg bg-slate-900 text-[11px] font-bold text-white">
            RAG
          </span>
          <span className="hidden text-[13px] font-semibold text-slate-900 sm:inline">
            Evolution Lab
          </span>
        </Link>

        <nav className="flex flex-1 items-center gap-1 overflow-x-auto">
          {LINKS.map((l) => {
            const active = l.href === "/" ? pathname === "/" : pathname.startsWith(l.href);
            return (
              <Link
                key={l.href}
                href={l.href}
                className={clsx(
                  "shrink-0 rounded-lg px-2.5 py-1.5 text-[13px] transition-colors",
                  active
                    ? "bg-slate-100 font-medium text-slate-900"
                    : "text-slate-500 hover:bg-slate-50 hover:text-slate-900",
                )}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex shrink-0 items-center gap-3">
          <BackendStatus />
          <a
            href="https://github.com/AvoCahDoe/rag-evolution-lab"
            target="_blank"
            rel="noreferrer"
            className="hidden text-[13px] text-slate-500 transition-colors hover:text-slate-900 sm:inline"
          >
            GitHub
          </a>
        </div>
      </div>
    </header>
  );
}
