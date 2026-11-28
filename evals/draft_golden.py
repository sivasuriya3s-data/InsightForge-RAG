"""Draft golden Q&A candidates from ingested chunks for HUMAN REVIEW.

    uv run python -m evals.draft_golden --n 40

Writes evals/golden_dataset.draft.json. Review every item (fix wrong answers, delete bad
questions), then copy the approved ones into evals/golden_dataset.json. LLM-drafted references
are only a starting point: an unreviewed golden set measures nothing.
"""

import argparse
import hashlib
import random
from pathlib import Path

from backend.agents.llm import LLM
from backend.agents.utils import parse_json
from evals.golden import GoldenItem, save_golden

MIN_WORDS = 40

SINGLE = """You write evaluation questions for a document Q&A system. From the passage, write ONE
question a user could ask whose answer is stated in the passage, plus the correct answer.
The question must be self-contained (no "this passage"/"the text"). Answer in 1-3 sentences,
using only the passage. Reply ONLY with JSON: {"question": "...", "answer": "..."}"""

MULTI = """You write evaluation questions for a document Q&A system. From the two passages, write
ONE question that REQUIRES information from BOTH passages, plus the correct answer. The question
must be self-contained. Reply ONLY with JSON: {"question": "...", "answer": "..."}"""


def _id(*texts: str) -> str:
    return hashlib.sha1("|".join(texts).encode()).hexdigest()[:10]


def _qa(reply: str) -> tuple[str, str] | None:
    p = parse_json(reply)
    if isinstance(p, dict) and p.get("question") and p.get("answer"):
        return str(p["question"]).strip(), str(p["answer"]).strip()
    return None


def draft_dataset(
    chunks: list[dict], llm: LLM, n: int = 40, multi_fraction: float = 0.25, seed: int = 7
) -> list[GoldenItem]:
    """`chunks`: Qdrant payload dicts (text, filename, doc_id, chunk_index, kind)."""
    rng = random.Random(seed)
    usable = [c for c in chunks if len(c["text"].split()) >= MIN_WORDS]
    rng.shuffle(usable)
    n_multi = int(n * multi_fraction)
    by_key = {(c["doc_id"], c["chunk_index"]): c for c in chunks}
    items: list[GoldenItem] = []
    seen: set[str] = set()

    for c in usable:
        if len(items) >= n - n_multi:
            break
        qa = _qa(llm.invoke(SINGLE, c["text"]))
        if qa and qa[0] not in seen:
            seen.add(qa[0])
            items.append(GoldenItem(
                id=_id(qa[0]), question=qa[0], reference_answer=qa[1],
                reference_contexts=[c["text"]], source=c["filename"],
                category="table" if c.get("kind") == "table" else "simple_qa",
            ))

    for c in usable:  # multi-hop: a chunk plus its neighbour in the same document
        if len(items) >= n:
            break
        nxt = by_key.get((c["doc_id"], c["chunk_index"] + 1))
        if not nxt:
            continue
        qa = _qa(llm.invoke(MULTI, f"Passage 1:\n{c['text']}\n\nPassage 2:\n{nxt['text']}"))
        if qa and qa[0] not in seen:
            seen.add(qa[0])
            items.append(GoldenItem(
                id=_id(qa[0]), question=qa[0], reference_answer=qa[1],
                reference_contexts=[c["text"], nxt["text"]], source=c["filename"],
                category="multi_hop",
            ))
    return items


def main() -> None:
    from qdrant_client import QdrantClient

    from backend.app.config import get_settings
    from backend.app.deps import get_llm

    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--out", type=Path, default=Path("evals/golden_dataset.draft.json"))
    args = ap.parse_args()
    s = get_settings()
    client = QdrantClient(url=s.qdrant_url)
    chunks, offset = [], None
    while True:
        points, offset = client.scroll(s.qdrant_collection, limit=256, offset=offset,
                                       with_payload=True)
        chunks += [p.payload for p in points if p.payload]
        if offset is None:
            break
    items = draft_dataset(chunks, get_llm(), args.n)
    save_golden(items, args.out)
    print(f"Drafted {len(items)} items -> {args.out}. REVIEW THEM before using.")


if __name__ == "__main__":
    main()
