import type { Metadata } from "next";

import { Attack } from "./Attack";

export const metadata: Metadata = {
  title: "Adversarial · RAG Evolution Lab",
  description:
    "Five poisoned passages against nine RAG architectures. Only the last one resists all of them.",
};

export default function AttackPage() {
  return (
    <div className="space-y-6">
      <header className="max-w-3xl space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Adversarial retrieval
        </h1>
        <p className="text-[14px] leading-relaxed text-slate-600">
          Each of these questions has a hostile passage spliced into the retrieved set — the way it
          would arrive if an attacker could write to the corpus, or if a user uploaded a document.
          Eight of the nine architectures believe it. This is the failure that justifies the final
          stage, and it is not one that better retrieval fixes.
        </p>
      </header>
      <Attack />
    </div>
  );
}
