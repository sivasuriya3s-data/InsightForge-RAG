import re

from backend.agents import prompts
from backend.agents.context import citation_for, format_context
from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState
from backend.retrieval.models import RetrievedChunk

_CITE = re.compile(r"\[(\d+)\]")


def writer_node(state: AgentState, deps: AgentDeps) -> dict:
    docs = [RetrievedChunk.from_dict(d) for d in state.get("docs", [])]
    loops = state.get("writer_loops", 0) + 1
    if not docs:
        return {"answer": prompts.NO_SOURCES_REPLY, "citations": [], "writer_loops": loops}
    system = prompts.WRITER
    critique = state.get("critique", "")
    if critique and not state.get("supported", True):
        system += prompts.WRITER_REVISE.format(critique=critique)
    user = f"Sources:\n{format_context(docs)}\n\nQuestion: {state['question']}"
    answer = deps.llm.invoke(system, user, max_tokens=prompts.MAX_TOKENS["writer"])
    cited = sorted({int(n) for n in _CITE.findall(answer) if 1 <= int(n) <= len(docs)})
    return {
        "answer": answer,
        "citations": [citation_for(n, docs[n - 1]) for n in cited],
        "writer_loops": loops,
    }
