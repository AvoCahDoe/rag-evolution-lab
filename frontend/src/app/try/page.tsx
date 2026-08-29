import type { Metadata } from "next";

import { Playground } from "./Playground";

export const metadata: Metadata = {
  title: "Playground · RAG Evolution Lab",
  description:
    "Run any of the nine RAG architectures on any question and watch its pipeline execute node by node.",
};

export default function TryPage() {
  return (
    <div className="space-y-6">
      <header className="max-w-3xl space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Playground</h1>
        <p className="text-[14px] leading-relaxed text-slate-600">
          Pick an architecture and a question. Recorded answers come from the evaluation sweep and
          carry the judge&apos;s scores; a live run streams from a local backend and animates the
          pipeline as each node executes. On the adversarial questions, toggle the injected passage
          to watch a stage get fooled in real time.
        </p>
      </header>
      <Playground />
    </div>
  );
}
