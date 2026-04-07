"""DuckDB database initialization from schema.yml."""

from pathlib import Path

import duckdb
import yaml

SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schema.yml"


def _load_schema(schema_path: Path = SCHEMA_PATH) -> dict:
    """Load and return the parsed schema.yml."""
    with open(schema_path) as f:
        return yaml.safe_load(f)


def _generate_ddl(schema: dict) -> list[str]:
    """Convert schema dict into a list of CREATE TABLE + CREATE SEQUENCE statements."""
    statements: list[str] = []
    for table_name, table_def in schema["tables"].items():
        # Create sequence for auto-increment
        seq_name = f"{table_name}_seq"
        statements.append(f"CREATE SEQUENCE IF NOT EXISTS {seq_name} START 1;")

        cols = []
        for col_name, col_type in table_def["columns"].items():
            cols.append(f"    {col_name} {col_type}")
        cols_sql = ",\n".join(cols)
        statements.append(f"CREATE TABLE IF NOT EXISTS {table_name} (\n{cols_sql}\n);")
    return statements


def _migrate_missing_columns(conn: duckdb.DuckDBPyConnection, schema: dict) -> None:
    """Add any columns defined in schema.yml that are missing from existing tables.

    Idempotent: no-op on a fresh DB, adds missing columns on an older one.
    Skips PRIMARY KEY columns (can't be added after table creation).
    """
    for table_name, table_def in schema["tables"].items():
        existing_cols = {
            r[0]
            for r in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'main' AND table_name = ?",
                [table_name],
            ).fetchall()
        }
        if not existing_cols:
            continue  # table was just created, all columns present
        for col_name, col_type in table_def["columns"].items():
            if col_name in existing_cols:
                continue
            if "PRIMARY KEY" in col_type.upper():
                continue
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}")


def init_db(db_path: str, schema_path: Path = SCHEMA_PATH) -> duckdb.DuckDBPyConnection:
    """Initialize DuckDB: create all tables from schema.yml. Returns connection."""
    conn = duckdb.connect(db_path)
    schema = _load_schema(schema_path)
    for stmt in _generate_ddl(schema):
        conn.execute(stmt)
    _migrate_missing_columns(conn, schema)
    return conn


def get_connection(db_path: str) -> duckdb.DuckDBPyConnection:
    """Get a DuckDB connection to an existing database."""
    return duckdb.connect(db_path)
