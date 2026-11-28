# Evaluation results: naive RAG vs agentic RAG

**Not yet run.** There is no reviewed golden dataset yet, so no scores exist and none are claimed here.

To produce real numbers:

1. `docker compose up -d` and ingest your chosen documents (`POST /ingest`).
2. `uv run python -m evals.draft_golden --n 40` drafts candidate Q&A pairs into
   `evals/golden_dataset.draft.json`. **Review and correct every item**, then copy the approved
   ones into `evals/golden_dataset.json`.
3. `uv run python -m evals.run_ragas` runs both systems, scores them with RAGAS (faithfulness,
   answer relevancy, context precision, context recall), pushes the runs to the Langfuse dataset
   `insightforge-golden`, and overwrites this file with the comparison table.

Tip: use a stronger judge than the generator when you can (`--judge-model`); small local judges
give noisy RAGAS scores.
