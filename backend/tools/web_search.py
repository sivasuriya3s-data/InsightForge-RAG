"""Web search via a self-hosted SearXNG instance (JSON API)."""

from typing import Protocol

import httpx

from backend.retrieval.models import RetrievedChunk


class WebSearcher(Protocol):
    def search(self, query: str, n: int = 5) -> list[RetrievedChunk]: ...


class SearxngSearch:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def search(self, query: str, n: int = 5) -> list[RetrievedChunk]:
        try:
            resp = httpx.get(
                f"{self.base_url}/search",
                params={"q": query, "format": "json"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
        except (httpx.HTTPError, ValueError):
            return []  # web search is a best-effort fallback
        chunks = []
        for i, r in enumerate(results[:n]):
            url = r.get("url", "")
            text = f"{r.get('title', '')}\n{r.get('content', '')}".strip()
            if url and text:
                chunks.append(
                    RetrievedChunk(
                        text=text, doc_id=f"web:{url}", filename=url, chunk_index=i, kind="web"
                    )
                )
        return chunks
