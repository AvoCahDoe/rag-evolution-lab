import type { Metadata } from "next";

import { Compare } from "./Compare";

export const metadata: Metadata = {
  title: "Compare · RAG Evolution Lab",
  description: "Race up to nine RAG architectures on the same question, side by side.",
};

export default function ComparePage() {
  return (
    <div className="space-y-6">
      <header className="max-w-3xl space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Compare</h1>
        <p className="text-[14px] leading-relaxed text-slate-600">
          The same question through several architectures at once. This is where the story stops
          being a straight line: on plenty of questions a cheap early stage already answers
          correctly, and one of the elaborate later ones talks itself out of the right answer.
        </p>
      </header>
      <Compare />
    </div>
  );
}
