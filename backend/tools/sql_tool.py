"""Read-only SQL analyst over CSV tables loaded into the `csv_data` Postgres schema.

Defence in depth: (1) sqlglot validation (single SELECT, allowed tables only, no dangerous
functions), (2) forced row limit, (3) read-only transaction + statement timeout + fixed
search_path at the connection level.
"""

import re
from dataclasses import dataclass
from typing import Protocol

import psycopg
import sqlglot
from psycopg import sql as pgsql
from sqlglot import exp

from backend.agents.llm import LLM
from backend.retrieval.models import RetrievedChunk

CSV_SCHEMA = "csv_data"
BLOCKED_FUNCTIONS = {
    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_sleep", "pg_terminate_backend",
    "pg_cancel_backend", "lo_import", "lo_export", "dblink", "current_setting", "set_config",
    "pg_reload_conf", "pg_stat_file",
}
_DISALLOWED_NODES = tuple(
    getattr(exp, n)
    for n in ("Insert", "Update", "Delete", "Drop", "Create", "Alter", "Command", "Merge",
              "Copy", "TruncateTable", "Grant", "Set", "Use", "Transaction", "Into")
    if hasattr(exp, n)
)


class SQLValidationError(ValueError):
    pass


def validate_sql(sql: str, allowed_tables: set[str]) -> str:
    """Return normalised SQL if it is a safe single read-only SELECT, else raise."""
    sql = sql.strip().rstrip(";")
    if not sql:
        raise SQLValidationError("Empty query")
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.SqlglotError as exc:
        raise SQLValidationError(f"Could not parse SQL: {exc}") from exc
    if len(statements) != 1:
        raise SQLValidationError("Exactly one statement is allowed")
    tree = statements[0]
    if not isinstance(tree, exp.Select | exp.Union | exp.Intersect | exp.Except):
        raise SQLValidationError("Only SELECT queries are allowed")
    if tree.find(exp.Lock) is not None:
        raise SQLValidationError("Row locking clauses are not allowed")

    ctes = {c.alias.lower() for c in tree.find_all(exp.CTE)}
    allowed = {t.lower() for t in allowed_tables}
    for node in tree.walk():
        if isinstance(node, _DISALLOWED_NODES):
            raise SQLValidationError(f"Disallowed construct: {type(node).__name__}")
        if isinstance(node, exp.Table):
            name = node.name.lower()
            if node.db and node.db.lower() != CSV_SCHEMA:
                raise SQLValidationError(f"Schema not allowed: {node.db}")
            if name not in ctes and name not in allowed:
                raise SQLValidationError(f"Unknown or disallowed table: {node.name}")
        if isinstance(node, exp.Func):
            fname = (node.name or type(node).__name__).lower()
            if fname in BLOCKED_FUNCTIONS or fname.startswith(("pg_", "lo_")):
                raise SQLValidationError(f"Function not allowed: {fname}")
    return tree.sql(dialect="postgres")


class SQLExecutor(Protocol):
    def list_tables(self) -> dict[str, list[str]]: ...

    def run(self, sql: str, limit: int) -> tuple[list[str], list[tuple]]: ...


class PostgresSQLExecutor:
    def __init__(self, dsn: str, timeout_ms: int = 5000):
        self.dsn = dsn
        self.timeout_ms = timeout_ms

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(
            self.dsn,
            options=(
                f"-c default_transaction_read_only=on -c statement_timeout={self.timeout_ms} "
                f"-c search_path={CSV_SCHEMA}"
            ),
        )

    def list_tables(self) -> dict[str, list[str]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = %s ORDER BY table_name, ordinal_position",
                (CSV_SCHEMA,),
            ).fetchall()
        tables: dict[str, list[str]] = {}
        for t, c in rows:
            tables.setdefault(t, []).append(c)
        return tables

    def run(self, sql: str, limit: int) -> tuple[list[str], list[tuple]]:
        query = pgsql.SQL("SELECT * FROM ({}) AS _q LIMIT {}").format(
            pgsql.SQL(sql), pgsql.Literal(limit)  # type: ignore[arg-type]
        )
        with self._connect() as conn:
            cur = conn.execute(query)
            cols = [d.name for d in cur.description or []]
            return cols, cur.fetchall()


@dataclass
class SQLOutcome:
    sql: str = ""
    columns: list[str] | None = None
    rows: list[tuple] | None = None
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and self.columns is not None


SQL_SYSTEM = """You are a PostgreSQL analyst. Write ONE read-only SELECT query that answers the
question using only these tables (schema csv_data):
{schema}
Rules: SELECT only; no semicolons; use exact column names; add ORDER BY/LIMIT when sensible.
Reply with ONLY the SQL, no explanation."""

_FENCE = re.compile(r"^```(?:sql)?\s*|\s*```$", re.IGNORECASE)


def _clean(sql: str) -> str:
    return _FENCE.sub("", sql.strip()).strip()


class SQLAnalyst:
    def __init__(self, executor: SQLExecutor, llm: LLM, row_limit: int = 100):
        self.executor = executor
        self.llm = llm
        self.row_limit = row_limit

    def _schema_text(self, tables: dict[str, list[str]]) -> str:
        return "\n".join(f"- {t}({', '.join(cols)})" for t, cols in tables.items())

    def analyze(self, question: str) -> SQLOutcome:
        tables = self.executor.list_tables()
        if not tables:
            return SQLOutcome(error="No CSV tables have been ingested")
        system = SQL_SYSTEM.format(schema=self._schema_text(tables))
        user = question
        outcome = SQLOutcome()
        for _attempt in range(2):  # initial try + one repair
            sql = _clean(self.llm.invoke(system, user, max_tokens=250))
            try:
                safe = validate_sql(sql, set(tables))
                cols, rows = self.executor.run(safe, self.row_limit)
                return SQLOutcome(sql=safe, columns=cols, rows=rows)
            except (SQLValidationError, psycopg.Error) as exc:
                outcome = SQLOutcome(sql=sql, error=str(exc))
                user = f"{question}\n\nYour previous query:\n{sql}\nfailed with: {exc}\nFix it."
        return outcome

    def as_chunk(self, outcome: SQLOutcome) -> RetrievedChunk:
        header = "| " + " | ".join(outcome.columns or []) + " |"
        sep = "| " + " | ".join("---" for _ in outcome.columns or []) + " |"
        body = ["| " + " | ".join("" if v is None else str(v) for v in r) + " |"
                for r in outcome.rows or []]
        table = "\n".join([header, sep, *body])
        text = f"SQL query:\n{outcome.sql}\n\nResult ({len(body)} rows):\n{table}"
        return RetrievedChunk(
            text=text, doc_id="sql", filename="SQL analysis", chunk_index=0, kind="sql"
        )
