from typing import TypedDict

Route = str  # "simple_qa" | "research" | "sql" | "out_of_scope"
ROUTES = ("simple_qa", "research", "sql", "out_of_scope")


class AgentState(TypedDict, total=False):
    question: str
    route: Route
    queries: list[str]
    docs: list[dict]  # RetrievedChunk.to_dict() (JSON-safe for the checkpointer)
    relevant: bool
    retries: int  # corrective-retrieval loops used
    web_used: bool
    answer: str
    citations: list[dict]
    supported: bool
    critique: str
    writer_loops: int
    require_approval: bool
    approved: bool
    approval_rounds: int
