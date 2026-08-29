import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

import { Nav } from "@/components/Nav";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "RAG Evolution Lab",
  description:
    "Nine RAG architectures, each one motivated by a measured failure of the one before it. Same corpus, same questions, same judge.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col">
        <Nav />
        <main className="mx-auto w-full max-w-7xl flex-1 px-5 py-8">{children}</main>
        <footer className="border-t border-slate-200 bg-white">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-5 py-4 text-[12px] text-slate-500">
            <span>
              28 questions · 9 architectures · DeepSeek judge, median of three passes per answer
            </span>
            <span>
              Retrieval and reranking run locally on{" "}
              <code className="rounded bg-slate-100 px-1 py-0.5 text-[11px]">bge-small-en-v1.5</code>
            </span>
          </div>
        </footer>
      </body>
    </html>
  );
}
