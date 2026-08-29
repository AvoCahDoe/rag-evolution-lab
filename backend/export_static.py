"""Export the architecture specs the frontend needs to render a stage offline.

    python -m backend.export_static

The showcase draws every pipeline from each stage's `graph_spec`. Rather than restate
those node sets in TypeScript, where they would silently drift the moment a stage
changes, this writes them out from the registry itself. Run it whenever a `graph_spec`
changes; `npm run build` calls it via the frontend's prebuild step.
"""

from __future__ import annotations

import json

from backend.architectures.registry import all_architectures
from backend.core.config import REPO_ROOT

OUT = REPO_ROOT / "frontend" / "public" / "data" / "architectures.json"


def main() -> None:
    archs = [a.describe() for a in all_architectures()]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(archs, indent=2, ensure_ascii=False), encoding="utf-8")
    nodes = sum(len(a["graph"]["nodes"]) for a in archs)
    print(f"wrote {len(archs)} architectures ({nodes} nodes) to {OUT}")


if __name__ == "__main__":
    main()
