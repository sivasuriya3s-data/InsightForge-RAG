"""Load CSV files into Postgres tables (schema csv_data) so the SQL tool can query them."""

import csv
import re
from pathlib import Path
from typing import Protocol

import psycopg
from psycopg import sql

from backend.tools.sql_tool import CSV_SCHEMA


class TableStore(Protocol):
    def load_csv(self, path: Path, doc_id: str, filename: str) -> str: ...


def sanitize_identifier(name: str, fallback: str = "col") -> str:
    s = re.sub(r"\W+", "_", name.strip().lower()).strip("_") or fallback
    return f"_{s}" if s[0].isdigit() else s


def unique_columns(header: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for i, h in enumerate(header):
        base = sanitize_identifier(h, f"col{i + 1}")
        n = seen.get(base, 0)
        seen[base] = n + 1
        out.append(base if n == 0 else f"{base}_{n + 1}")
    return out


def _is_int(v: str) -> bool:
    try:
        int(v)
        return True
    except ValueError:
        return False


def _is_float(v: str) -> bool:
    try:
        float(v)
        return True
    except ValueError:
        return False


def infer_types(rows: list[list[str]], n_cols: int) -> list[str]:
    types = []
    for c in range(n_cols):
        vals = [r[c].strip() for r in rows if c < len(r) and r[c].strip() != ""]
        if vals and all(_is_int(v) for v in vals):
            types.append("BIGINT")
        elif vals and all(_is_float(v) for v in vals):
            types.append("DOUBLE PRECISION")
        else:
            types.append("TEXT")
    return types


def table_name_for(filename: str, doc_id: str) -> str:
    stem = sanitize_identifier(Path(filename).stem, "table")[:40]
    return f"{stem}_{doc_id.replace('-', '')[:8]}"


def _convert(value: str, pgtype: str):
    v = value.strip()
    if v == "":
        return None
    if pgtype == "BIGINT":
        return int(v)
    if pgtype == "DOUBLE PRECISION":
        return float(v)
    return value


class PostgresTableStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def load_csv(self, path: Path, doc_id: str, filename: str) -> str:
        with path.open(newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        if not rows:
            raise ValueError("CSV is empty")
        header, body = rows[0], rows[1:]
        cols = unique_columns(header)
        types = infer_types(body, len(cols))
        table = table_name_for(filename, doc_id)
        ident = sql.Identifier(CSV_SCHEMA, table)
        with psycopg.connect(self.dsn) as conn:
            conn.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(CSV_SCHEMA))
            )
            conn.execute(
                sql.SQL("CREATE TABLE {} ({})").format(
                    ident,
                    sql.SQL(", ").join(
                        sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL(t))
                        for c, t in zip(cols, types, strict=True)
                    ),
                )
            )
            data = [
                [_convert(r[i] if i < len(r) else "", types[i]) for i in range(len(cols))]
                for r in body
            ]
            if data:
                with conn.cursor() as cur:
                    cur.executemany(
                        sql.SQL("INSERT INTO {} VALUES ({})").format(
                            ident, sql.SQL(", ").join(sql.Placeholder() for _ in cols)
                        ),
                        data,
                    )
        return table
