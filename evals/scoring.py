"""RAGAS scoring (faithfulness, answer relevancy, context precision, context recall)."""

import math
from dataclasses import dataclass

from evals.golden import GoldenItem
from evals.runners import RunRecord

METRICS = (
    "faithfulness",
    "answer_relevancy",
    "llm_context_precision_with_reference",
    "context_recall",
)
LABELS = {
    "faithfulness": "Faithfulness",
    "answer_relevancy": "Answer relevancy",
    "llm_context_precision_with_reference": "Context precision",
    "context_recall": "Context recall",
}
NAN = float("nan")


@dataclass
class MetricSummary:
    mean: float
    n_valid: int
    n_total: int


def build_samples(items: list[GoldenItem], records: list[RunRecord]) -> list[dict]:
    by_id = {i.id: i for i in items}
    return [
        {
            "user_input": r.question,
            "retrieved_contexts": r.contexts,
            "response": r.answer,
            "reference": by_id[r.item_id].reference_answer,
        }
        for r in records
    ]


def score_records(
    items: list[GoldenItem], records: list[RunRecord], llm, embeddings
) -> list[dict[str, float]]:
    """One {metric: score} dict per record (NaN when the run or the judge failed)."""
    from ragas import EvaluationDataset, evaluate
    from ragas.dataset_schema import SingleTurnSample
    from ragas.metrics import (
        Faithfulness,
        LLMContextPrecisionWithReference,
        LLMContextRecall,
        ResponseRelevancy,
    )

    scores: list[dict[str, float]] = [{m: NAN for m in METRICS} for _ in records]
    ok_idx = [i for i, r in enumerate(records) if r.ok]
    if not ok_idx:
        return scores
    samples = build_samples(items, [records[i] for i in ok_idx])
    result = evaluate(
        EvaluationDataset(samples=[SingleTurnSample(**s) for s in samples]),
        metrics=[Faithfulness(), ResponseRelevancy(), LLMContextPrecisionWithReference(),
                 LLMContextRecall()],
        llm=llm,
        embeddings=embeddings,
        raise_exceptions=False,
        show_progress=True,
    )
    for i, row in zip(ok_idx, result.scores, strict=True):
        for m in METRICS:
            v = row.get(m)
            scores[i][m] = float(v) if v is not None else NAN
    return scores


def aggregate(scores: list[dict[str, float]]) -> dict[str, MetricSummary]:
    out = {}
    for m in METRICS:
        vals = [s[m] for s in scores if not math.isnan(s.get(m, NAN))]
        out[m] = MetricSummary(sum(vals) / len(vals) if vals else NAN, len(vals), len(scores))
    return out
