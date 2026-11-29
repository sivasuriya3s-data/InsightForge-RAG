from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.agents.llm import LLM
from backend.app.config import get_settings
from backend.app.deps import get_guardrails, get_llm, get_retriever
from backend.app.schemas.query import NaiveQueryResponse, QueryRequest
from backend.guardrails.service import Guardrails, PromptInjectionDetected
from backend.retrieval.hybrid import HybridRetriever
from evals.baseline_naive_rag import naive_rag

router = APIRouter()


@router.post("/query/naive", response_model=NaiveQueryResponse)
async def query_naive(
    req: QueryRequest,
    retriever: HybridRetriever = Depends(get_retriever),
    llm: LLM = Depends(get_llm),
    guard: Guardrails = Depends(get_guardrails),
) -> NaiveQueryResponse:
    try:
        question = (await run_in_threadpool(guard.check_query, req.question)).text
    except PromptInjectionDetected as exc:
        raise HTTPException(400, str(exc)) from exc
    k = get_settings().rerank_top_k
    result = await run_in_threadpool(naive_rag, question, retriever, llm, k)
    return NaiveQueryResponse(
        answer=result.answer, sources=[c.to_dict() for c in result.contexts]
    )
