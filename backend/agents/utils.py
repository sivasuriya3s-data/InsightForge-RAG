import json
import re
from typing import Any

_JSON = re.compile(r"(\{.*\}|\[.*\])", re.DOTALL)


def parse_json(text: str) -> Any | None:
    """Extract the first JSON object/array from an LLM reply; None if unparseable."""
    m = _JSON.search(text)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None
