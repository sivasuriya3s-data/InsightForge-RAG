import json
import math
from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import MemorySaver

from backend.agents.graph import build_graph
from evals.draft_golden import draft_dataset
from evals.golden import GoldenItem, load_golden, save_golden
from evals.langfuse_push import ensure_dataset, push_run
from evals.report import render_results_md
from evals.runners import RunRecord, run_agentic, run_naive
from evals.scoring import LABELS, METRICS, MetricSummary, aggregate, score_records
from tests.fakes import ScriptedLLM
from tests.test_agents import CRITIC, GRADER, MULTI, ROUTER, WRITER, FakeRetriever, chunk, make_deps

ITEMS = [
    GoldenItem(id="a", question="How much did revenue grow?", reference_answer="12%"),
    GoldenItem(id="b", question="Who is the CEO of Acme?", reference_answer="Jane"),
]


def test_golden_roundtrip_and_validation(tmp_path) -> None:
    p = tmp_path / "g.json"
    save_golden(ITEMS, p)
    assert [i.id for i in load_golden(p)] == ["a", "b"]
    p.write_text(json.dumps([ITEMS[0].model_dump(), ITEMS[0].model_dump()]))
    with pytest.raises(ValueError, match="duplicate"):
        load_golden(p)
    p.write_text(json.dumps([{"id": "x", "question": "hi", "reference_answer": "y"}]))
    with pytest.raises(ValueError):  # question too short
        load_golden(p)


def test_committed_golden_dataset_is_valid() -> None:
    from pathlib import Path

    load_golden(Path("evals/golden_dataset.json"))  # must parse (may be empty until reviewed)


# ---- drafting ----
def payloads(n: int, words: int = 60) -> list[dict]:
    return [
        {"text": " ".join(f"w{i}x{j}" for j in range(words)), "filename": "r.pdf",
         "doc_id": "d1", "chunk_index": i, "kind": "text"}
        for i in range(n)
    ]


def test_draft_dataset_single_and_multi_hop() -> None:
    n_calls = {"c": 0}

    def qa(system, user):
        n_calls["c"] += 1
        return json.dumps({"question": f"Question number {n_calls['c']}?", "answer": "ans"})

    llm = ScriptedLLM({"From the passage": qa, "From the two passages": qa})
    items = draft_dataset(payloads(12), llm, n=8, multi_fraction=0.25)
    assert len(items) == 8
    assert sum(i.category == "multi_hop" for i in items) == 2
    assert all(len(i.reference_contexts) == (2 if i.category == "multi_hop" else 1) for i in items)
    assert len({i.id for i in items}) == 8


def test_draft_skips_short_chunks_and_bad_llm_output() -> None:
    short = payloads(3, words=5)
    assert draft_dataset(short, ScriptedLLM({"From the": "{}"}), n=3) == []
    llm = ScriptedLLM({"From the passage": "not json", "From the two passages": "not json"})
    bad = draft_dataset(payloads(3), llm, n=3)
    assert llm.calls  # the LLM really was asked; its output was just unusable
    assert bad == []


# ---- runners ----
def test_run_naive_collects_answer_contexts_and_isolates_errors() -> None:
    llm = ScriptedLLM({"numbered context": "ans"})
    r = FakeRetriever(default=[chunk(0), chunk(1)])
    recs = run_naive(ITEMS, r, llm, k=2)
    assert [x.answer for x in recs] == ["ans", "ans"] and len(recs[0].contexts) == 2

    class Boom:
        def search(self, *a, **k):
            raise RuntimeError("qdrant down")

    bad = run_naive(ITEMS, Boom(), llm)
    assert all(not x.ok and "qdrant down" in x.error for x in bad)


def test_run_agentic_uses_graph_state() -> None:
    llm = ScriptedLLM({ROUTER: "simple_qa", MULTI: "[]", GRADER: '{"relevant": true}',
                       WRITER: "Grew 12% [1].", CRITIC: '{"supported": true}'})
    graph = build_graph(make_deps(llm), MemorySaver())
    recs = run_agentic(ITEMS, graph)
    assert all(r.ok and r.answer == "Grew 12% [1]." for r in recs)
    assert recs[0].contexts == [chunk(0).text]


# ---- scoring (ragas.evaluate stubbed; real judge needs an LLM) ----
def test_score_records_aligns_scores_and_marks_failed_runs_nan(monkeypatch) -> None:
    pytest.importorskip("ragas")
    recs = [
        RunRecord("a", ITEMS[0].question, "answer", ["ctx"]),
        RunRecord("b", ITEMS[1].question, "", [], error="boom"),
    ]
    captured = {}

    def fake_evaluate(dataset, metrics, llm, embeddings, **kw):
        captured["n"] = len(dataset.samples)
        captured["names"] = [m.name for m in metrics]
        return SimpleNamespace(scores=[{m: 0.5 for m in METRICS}])

    monkeypatch.setattr("ragas.evaluate", fake_evaluate)
    scores = score_records(ITEMS, recs, llm=None, embeddings=None)
    assert captured["n"] == 1  # the failed run was not sent to the judge
    assert set(captured["names"]) == set(METRICS)
    assert scores[0]["faithfulness"] == 0.5 and math.isnan(scores[1]["faithfulness"])


def test_aggregate_ignores_nan() -> None:
    nan = float("nan")
    agg = aggregate([{m: 1.0 for m in METRICS}, {m: nan for m in METRICS},
                     {m: 0.0 for m in METRICS}])
    s = agg["faithfulness"]
    assert (s.mean, s.n_valid, s.n_total) == (0.5, 2, 3)
    assert math.isnan(aggregate([{m: nan for m in METRICS}])["faithfulness"].mean)


def test_render_results_md_has_table_and_deltas() -> None:
    n = {m: MetricSummary(0.60, 10, 10) for m in METRICS}
    a = {m: MetricSummary(0.75, 9, 10) for m in METRICS}
    recs = [RunRecord("a", "q", "x", latency_s=2.0), RunRecord("b", "q", "", latency_s=4.0)]
    md = render_results_md(n, a, recs, recs, {"Generator LLM": "qwen3:4b"})
    assert "| Faithfulness | 0.600 | 0.750 | +0.150 |" in md
    assert "qwen3:4b" in md and "9/10" in md and "Failed/empty answers | 1 | 1" in md
    nan = {m: MetricSummary(float("nan"), 0, 10) for m in METRICS}
    assert "n/a" in render_results_md(nan, a, recs, recs, {})


# ---- Langfuse push (fake client) ----
class FakeLangfuse:
    def __init__(self, dataset_exists=False):
        self.exists = dataset_exists
        self.created_items, self.created = [], []
        self.experiment = None
        self.flushed = False

    def get_dataset(self, name):
        if not self.exists:
            raise LookupError(name)
        return SimpleNamespace(
            items=[SimpleNamespace(id=i.id, input={"question": i.question}) for i in ITEMS]
        )

    def create_dataset(self, **kw):
        self.created.append(kw)
        self.exists = True

    def create_dataset_item(self, **kw):
        self.created_items.append(kw)

    def run_experiment(self, **kw):
        self.experiment = kw

    def flush(self):
        self.flushed = True


def test_ensure_dataset_creates_dataset_and_items() -> None:
    c = FakeLangfuse()
    ensure_dataset(c, "ds", ITEMS)
    assert c.created[0]["name"] == "ds"
    assert [i["id"] for i in c.created_items] == ["a", "b"]
    assert c.created_items[0]["expected_output"] == {"answer": "12%"}


def test_push_run_precomputed_outputs_and_scores_skip_nan() -> None:
    c = FakeLangfuse(dataset_exists=True)
    recs = [RunRecord("a", ITEMS[0].question, "ans A"), RunRecord("b", ITEMS[1].question, "ans B")]
    nan = float("nan")
    scores = [{m: 0.9 for m in METRICS}, {**{m: 0.4 for m in METRICS}, "context_recall": nan}]
    run = push_run(c, "ds", "agentic", recs, scores, LABELS)
    assert run.startswith("agentic-") and c.flushed
    exp = c.experiment
    item_b = exp["data"][1]
    assert exp["task"](item=item_b) == "ans B"
    evals_b = exp["evaluators"][0](input=item_b.input, output="ans B")
    assert {e.name for e in evals_b} == {LABELS[m] for m in METRICS if m != "context_recall"}
    assert len(exp["evaluators"][0](input=exp["data"][0].input, output="x")) == 4
