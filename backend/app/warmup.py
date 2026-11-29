"""Load heavy models in the background at startup so the first user request isn't slow."""

import logging
import tempfile
from pathlib import Path

from backend.app.deps import get_embedder, get_guardrails, get_reranker
from backend.ingestion.parser import parse_document
from backend.retrieval.models import RetrievedChunk

log = logging.getLogger(__name__)


def tiny_pdf() -> bytes:
    """A minimal valid one-page PDF, used to make Docling fetch its models up front."""
    text = "InsightForge warmup page."
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(pdf))
        pdf += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    pdf += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    pdf += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return pdf


def _warm_docling() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "warmup.pdf"
        path.write_bytes(tiny_pdf())
        parse_document(path)


def warmup_models() -> None:
    """Blocking; run in a thread. Failures are logged, never fatal (models load lazily anyway)."""
    steps = {
        "embedder": lambda: get_embedder().embed(["warmup"]),
        "reranker": lambda: get_reranker().rerank(
            "warmup", [RetrievedChunk("warmup", "w", "w", 0)], 1
        ),
        "guardrails": lambda: get_guardrails().check_query("warmup"),
        "docling": _warm_docling,  # downloads layout/table models: the slow first-PDF step
    }
    for name, step in steps.items():
        try:
            step()
            log.warning("warmup: %s ready", name)
        except Exception:  # noqa: BLE001
            log.warning("warmup: %s failed (will load on first use)", name, exc_info=True)
