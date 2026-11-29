"""Thin LLM interface so nodes and baselines can be tested with a fake."""

import re
import time
from typing import Protocol

from backend.observability.metrics import LLM_CALLS, LLM_SECONDS

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class LLM(Protocol):
    def invoke(self, system: str, user: str, max_tokens: int | None = None) -> str:
        """`max_tokens` hard-caps the reply so one call can never run away."""
        ...


def strip_think(text: str) -> str:
    """Qwen3 emits <think>...</think> reasoning blocks; remove them."""
    return _THINK.sub("", text).strip()


class OllamaLLM:
    """Ollama chat model via LangChain. Every call is traced to Langfuse when configured."""

    def __init__(
        self,
        base_url: str,
        model: str,
        callbacks: list | None = None,
        reasoning: bool = False,
        timeout: float | None = 300,
        keep_alive: str | None = "30m",
    ):
        from langchain_ollama import ChatOllama

        self._chat = ChatOllama(
            base_url=base_url,
            model=model,
            temperature=0,
            reasoning=reasoning,
            keep_alive=keep_alive,  # avoid reloading the model from disk between calls
            client_kwargs={"timeout": timeout},
        )
        self._callbacks = callbacks or []

    def invoke(self, system: str, user: str, max_tokens: int | None = None) -> str:
        extra = {"options": {"temperature": 0, "num_predict": max_tokens}} if max_tokens else {}
        start = time.perf_counter()
        try:
            msg = self._chat.invoke(
                [("system", system), ("human", user)],
                config={"callbacks": self._callbacks},
                **extra,
            )
        except Exception:
            LLM_CALLS.labels("error").inc()
            raise
        finally:
            LLM_SECONDS.observe(time.perf_counter() - start)
        LLM_CALLS.labels("ok").inc()
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        return strip_think(content)
