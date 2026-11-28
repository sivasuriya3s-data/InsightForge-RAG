from backend.retrieval.models import RetrievedChunk


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Numbered source blocks the LLM can cite as [n]."""
    blocks = []
    for i, c in enumerate(chunks, 1):
        loc = c.filename
        if c.page_start is not None:
            loc += f", p.{c.page_start}" + (
                f"-{c.page_end}" if c.page_end and c.page_end != c.page_start else ""
            )
        if c.section:
            loc += f", section: {c.section}"
        blocks.append(f"[{i}] ({loc})\n{c.text}")
    return "\n\n".join(blocks)


def citation_for(n: int, c: RetrievedChunk) -> dict:
    return {
        "n": n,
        "doc_id": c.doc_id,
        "filename": c.filename,
        "page_start": c.page_start,
        "page_end": c.page_end,
        "section": c.section,
        "text": c.text,
    }
