from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    doc_id: str
    filename: str
    chunk_index: int
    page_start: int | None = None
    page_end: int | None = None
    section: str | None = None
    score: float = 0.0
    kind: str = "text"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RetrievedChunk":
        return cls(**d)

    @property
    def key(self) -> tuple[str, int]:
        return (self.doc_id, self.chunk_index)
