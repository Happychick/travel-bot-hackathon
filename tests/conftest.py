"""Shared test fixtures."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from andrew_bot.storage.database import init_db

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema.yml"


@pytest.fixture
def db():
    """In-memory DuckDB with all tables created."""
    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    yield conn
    conn.close()


@pytest.fixture
def client():
    """FastAPI test client with in-memory database."""
    # Patch init_db to use in-memory DB and skip file creation
    with patch("andrew_bot.main.init_db") as mock_init, \
         patch("andrew_bot.main.Path"):
        mock_conn = init_db(":memory:", schema_path=SCHEMA_PATH)
        mock_init.return_value = mock_conn

        from andrew_bot.main import app
        with TestClient(app) as tc:
            yield tc
        mock_conn.close()
