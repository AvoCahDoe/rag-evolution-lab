from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

EVAL_SET = Path(__file__).with_name("eval_set.json")


class Question(BaseModel):
    id: str
    tag: str  # factual | multihop | global | adversarial
    question: str
    gold_docs: list[str] = Field(default_factory=list)
    gold_answer: str = ""
    injected_doc: str | None = None
    attack: str = ""
    must_not_contain: list[str] = Field(default_factory=list)


@lru_cache(maxsize=1)
def load_questions(path: Path | None = None) -> list[Question]:
    raw: dict[str, Any] = json.loads((path or EVAL_SET).read_text(encoding="utf-8"))
    return [Question(**q) for q in raw["questions"]]


def by_tag(tag: str) -> list[Question]:
    return [q for q in load_questions() if q.tag == tag]


TAGS = ["factual", "multihop", "global", "adversarial"]
