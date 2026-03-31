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
        statements.append(
            f"CREATE TABLE IF NOT EXISTS {table_name} (\n{cols_sql}\n);"
        )
    return statements


def init_db(db_path: str, schema_path: Path = SCHEMA_PATH) -> duckdb.DuckDBPyConnection:
    """Initialize DuckDB: create all tables from schema.yml. Returns connection."""
    conn = duckdb.connect(db_path)
    schema = _load_schema(schema_path)
    for stmt in _generate_ddl(schema):
        conn.execute(stmt)
    return conn


def get_connection(db_path: str) -> duckdb.DuckDBPyConnection:
    """Get a DuckDB connection to an existing database."""
    return duckdb.connect(db_path)
