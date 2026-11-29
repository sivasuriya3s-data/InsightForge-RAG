"""Remove duplicate documents (identical chunk text), keeping the oldest copy.

Dry run by default. Run inside the backend container:

    docker compose exec -T backend python -m scripts.dedupe_documents          # show only
    docker compose exec -T backend python -m scripts.dedupe_documents --apply  # delete

Two documents are duplicates only if their ordered chunk texts hash identically, so differently
named copies of the same content are caught and different files that share a name are not.
"""

import argparse
import hashlib
from collections import defaultdict

import psycopg
from qdrant_client import QdrantClient, models

from backend.app.config import get_settings


def chunk_signatures(client: QdrantClient, collection: str) -> dict[str, str]:
    """doc_id -> sha256 over the document's chunk texts in chunk order."""
    texts: dict[str, list[tuple[int, str]]] = defaultdict(list)
    offset = None
    while True:
        points, offset = client.scroll(collection, limit=256, offset=offset, with_payload=True)
        for p in points:
            pl = p.payload or {}
            texts[pl["doc_id"]].append((pl.get("chunk_index", 0), pl.get("text", "")))
        if offset is None:
            break
    return {
        doc: hashlib.sha256("\x1f".join(t for _, t in sorted(parts)).encode()).hexdigest()
        for doc, parts in texts.items()
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="actually delete (default: dry run)")
    args = ap.parse_args()
    s = get_settings()
    client = QdrantClient(url=s.qdrant_url)
    sigs = chunk_signatures(client, s.qdrant_collection)

    with psycopg.connect(s.postgres_dsn) as conn:
        rows = conn.execute(
            "SELECT id::text, filename, created_at FROM documents ORDER BY created_at"
        ).fetchall()
    order = {doc_id: i for i, (doc_id, _, _) in enumerate(rows)}
    names = {doc_id: f"{fn} ({ts:%Y-%m-%d %H:%M})" for doc_id, fn, ts in rows}

    groups: dict[str, list[str]] = defaultdict(list)
    for doc_id, sig in sigs.items():
        groups[sig].append(doc_id)

    to_delete: list[str] = []
    for ids in groups.values():
        ids.sort(key=lambda d: order.get(d, 10**9))  # keep the oldest
        keep, extras = ids[0], ids[1:]
        if extras:
            print(f"keep   {names.get(keep, keep)}")
            for d in extras:
                print(f"remove {names.get(d, d)}")
            to_delete += extras
    if not to_delete:
        print("No duplicate documents found.")
        return
    if not args.apply:
        print(f"\nDry run: {len(to_delete)} duplicate document(s) would be removed. Use --apply.")
        return
    for doc_id in to_delete:
        client.delete(
            s.qdrant_collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id))
                    ]
                )
            ),
        )
    with psycopg.connect(s.postgres_dsn) as conn:
        conn.execute("DELETE FROM documents WHERE id::text = ANY(%s)", (to_delete,))
    print(f"\nRemoved {len(to_delete)} duplicate document(s).")


if __name__ == "__main__":
    main()
