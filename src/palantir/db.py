"""DuckDB connection + schema management."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import duckdb

from .config import DEFAULT_DB


def _sql_text(name: str) -> str:
    # Look first in the installed package data, then fall back to repo-relative.
    candidates = [
        Path(__file__).parent / "_sql" / name,
        Path(__file__).parent.parent.parent / "sql" / name,
    ]
    for p in candidates:
        if p.exists():
            return p.read_text()
    raise FileNotFoundError(f"SQL file not found: {name}")


def connect(db_path: Path | str | None = None) -> duckdb.DuckDBPyConnection:
    path = Path(db_path) if db_path else DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))


def init_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(_sql_text("schema.sql"))
    con.execute(_sql_text("views.sql"))


def last_synced_epoch(con: duckdb.DuckDBPyConnection) -> int | None:
    row = con.execute(
        "SELECT epoch(MAX(start_date)) FROM activities"
    ).fetchone()
    if row and row[0] is not None:
        return int(row[0])
    return None
