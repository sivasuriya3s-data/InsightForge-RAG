"""Golden dataset schema + loader."""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["simple_qa", "multi_hop", "table", "sql"]


class GoldenItem(BaseModel):
    id: str
    question: str = Field(min_length=5)
    reference_answer: str = Field(min_length=1)
    reference_contexts: list[str] = []
    source: str = ""  # file the question was drafted from
    category: Category = "simple_qa"


def load_golden(path: Path) -> list[GoldenItem]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = [GoldenItem(**r) for r in raw]
    ids = [i.id for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("Golden dataset has duplicate ids")
    return items


def save_golden(items: list[GoldenItem], path: Path) -> None:
    path.write_text(
        json.dumps([i.model_dump() for i in items], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
