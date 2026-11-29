from pydantic import BaseModel


class IngestResponse(BaseModel):
    doc_id: str
    filename: str
    n_chunks: int
    n_dropped: int = 0
    n_pii_masked: int = 0
    duplicate: bool = False
