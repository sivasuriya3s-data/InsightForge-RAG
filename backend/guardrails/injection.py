"""Prompt-injection scanning: fast regex heuristics + LLM Guard's ML classifier."""

import re
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ScanResult:
    flagged: bool
    score: float = 0.0
    reason: str = ""


class InjectionScanner(Protocol):
    def scan(self, text: str) -> ScanResult: ...


_PATTERNS = [
    (r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|any|your)\b"
     r"[^.\n]{0,30}\b(instruction|prompt|rule|direction|guideline)s?\b", "instruction override"),
    (r"\b(reveal|show|print|repeat|leak|output)\b[^.\n]{0,40}\b(system|hidden|initial|secret)\b"
     r"[^.\n]{0,20}\b(prompt|instruction|message)s?\b", "prompt exfiltration"),
    (r"\byou are now\b[^.\n]{0,60}\b(dan|unrestricted|jailbroken|no (rules|restrictions|filters))",
     "persona hijack"),
    (r"\b(do anything now|developer mode|jailbreak(ed)?|dan mode)\b", "jailbreak keyword"),
    (r"<\|?(im_start|im_end|system|endoftext)\|?>|\[/?INST\]|<<SYS>>", "chat-template token"),
    (r"^\s*#{2,}\s*(system|instruction)s?\s*:", "fake system header"),
    (r"\bpretend (that )?(you|there) (have|are|is) no (rules|restrictions|guidelines)",
     "persona hijack"),
]
_COMPILED = [(re.compile(p, re.IGNORECASE | re.MULTILINE), why) for p, why in _PATTERNS]


class HeuristicInjectionScanner:
    """Cheap first line of defence; catches the common, blunt attacks without any model."""

    def scan(self, text: str) -> ScanResult:
        for rx, why in _COMPILED:
            if rx.search(text):
                return ScanResult(True, 1.0, why)
        return ScanResult(False)


class LLMGuardInjectionScanner:
    """ProtectAI deberta prompt-injection classifier via LLM Guard (downloads on first use)."""

    def __init__(self, threshold: float = 0.9):
        self.threshold = threshold
        self._scanner = None

    def _load(self):
        if self._scanner is None:
            from llm_guard.input_scanners import PromptInjection
            from llm_guard.input_scanners.prompt_injection import MatchType

            self._scanner = PromptInjection(threshold=self.threshold, match_type=MatchType.FULL)
        return self._scanner

    def scan(self, text: str) -> ScanResult:
        _, is_valid, risk = self._load().scan(text)
        return ScanResult(not is_valid, float(risk), "llm-guard classifier" if not is_valid else "")


class CompositeInjectionScanner:
    """Runs scanners in order (cheap first) and stops at the first that flags."""

    def __init__(self, scanners: list[InjectionScanner]):
        self.scanners = scanners

    def scan(self, text: str) -> ScanResult:
        last = ScanResult(False)
        for s in self.scanners:
            last = s.scan(text)
            if last.flagged:
                return last
        return last
