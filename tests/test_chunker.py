import pytest

from backend.ingestion.chunker import chunk_elements, estimate_tokens
from backend.ingestion.models import Element


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_small_section_single_chunk_keeps_metadata() -> None:
    els = [
        Element("hello world", page=2, section="Intro"),
        Element("more", page=3, section="Intro"),
    ]
    chunks = chunk_elements(els, max_tokens=100, overlap_tokens=10)
    assert len(chunks) == 1
    c = chunks[0]
    assert (c.page_start, c.page_end, c.section) == (2, 3, "Intro")
    assert c.chunk_index == 0


def test_never_crosses_section_boundary() -> None:
    els = [Element("a b c", 1, "A"), Element("d e f", 1, "B")]
    chunks = chunk_elements(els, max_tokens=100, overlap_tokens=10)
    assert [c.section for c in chunks] == ["A", "B"]
    assert [c.chunk_index for c in chunks] == [0, 1]


def test_respects_max_tokens_and_overlaps() -> None:
    els = [Element(words(30, f"p{i}_"), page=1, section="S") for i in range(10)]
    chunks = chunk_elements(els, max_tokens=120, overlap_tokens=45)
    assert len(chunks) > 1
    assert all(estimate_tokens(c.text) <= 120 for c in chunks)
    # overlap: last paragraph of chunk N starts chunk N+1
    last_para = chunks[0].text.split("\n\n")[-1]
    assert chunks[1].text.startswith(last_para)


def test_oversized_paragraph_is_split() -> None:
    chunks = chunk_elements([Element(words(500), 1, "S")], max_tokens=100, overlap_tokens=10)
    assert len(chunks) > 1
    assert all(estimate_tokens(c.text) <= 100 for c in chunks)


def test_table_kept_whole_and_flushes_text() -> None:
    table = "| a | b |\n| --- | --- |\n| 1 | 2 |"
    els = [Element("intro text", 1, "S"), Element(table, 1, "S", "table"), Element("after", 2, "S")]
    chunks = chunk_elements(els, max_tokens=100, overlap_tokens=10)
    assert [c.kind for c in chunks] == ["text", "table", "text"]
    assert chunks[1].text == table


def test_large_table_split_repeats_header() -> None:
    rows = [f"| r{i} | {i} |" for i in range(200)]
    table = "\n".join(["| a | b |", "| --- | --- |", *rows])
    chunks = chunk_elements([Element(table, None, "S", "table")], max_tokens=100, overlap_tokens=10)
    assert len(chunks) > 1
    assert all(c.text.startswith("| a | b |\n| --- | --- |") for c in chunks)
    assert all(c.kind == "table" for c in chunks)


def test_overlap_must_be_smaller_than_max() -> None:
    with pytest.raises(ValueError):
        chunk_elements([], max_tokens=10, overlap_tokens=10)


def test_empty_input() -> None:
    assert chunk_elements([]) == []
