"""Write the graph as a Mermaid diagram: `uv run python -m backend.agents.export_mermaid`."""

from pathlib import Path
from unittest.mock import MagicMock

from backend.agents.deps import AgentDeps
from backend.agents.graph import build_graph


def main(out: Path = Path("docs/agent_graph.md")) -> None:
    deps = AgentDeps(*(MagicMock() for _ in range(4)))
    mermaid = build_graph(deps).get_graph().draw_mermaid()
    out.write_text(f"# Agent graph\n\n```mermaid\n{mermaid}\n```\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
