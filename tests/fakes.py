from collections.abc import Callable


class ScriptedLLM:
    """Fake LLM. `script` maps a substring of the system prompt to a reply (or callable)."""

    def __init__(self, script: dict[str, str | Callable[[str, str], str]], default: str = ""):
        self.script = script
        self.default = default
        self.calls: list[tuple[str, str]] = []
        self.caps: list[int | None] = []

    def invoke(self, system: str, user: str, max_tokens: int | None = None) -> str:
        self.calls.append((system, user))
        self.caps.append(max_tokens)
        for key, reply in self.script.items():
            if key in system:
                return reply(system, user) if callable(reply) else reply
        return self.default
