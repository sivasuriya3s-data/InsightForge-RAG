"""Guardrails facade used by the API: query checks and ingestion sanitising."""

from dataclasses import dataclass

from backend.guardrails.injection import InjectionScanner
from backend.guardrails.pii import PIIMasker
from backend.ingestion.models import Chunk
from backend.observability.metrics import GUARD_EVENTS


class PromptInjectionDetected(ValueError):
    def __init__(self, reason: str):
        super().__init__(f"Prompt injection detected ({reason})")
        self.reason = reason


@dataclass
class GuardedQuery:
    text: str  # PII-masked
    pii_entities: list[str]


@dataclass
class SanitizeReport:
    chunks: list[Chunk]
    dropped: int = 0  # chunks removed because they looked like prompt injection
    masked: int = 0  # chunks in which PII was masked


class Guardrails:
    def __init__(self, masker: PIIMasker, scanner: InjectionScanner):
        self.masker = masker
        self.scanner = scanner

    def check_query(self, question: str) -> GuardedQuery:
        scan = self.scanner.scan(question)
        if scan.flagged:
            GUARD_EVENTS.labels("query_injection_blocked").inc()
            raise PromptInjectionDetected(scan.reason)
        masked = self.masker.mask(question)
        return GuardedQuery(masked.text, masked.entities)

    def sanitize_chunks(self, chunks: list[Chunk]) -> SanitizeReport:
        """Drop injection-bearing chunks (poisoned documents) and mask PII in the rest."""
        kept: list[Chunk] = []
        dropped = masked = 0
        for c in chunks:
            if self.scanner.scan(c.text).flagged:
                dropped += 1
                GUARD_EVENTS.labels("chunk_injection_dropped").inc()
                continue
            m = self.masker.mask(c.text)
            if m.changed:
                masked += 1
                GUARD_EVENTS.labels("chunk_pii_masked").inc()
            kept.append(
                Chunk(m.text, len(kept), c.page_start, c.page_end, c.section, c.kind)
            )
        return SanitizeReport(kept, dropped, masked)
