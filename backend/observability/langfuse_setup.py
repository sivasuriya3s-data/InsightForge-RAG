"""Langfuse tracing helpers. Tracing silently disables itself when keys are not configured."""

import os
from collections.abc import Callable
from typing import Any, TypeVar

from backend.app.config import Settings, get_settings

F = TypeVar("F", bound=Callable[..., Any])


def langfuse_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return bool(s.langfuse_public_key and s.langfuse_secret_key.get_secret_value())


def configure_langfuse(settings: Settings | None = None) -> bool:
    """Export settings to the env vars the Langfuse SDK reads. Returns whether tracing is on."""
    s = settings or get_settings()
    if not langfuse_enabled(s):
        return False
    os.environ["LANGFUSE_PUBLIC_KEY"] = s.langfuse_public_key
    os.environ["LANGFUSE_SECRET_KEY"] = s.langfuse_secret_key.get_secret_value()
    os.environ["LANGFUSE_HOST"] = s.langfuse_host
    return True


def get_callbacks(settings: Settings | None = None) -> list[Any]:
    """LangChain callbacks that trace every LLM call to Langfuse (empty when disabled)."""
    if not configure_langfuse(settings):
        return []
    from langfuse.langchain import CallbackHandler

    return [CallbackHandler()]


def traced(name: str) -> Callable[[F], F]:
    """Decorator: wrap a function in a Langfuse span when tracing is enabled."""

    def deco(fn: F) -> F:
        if not langfuse_enabled():
            return fn
        from langfuse import observe

        return observe(name=name)(fn)  # type: ignore[return-value]

    return deco
