"""Download the corpus from Wikipedia into data/corpus/*.json.

    python -m backend.ingestion.fetch_corpus

Plain-text extracts only: no wikitext, no infobox tables, no reference clutter, so
chunk boundaries land on real prose. Idempotent - already-downloaded articles are
skipped unless --force.
"""

from __future__ import annotations

import argparse
import json
import re
import time

import httpx

from backend.core.config import CORPUS_DIR
from backend.ingestion.corpus_spec import TITLES

API = "https://en.wikipedia.org/w/api.php"
# Wikimedia's policy rejects generic agents with 403; the string must identify the
# tool and carry contact info.
UA = "RAG-Evolution-Lab/0.1 (https://github.com/rag-evolution-lab; farid.elboubkraoui@w-ays.de)"

# Trailing sections that are navigation, not content.
DROP_SECTIONS = {
    "see also", "references", "further reading", "external links", "notes",
    "citations", "bibliography", "sources", "footnotes",
}


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")


def clean(text: str) -> str:
    out: list[str] = []
    for block in text.split("\n"):
        line = block.rstrip()
        heading = re.fullmatch(r"=+\s*(.*?)\s*=+", line.strip())
        if heading:
            name = heading.group(1).strip().lower()
            if name in DROP_SECTIONS:
                break
            out.append(f"\n## {heading.group(1).strip()}\n")
            continue
        if line.strip():
            out.append(line.strip())
    body = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def fetch_one(client: httpx.Client, title: str) -> dict | None:
    """One article per request.

    The extracts API caps `exlimit` at 1 unless `exintro` is set, so a multi-title
    request returns full text for exactly one page and empty extracts for the rest.
    Batching here silently truncates the corpus, so we do not batch.
    """
    resp = client.get(
        API,
        params={
            "action": "query",
            "format": "json",
            "prop": "extracts|info",
            "explaintext": 1,
            "exsectionformat": "wiki",
            "redirects": 1,
            "inprop": "url",
            "titles": title,
        },
        timeout=60,
    )
    resp.raise_for_status()
    pages = resp.json().get("query", {}).get("pages", {})
    for p in pages.values():
        if "missing" not in p:
            return p
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--min-chars", type=int, default=1200)
    args = ap.parse_args()

    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    todo = TITLES if args.force else [t for t in TITLES if not (CORPUS_DIR / f"{slug(t)}.json").exists()]
    if not todo:
        print(f"corpus already complete: {len(list(CORPUS_DIR.glob('*.json')))} docs")
        return

    written = skipped = 0
    with httpx.Client(headers={"User-Agent": UA, "Api-User-Agent": UA}) as client:
        for i, title in enumerate(todo, 1):
            try:
                page = fetch_one(client, title)
            except Exception as e:
                print(f"  {title}: request failed ({e}); retrying once")
                time.sleep(3)
                try:
                    page = fetch_one(client, title)
                except Exception as e2:
                    print(f"  {title}: gave up ({e2})")
                    skipped += 1
                    continue
            if page is None:
                print(f"  no such article: {title}")
                skipped += 1
                continue
            body = clean(page.get("extract", "") or "")
            if len(body) < args.min_chars:
                print(f"  skip (too short, {len(body)} chars): {title}")
                skipped += 1
                continue
            # `redirects=1` means the resolved title can differ; slug the requested
            # title so gold_docs in the eval set stay stable.
            doc = {
                "doc_id": slug(title),
                "title": page.get("title", title),
                "url": page.get("fullurl", ""),
                "text": body,
                "chars": len(body),
            }
            (CORPUS_DIR / f"{doc['doc_id']}.json").write_text(
                json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            written += 1
            if i % 10 == 0:
                print(f"  {i}/{len(todo)}")
            time.sleep(0.15)

    total = len(list(CORPUS_DIR.glob("*.json")))
    chars = sum(json.loads(p.read_text(encoding="utf-8"))["chars"] for p in CORPUS_DIR.glob("*.json"))
    print(f"\nwrote {written}, skipped {skipped}; corpus now {total} docs, {chars:,} chars")


if __name__ == "__main__":
    main()
