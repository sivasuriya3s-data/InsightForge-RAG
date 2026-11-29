"""Structure-aware chunking: never crosses section boundaries, tables stay intact."""

import math
from itertools import groupby

from backend.ingestion.models import Chunk, Element

TOKENS_PER_WORD = 1.3  # cheap estimate; avoids loading a tokenizer


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text.split()) * TOKENS_PER_WORD)


def _tokens(units: list[tuple[str, int | None]]) -> int:
    return sum(estimate_tokens(t) for t, _ in units)


def _split_long(text: str, max_tokens: int) -> list[str]:
    words = text.split()
    step = max(1, int(max_tokens / TOKENS_PER_WORD))
    return [" ".join(words[i : i + step]) for i in range(0, len(words), step)]


def _split_table(text: str, max_tokens: int) -> list[str]:
    """Split an oversized markdown table by rows, repeating the header."""
    lines = text.splitlines()
    if len(lines) < 3:
        return _split_long(text, max_tokens)
    header, rows = lines[:2], lines[2:]
    parts: list[str] = []
    cur: list[str] = []
    for row in rows:
        if cur and estimate_tokens("\n".join([*header, *cur, row])) > max_tokens:
            parts.append("\n".join([*header, *cur]))
            cur = []
        cur.append(row)
    if cur:
        parts.append("\n".join([*header, *cur]))
    return parts


def chunk_elements(
    elements: list[Element], max_tokens: int = 700, overlap_tokens: int = 80
) -> list[Chunk]:
    if overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be smaller than max_tokens")
    chunks: list[Chunk] = []

    def emit(units: list[tuple[str, int | None]], section: str | None, kind: str) -> None:
        pages = [p for _, p in units if p is not None]
        chunks.append(
            Chunk(
                text="\n\n".join(t for t, _ in units),
                chunk_index=len(chunks),
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
                section=section,
                kind=kind,  # type: ignore[arg-type]
            )
        )

    for section, group in groupby(elements, key=lambda e: e.section):
        buf: list[tuple[str, int | None]] = []
        new_in_buf = 0  # units added since the last flush (excludes overlap seed)

        def flush(section: str | None = section) -> None:
            nonlocal buf, new_in_buf
            if new_in_buf:
                emit(buf, section, "text")
            seed: list[tuple[str, int | None]] = []
            total = 0
            for unit in reversed(buf):
                total += estimate_tokens(unit[0])
                if total > overlap_tokens:
                    break
                seed.insert(0, unit)
            buf, new_in_buf = seed, 0

        for el in group:
            if el.kind == "table":
                flush()
                buf, new_in_buf = [], 0
                pieces = (
                    [el.text]
                    if estimate_tokens(el.text) <= max_tokens
                    else _split_table(el.text, max_tokens)
                )
                for piece in pieces:
                    emit([(piece, el.page)], section, "table")
                continue
            for piece in _split_long(el.text, max_tokens):
                need = estimate_tokens(piece)
                if buf and _tokens(buf) + need > max_tokens:
                    flush()
                    if _tokens(buf) + need > max_tokens:  # overlap seed doesn't fit: drop it
                        buf = []
                buf.append((piece, el.page))
                new_in_buf += 1
        if new_in_buf:
            emit(buf, section, "text")
    return chunks
