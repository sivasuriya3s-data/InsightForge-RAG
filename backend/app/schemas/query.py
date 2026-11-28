from typing import Any

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = None
    require_approval: bool = False


class NaiveQueryResponse(BaseModel):
    answer: str
    sources: list[dict[str, Any]]


class ResumeRequest(BaseModel):
    approved: bool
    feedback: str = ""
