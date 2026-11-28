"""Push evaluation runs and RAGAS scores to Langfuse datasets."""

from datetime import datetime

from evals.golden import GoldenItem
from evals.runners import RunRecord


def ensure_dataset(client, name: str, items: list[GoldenItem]) -> None:
    """Create the dataset and (idempotently, keyed by item id) its items."""
    try:
        client.get_dataset(name)
    except Exception:  # noqa: BLE001 - SDK raises when the dataset does not exist
        client.create_dataset(name=name, description="InsightForge golden Q&A set")
    for it in items:
        client.create_dataset_item(
            dataset_name=name,
            id=it.id,
            input={"question": it.question},
            expected_output={"answer": it.reference_answer},
            metadata={"category": it.category, "source": it.source},
        )


def push_run(
    client,
    dataset_name: str,
    system: str,
    records: list[RunRecord],
    scores: list[dict[str, float]],
    metric_labels: dict[str, str],
) -> str:
    """Create a dataset run for `system` whose outputs and scores are the precomputed ones."""
    from langfuse import Evaluation

    by_q = {r.question: (r, s) for r, s in zip(records, scores, strict=True)}
    dataset = client.get_dataset(dataset_name)
    run_name = f"{system}-{datetime.now():%Y%m%d-%H%M%S}"

    def task(*, item, **kwargs):
        return by_q[item.input["question"]][0].answer

    def evaluator(*, input, output, expected_output=None, metadata=None, **kwargs):  # noqa: A002
        _, sc = by_q[input["question"]]
        return [
            Evaluation(name=name, value=sc[m])
            for m, name in metric_labels.items()
            if sc[m] == sc[m]  # skip NaN
        ]

    relevant = [i for i in dataset.items if i.input["question"] in by_q]
    client.run_experiment(
        name=dataset_name, run_name=run_name, data=relevant, task=task, evaluators=[evaluator]
    )
    client.flush()
    return run_name
