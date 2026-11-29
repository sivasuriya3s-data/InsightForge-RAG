import os
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver

from backend.agents.graph import build_graph
from backend.ingestion.csv_loader import (
    PostgresTableStore,
    infer_types,
    sanitize_identifier,
    table_name_for,
    unique_columns,
)
from backend.tools.sql_tool import (
    PostgresSQLExecutor,
    SQLAnalyst,
    SQLValidationError,
    validate_sql,
)
from tests.fakes import ScriptedLLM
from tests.test_agents import CRITIC, GRADER, ROUTER, WRITER, make_deps

TABLES = {"sales_ab12": {"region", "revenue"}}
ALLOWED = set(TABLES)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT region, SUM(revenue) FROM sales_ab12 GROUP BY region",
        "SELECT * FROM csv_data.sales_ab12 WHERE revenue > 10 ORDER BY revenue DESC LIMIT 5",
        "WITH t AS (SELECT * FROM sales_ab12) SELECT COUNT(*) FROM t",
        "SELECT region FROM sales_ab12 UNION SELECT region FROM sales_ab12",
        "SELECT region FROM sales_ab12;",
    ],
)
def test_validate_accepts_safe_selects(sql) -> None:
    assert validate_sql(sql, ALLOWED).upper().startswith(("SELECT", "WITH"))


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE sales_ab12",
        "DELETE FROM sales_ab12",
        "UPDATE sales_ab12 SET revenue = 0",
        "INSERT INTO sales_ab12 VALUES ('x', 1)",
        "SELECT 1; DROP TABLE sales_ab12",
        "SELECT * FROM other_table",
        "SELECT * FROM pg_catalog.pg_user",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM public.sales_ab12",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT pg_sleep(100)",
        "SELECT * INTO newtbl FROM sales_ab12",
        "SELECT * FROM sales_ab12 FOR UPDATE",
        "COPY sales_ab12 TO '/tmp/x'",
        "SET ROLE postgres",
        "CREATE TABLE x (a int)",
        "",
        "not sql at all ((",
    ],
)
def test_validate_rejects_dangerous(sql) -> None:
    with pytest.raises(SQLValidationError):
        validate_sql(sql, ALLOWED)


def test_csv_helpers() -> None:
    assert sanitize_identifier("Total Revenue ($)") == "total_revenue"
    assert sanitize_identifier("2024") == "_2024"
    assert unique_columns(["a", "A", "b", ""]) == ["a", "a_2", "b", "col4"]
    assert infer_types([["1", "1.5", "x", ""], ["2", "2", "y", ""]], 4) == [
        "BIGINT", "DOUBLE PRECISION", "TEXT", "TEXT"]
    assert table_name_for("My Sales.csv", "abcd1234-0000").startswith("my_sales_abcd1234")


class FakeExecutor:
    def __init__(self, tables, fail_first: bool = False):
        self.tables = tables
        self.fail_first = fail_first
        self.ran: list[tuple[str, int]] = []

    def list_tables(self):
        return self.tables

    def run(self, sql: str, limit: int):
        import psycopg

        self.ran.append((sql, limit))
        if self.fail_first and len(self.ran) == 1:
            raise psycopg.errors.UndefinedColumn("column nope does not exist")
        return ["region", "total"], [("EU", 100), ("US", 250)]


def test_analyst_runs_validated_sql_with_row_limit() -> None:
    ex = FakeExecutor({"sales_ab12": ["region", "revenue"]})
    llm = ScriptedLLM({"PostgreSQL analyst": "```sql\nSELECT region, SUM(revenue) AS total "
                       "FROM sales_ab12 GROUP BY region\n```"})
    out = SQLAnalyst(ex, llm, row_limit=50).analyze("revenue by region?")
    assert out.ok and ex.ran[0][1] == 50
    assert "sales_ab12" in llm.calls[0][0]  # schema is given to the model
    chunk = SQLAnalyst(ex, llm).as_chunk(out)
    assert chunk.kind == "sql" and "| EU | 100 |" in chunk.text


def test_analyst_repairs_after_db_error() -> None:
    ex = FakeExecutor({"sales_ab12": ["region", "revenue"]}, fail_first=True)
    llm = ScriptedLLM({"PostgreSQL analyst": "SELECT region FROM sales_ab12"})
    out = SQLAnalyst(ex, llm).analyze("q")
    assert out.ok and len(llm.calls) == 2 and "failed with" in llm.calls[1][1]


def test_analyst_refuses_malicious_generated_sql() -> None:
    ex = FakeExecutor({"sales_ab12": ["region"]})
    llm = ScriptedLLM({"PostgreSQL analyst": "DROP TABLE sales_ab12"})
    out = SQLAnalyst(ex, llm).analyze("q")
    assert not out.ok and ex.ran == []


def test_analyst_no_tables() -> None:
    out = SQLAnalyst(FakeExecutor({}), ScriptedLLM({})).analyze("q")
    assert not out.ok and "No CSV tables" in out.error


def test_graph_sql_route_uses_sql_result() -> None:
    ex = FakeExecutor({"sales_ab12": ["region", "revenue"]})
    llm = ScriptedLLM({
        ROUTER: "sql", "PostgreSQL analyst": "SELECT region FROM sales_ab12",
        WRITER: "US had 250 [1].", CRITIC: '{"supported": true}',
    })
    deps = make_deps(llm)
    deps.sql = SQLAnalyst(ex, llm)
    out = build_graph(deps, MemorySaver()).invoke(
        {"question": "revenue by region"}, {"configurable": {"thread_id": "s"}}
    )
    assert out["citations"][0]["filename"] == "SQL analysis"
    assert not any(GRADER in s for s, _ in llm.calls)  # skipped document retrieval


def test_graph_sql_failure_falls_back_to_documents() -> None:
    ex = FakeExecutor({})
    llm = ScriptedLLM({
        ROUTER: "sql", "Rewrite the question": "[]", GRADER: '{"relevant": true}',
        WRITER: "From docs [1].", CRITIC: '{"supported": true}',
    })
    deps = make_deps(llm)
    deps.sql = SQLAnalyst(ex, llm)
    out = build_graph(deps, MemorySaver()).invoke(
        {"question": "q"}, {"configurable": {"thread_id": "s2"}}
    )
    assert out["citations"][0]["filename"] == "report.pdf"


# ---- real Postgres (run with TEST_POSTGRES_DSN=postgresql://user:pw@host:port/db) ----
pg = pytest.mark.skipif(not os.getenv("TEST_POSTGRES_DSN"), reason="TEST_POSTGRES_DSN not set")


@pg
def test_real_postgres_load_and_query(tmp_path: Path) -> None:
    dsn = os.environ["TEST_POSTGRES_DSN"]
    csv_path = tmp_path / "Sales Data.csv"
    csv_path.write_text("Region,Revenue\nEU,100\nUS,250\nEU,50\n", encoding="utf-8")
    import uuid

    table = PostgresTableStore(dsn).load_csv(csv_path, str(uuid.uuid4()), "Sales Data.csv")
    ex = PostgresSQLExecutor(dsn, timeout_ms=3000)
    assert ex.list_tables()[table] == ["region", "revenue"]
    safe = validate_sql(f"SELECT region, SUM(revenue) AS t FROM {table} GROUP BY region "
                        "ORDER BY region", {table})
    cols, rows = ex.run(safe, 100)
    assert cols == ["region", "t"] and rows == [("EU", 150), ("US", 250)]
    assert len(ex.run(f"SELECT * FROM {table}", 2)[1]) == 2  # row limit enforced


@pg
def test_real_postgres_blocks_writes_at_connection_level() -> None:
    import psycopg

    ex = PostgresSQLExecutor(os.environ["TEST_POSTGRES_DSN"])
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        ex._connect().execute("CREATE TABLE zz (a int)")


@pg
def test_real_postgres_documents_repository() -> None:
    import psycopg

    from backend.ingestion.repository import PostgresDocumentRepository

    dsn = os.environ["TEST_POSTGRES_DSN"]
    repo = PostgresDocumentRepository(dsn)
    import uuid

    doc_id = str(uuid.uuid4())
    repo.add(doc_id, "a.csv", 3, "a_table")
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT filename, n_chunks, table_name FROM documents WHERE id = %s",
            (doc_id,),
        ).fetchone()
    assert row == ("a.csv", 3, "a_table")
