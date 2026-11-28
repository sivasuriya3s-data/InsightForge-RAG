"""PII masking with Microsoft Presidio (local, no external calls)."""

from dataclasses import dataclass, field
from typing import Protocol

# Structured identifiers only by default. PERSON/LOCATION are excluded because names are often
# the *content* users ask about; add them via the `pii_entities` setting if you need them.
DEFAULT_ENTITIES = (
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD",
    "US_SSN",
    "IP_ADDRESS",
    "IBAN_CODE",
    "US_PASSPORT",
    "CRYPTO",
)


@dataclass
class MaskResult:
    text: str
    entities: list[str] = field(default_factory=list)  # entity types that were masked

    @property
    def changed(self) -> bool:
        return bool(self.entities)


class PIIMasker(Protocol):
    def mask(self, text: str) -> MaskResult: ...


class NoopMasker:
    def mask(self, text: str) -> MaskResult:
        return MaskResult(text)


class PresidioMasker:
    def __init__(
        self,
        entities: tuple[str, ...] = DEFAULT_ENTITIES,
        spacy_model: str = "en_core_web_sm",
        threshold: float = 0.4,
    ):
        self.entities = list(entities)
        self.spacy_model = spacy_model
        self.threshold = threshold
        self._analyzer = None
        self._anonymizer = None

    def _load(self):
        if self._analyzer is None:
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import NlpEngineProvider
            from presidio_anonymizer import AnonymizerEngine

            nlp = NlpEngineProvider(
                nlp_configuration={
                    "nlp_engine_name": "spacy",
                    "models": [{"lang_code": "en", "model_name": self.spacy_model}],
                }
            ).create_engine()
            self._analyzer = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
            self._anonymizer = AnonymizerEngine()
        return self._analyzer, self._anonymizer

    def mask(self, text: str) -> MaskResult:
        if not text.strip():
            return MaskResult(text)
        analyzer, anonymizer = self._load()
        results = analyzer.analyze(
            text=text, language="en", entities=self.entities, score_threshold=self.threshold
        )
        if not results:
            return MaskResult(text)
        out = anonymizer.anonymize(text=text, analyzer_results=results)
        return MaskResult(out.text, sorted({r.entity_type for r in results}))
