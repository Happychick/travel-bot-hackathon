---
phase: 1
plan: 2
name: "DuckDB Storage Layer"
wave: 1
depends_on: []
files_modified:
  - schema.yml
  - src/andrew_bot/storage/__init__.py
  - src/andrew_bot/storage/database.py
  - src/andrew_bot/storage/models.py
  - src/andrew_bot/storage/queries.py
  - tests/test_storage.py
requirements: [INFRA-02]
autonomous: true
---

# Plan 1-2: DuckDB Storage Layer

## Objective
Deliver a DuckDB storage layer where `schema.yml` is the single source of truth for all table definitions. The `database.py` module reads YAML and generates DDL. Dataclass models and CRUD query functions provide a typed Python interface.

## must_haves
- [ ] `schema.yml` defines all 8 tables with columns, types, and constraints
- [ ] `database.py` reads `schema.yml` and creates all tables via generated DDL
- [ ] `models.py` has dataclasses for each table's row type
- [ ] `queries.py` has insert/select functions for `raw_messages` and `participants` (minimum)
- [ ] `uv run pytest tests/test_storage.py` exits 0

## Tasks

<task name="schema-yml">
<read_first>
- .planning/REQUIREMENTS.md (table names in INFRA-02)
- .planning/PROJECT.md (DuckDB + YAML schema decision)
</read_first>

<action>
Create `schema.yml` at project root:

```yaml
tables:
  raw_messages:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('raw_messages_seq')"
      twilio_message_sid: "VARCHAR NOT NULL"
      from_number: "VARCHAR NOT NULL"
      to_number: "VARCHAR NOT NULL"
      body: "VARCHAR"
      num_media: "INTEGER DEFAULT 0"
      received_at: "TIMESTAMP DEFAULT current_timestamp"
      processed: "BOOLEAN DEFAULT false"

  conversations:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('conversations_seq')"
      trip_name: "VARCHAR NOT NULL"
      phase: "VARCHAR DEFAULT 'idle'"
      created_at: "TIMESTAMP DEFAULT current_timestamp"
      updated_at: "TIMESTAMP DEFAULT current_timestamp"

  participants:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('participants_seq')"
      conversation_id: "INTEGER NOT NULL"
      whatsapp_number: "VARCHAR NOT NULL"
      display_name: "VARCHAR"
      learned_preferences_json: "VARCHAR DEFAULT '{}'"
      joined_at: "TIMESTAMP DEFAULT current_timestamp"

  survey_responses:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('survey_responses_seq')"
      conversation_id: "INTEGER NOT NULL"
      participant_id: "INTEGER NOT NULL"
      budget_min: "DOUBLE"
      budget_max: "DOUBLE"
      location_pref: "VARCHAR"
      activity_level: "VARCHAR"
      available_dates: "VARCHAR"
      dietary_needs: "VARCHAR"
      raw_json: "VARCHAR"
      submitted_at: "TIMESTAMP DEFAULT current_timestamp"

  trip_options:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('trip_options_seq')"
      conversation_id: "INTEGER NOT NULL"
      option_number: "INTEGER NOT NULL"
      title: "VARCHAR NOT NULL"
      description: "VARCHAR"
      airbnb_url: "VARCHAR"
      price_per_night: "DOUBLE"
      total_price: "DOUBLE"
      currency: "VARCHAR DEFAULT 'EUR'"
      created_at: "TIMESTAMP DEFAULT current_timestamp"

  votes:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('votes_seq')"
      conversation_id: "INTEGER NOT NULL"
      participant_id: "INTEGER NOT NULL"
      option_id: "INTEGER NOT NULL"
      voted_at: "TIMESTAMP DEFAULT current_timestamp"

  budget:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('budget_seq')"
      conversation_id: "INTEGER NOT NULL"
      total_budget: "DOUBLE NOT NULL"
      currency: "VARCHAR DEFAULT 'EUR'"
      updated_at: "TIMESTAMP DEFAULT current_timestamp"

  transactions:
    columns:
      id: "INTEGER PRIMARY KEY DEFAULT nextval('transactions_seq')"
      conversation_id: "INTEGER NOT NULL"
      participant_id: "INTEGER NOT NULL"
      amount: "DOUBLE NOT NULL"
      currency: "VARCHAR DEFAULT 'EUR'"
      description: "VARCHAR"
      category: "VARCHAR"
      paid_at: "TIMESTAMP DEFAULT current_timestamp"
```
</action>

<acceptance_criteria>
- 8 tables defined: raw_messages, conversations, participants, survey_responses, trip_options, votes, budget, transactions
- Each table has an `id` primary key column
- Timestamps default to `current_timestamp`
- Valid YAML parseable by `yaml.safe_load()`
</acceptance_criteria>

<verify>
python3 -c "import yaml; d=yaml.safe_load(open('/Users/christinastejskalova/Andrew-Travel-Bot/schema.yml')); assert len(d['tables']) == 8"
</verify>
</task>

<task name="storage-init">
<read_first>
- (none)
</read_first>

<action>
Create `src/andrew_bot/storage/__init__.py`:

```python
"""DuckDB storage layer — schema.yml is the single source of truth."""
```
</action>

<acceptance_criteria>
- File exists and package is importable
</acceptance_criteria>

<verify>
test -f /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/__init__.py
</verify>
</task>

<task name="database-py">
<read_first>
- schema.yml (just created)
</read_first>

<action>
Create `src/andrew_bot/storage/database.py`:

```python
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
```

Key details:
- `SCHEMA_PATH` resolves relative to the file location (3 parents up from `src/andrew_bot/storage/database.py` = project root).
- `_generate_ddl` creates both sequences (for auto-increment) and tables.
- `init_db` is idempotent — uses `IF NOT EXISTS` on all statements.
- Returns the connection so callers can use it immediately.
</action>

<acceptance_criteria>
- `init_db(":memory:")` creates all 8 tables without error
- `_generate_ddl` produces 16 statements (8 sequences + 8 tables)
- Uses `CREATE TABLE IF NOT EXISTS` for idempotency
- Uses `CREATE SEQUENCE IF NOT EXISTS` for auto-increment
</acceptance_criteria>

<verify>
grep -q "def init_db" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/database.py
grep -q "CREATE TABLE IF NOT EXISTS" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/database.py
grep -q "CREATE SEQUENCE IF NOT EXISTS" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/database.py
grep -q "yaml.safe_load" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/database.py
</verify>
</task>

<task name="models-py">
<read_first>
- schema.yml (column definitions)
</read_first>

<action>
Create `src/andrew_bot/storage/models.py`:

```python
"""Dataclass models corresponding to DuckDB tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawMessage:
    twilio_message_sid: str
    from_number: str
    to_number: str
    body: str | None = None
    num_media: int = 0
    received_at: datetime | None = None
    processed: bool = False
    id: int | None = None


@dataclass
class Conversation:
    trip_name: str
    phase: str = "idle"
    created_at: datetime | None = None
    updated_at: datetime | None = None
    id: int | None = None


@dataclass
class Participant:
    conversation_id: int
    whatsapp_number: str
    display_name: str | None = None
    learned_preferences_json: str = "{}"
    joined_at: datetime | None = None
    id: int | None = None


@dataclass
class SurveyResponse:
    conversation_id: int
    participant_id: int
    budget_min: float | None = None
    budget_max: float | None = None
    location_pref: str | None = None
    activity_level: str | None = None
    available_dates: str | None = None
    dietary_needs: str | None = None
    raw_json: str | None = None
    submitted_at: datetime | None = None
    id: int | None = None


@dataclass
class TripOption:
    conversation_id: int
    option_number: int
    title: str
    description: str | None = None
    airbnb_url: str | None = None
    price_per_night: float | None = None
    total_price: float | None = None
    currency: str = "EUR"
    created_at: datetime | None = None
    id: int | None = None


@dataclass
class Vote:
    conversation_id: int
    participant_id: int
    option_id: int
    voted_at: datetime | None = None
    id: int | None = None


@dataclass
class Budget:
    conversation_id: int
    total_budget: float
    currency: str = "EUR"
    updated_at: datetime | None = None
    id: int | None = None


@dataclass
class Transaction:
    conversation_id: int
    participant_id: int
    amount: float
    currency: str = "EUR"
    description: str | None = None
    category: str | None = None
    paid_at: datetime | None = None
    id: int | None = None
```

Notes:
- `id` is always optional (None before insert, assigned by sequence after).
- Timestamps are optional (defaults handled by DuckDB, not Python).
- Required fields come first in each dataclass, optional/defaulted fields after.
</action>

<acceptance_criteria>
- 8 dataclasses defined matching the 8 schema tables
- All field types match DuckDB column types (VARCHAR -> str, DOUBLE -> float, etc.)
- `id` fields are `int | None = None` on all models
</acceptance_criteria>

<verify>
grep -c "@dataclass" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/models.py | grep -q "8"
grep -q "class RawMessage" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/models.py
grep -q "class Transaction" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/models.py
</verify>
</task>

<task name="queries-py">
<read_first>
- src/andrew_bot/storage/models.py (dataclass definitions)
- src/andrew_bot/storage/database.py (connection handling)
</read_first>

<action>
Create `src/andrew_bot/storage/queries.py`:

```python
"""CRUD operations for DuckDB tables."""

from __future__ import annotations

import duckdb

from andrew_bot.storage.models import (
    Conversation,
    Participant,
    RawMessage,
    Vote,
)


# ── raw_messages ──────────────────────────────────────────────

def insert_raw_message(
    conn: duckdb.DuckDBPyConnection,
    msg: RawMessage,
) -> int:
    """Insert a raw inbound message. Returns the new row id."""
    result = conn.execute(
        """
        INSERT INTO raw_messages (twilio_message_sid, from_number, to_number, body, num_media)
        VALUES (?, ?, ?, ?, ?)
        RETURNING id
        """,
        [msg.twilio_message_sid, msg.from_number, msg.to_number, msg.body, msg.num_media],
    ).fetchone()
    return result[0]


def get_unprocessed_messages(
    conn: duckdb.DuckDBPyConnection,
) -> list[RawMessage]:
    """Return all messages not yet processed."""
    rows = conn.execute(
        "SELECT id, twilio_message_sid, from_number, to_number, body, num_media, received_at, processed "
        "FROM raw_messages WHERE processed = false ORDER BY received_at"
    ).fetchall()
    return [
        RawMessage(
            id=r[0], twilio_message_sid=r[1], from_number=r[2], to_number=r[3],
            body=r[4], num_media=r[5], received_at=r[6], processed=r[7],
        )
        for r in rows
    ]


def mark_message_processed(conn: duckdb.DuckDBPyConnection, message_id: int) -> None:
    """Mark a raw message as processed."""
    conn.execute("UPDATE raw_messages SET processed = true WHERE id = ?", [message_id])


# ── conversations ─────────────────────────────────────────────

def create_conversation(
    conn: duckdb.DuckDBPyConnection,
    trip_name: str,
) -> int:
    """Create a new conversation. Returns the new row id."""
    result = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES (?) RETURNING id",
        [trip_name],
    ).fetchone()
    return result[0]


def get_conversation(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> Conversation | None:
    """Fetch a conversation by id."""
    row = conn.execute(
        "SELECT id, trip_name, phase, created_at, updated_at FROM conversations WHERE id = ?",
        [conversation_id],
    ).fetchone()
    if row is None:
        return None
    return Conversation(
        id=row[0], trip_name=row[1], phase=row[2], created_at=row[3], updated_at=row[4],
    )


def update_conversation_phase(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    phase: str,
) -> None:
    """Update the phase of a conversation."""
    conn.execute(
        "UPDATE conversations SET phase = ?, updated_at = current_timestamp WHERE id = ?",
        [phase, conversation_id],
    )


# ── participants ──────────────────────────────────────────────

def add_participant(
    conn: duckdb.DuckDBPyConnection,
    participant: Participant,
) -> int:
    """Add a participant to a conversation. Returns the new row id."""
    result = conn.execute(
        """
        INSERT INTO participants (conversation_id, whatsapp_number, display_name)
        VALUES (?, ?, ?)
        RETURNING id
        """,
        [participant.conversation_id, participant.whatsapp_number, participant.display_name],
    ).fetchone()
    return result[0]


def get_participants(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> list[Participant]:
    """Get all participants for a conversation."""
    rows = conn.execute(
        "SELECT id, conversation_id, whatsapp_number, display_name, learned_preferences_json, joined_at "
        "FROM participants WHERE conversation_id = ? ORDER BY joined_at",
        [conversation_id],
    ).fetchall()
    return [
        Participant(
            id=r[0], conversation_id=r[1], whatsapp_number=r[2],
            display_name=r[3], learned_preferences_json=r[4], joined_at=r[5],
        )
        for r in rows
    ]


# ── votes ─────────────────────────────────────────────────────

def cast_vote(
    conn: duckdb.DuckDBPyConnection,
    vote: Vote,
) -> int:
    """Cast a vote. Returns the new row id."""
    result = conn.execute(
        "INSERT INTO votes (conversation_id, participant_id, option_id) VALUES (?, ?, ?) RETURNING id",
        [vote.conversation_id, vote.participant_id, vote.option_id],
    ).fetchone()
    return result[0]


def tally_votes(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> list[tuple[int, int]]:
    """Return (option_id, vote_count) pairs sorted by count descending."""
    rows = conn.execute(
        "SELECT option_id, COUNT(*) as cnt FROM votes "
        "WHERE conversation_id = ? GROUP BY option_id ORDER BY cnt DESC",
        [conversation_id],
    ).fetchall()
    return [(r[0], r[1]) for r in rows]
```

This covers the core tables needed for Phase 1 (raw_messages for webhook storage, conversations and participants for context, votes for later use). Additional query functions for survey_responses, trip_options, budget, and transactions will be added in Phase 3-4 plans when those features are implemented.
</action>

<acceptance_criteria>
- Functions exist for: insert_raw_message, get_unprocessed_messages, mark_message_processed, create_conversation, get_conversation, update_conversation_phase, add_participant, get_participants, cast_vote, tally_votes
- All functions take `conn` as first parameter
- Insert functions return the new row `id`
- Uses parameterized queries (no string interpolation)
</acceptance_criteria>

<verify>
grep -q "def insert_raw_message" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/queries.py
grep -q "def get_unprocessed_messages" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/queries.py
grep -q "def add_participant" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/queries.py
grep -q "def tally_votes" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/queries.py
grep -q "RETURNING id" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/storage/queries.py
</verify>
</task>

<task name="test-storage">
<read_first>
- src/andrew_bot/storage/database.py
- src/andrew_bot/storage/queries.py
- src/andrew_bot/storage/models.py
</read_first>

<action>
Create `tests/test_storage.py`:

```python
"""Tests for DuckDB storage layer."""

from pathlib import Path

import pytest

from andrew_bot.storage.database import init_db, _load_schema, _generate_ddl
from andrew_bot.storage.models import RawMessage, Participant, Vote
from andrew_bot.storage.queries import (
    insert_raw_message,
    get_unprocessed_messages,
    mark_message_processed,
    create_conversation,
    get_conversation,
    update_conversation_phase,
    add_participant,
    get_participants,
    cast_vote,
    tally_votes,
)

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema.yml"


@pytest.fixture
def db():
    """In-memory DuckDB with all tables created."""
    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    yield conn
    conn.close()


class TestSchemaLoading:
    def test_load_schema_has_8_tables(self):
        schema = _load_schema(SCHEMA_PATH)
        assert len(schema["tables"]) == 8

    def test_generate_ddl_produces_statements(self):
        schema = _load_schema(SCHEMA_PATH)
        stmts = _generate_ddl(schema)
        # 8 sequences + 8 tables = 16 statements
        assert len(stmts) == 16

    def test_all_tables_created(self, db):
        tables = db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
        table_names = {t[0] for t in tables}
        expected = {
            "raw_messages", "conversations", "participants",
            "survey_responses", "trip_options", "votes", "budget", "transactions",
        }
        assert expected == table_names


class TestRawMessages:
    def test_insert_and_retrieve(self, db):
        msg = RawMessage(
            twilio_message_sid="SM123",
            from_number="whatsapp:+1234567890",
            to_number="whatsapp:+14155238886",
            body="Hello Andrew!",
        )
        msg_id = insert_raw_message(db, msg)
        assert msg_id >= 1

        unprocessed = get_unprocessed_messages(db)
        assert len(unprocessed) == 1
        assert unprocessed[0].body == "Hello Andrew!"
        assert unprocessed[0].twilio_message_sid == "SM123"

    def test_mark_processed(self, db):
        msg = RawMessage(
            twilio_message_sid="SM456",
            from_number="whatsapp:+1111111111",
            to_number="whatsapp:+14155238886",
            body="Test",
        )
        msg_id = insert_raw_message(db, msg)
        mark_message_processed(db, msg_id)

        unprocessed = get_unprocessed_messages(db)
        assert len(unprocessed) == 0


class TestConversations:
    def test_create_and_get(self, db):
        conv_id = create_conversation(db, "Summer 2026 Trip")
        conv = get_conversation(db, conv_id)
        assert conv is not None
        assert conv.trip_name == "Summer 2026 Trip"
        assert conv.phase == "idle"

    def test_update_phase(self, db):
        conv_id = create_conversation(db, "Test Trip")
        update_conversation_phase(db, conv_id, "gathering")
        conv = get_conversation(db, conv_id)
        assert conv.phase == "gathering"

    def test_get_nonexistent_returns_none(self, db):
        assert get_conversation(db, 9999) is None


class TestParticipants:
    def test_add_and_list(self, db):
        conv_id = create_conversation(db, "Trip")
        p = Participant(conversation_id=conv_id, whatsapp_number="whatsapp:+1234567890", display_name="Alice")
        p_id = add_participant(db, p)
        assert p_id >= 1

        participants = get_participants(db, conv_id)
        assert len(participants) == 1
        assert participants[0].display_name == "Alice"


class TestVotes:
    def test_cast_and_tally(self, db):
        conv_id = create_conversation(db, "Trip")

        # Add two participants
        p1_id = add_participant(db, Participant(conversation_id=conv_id, whatsapp_number="+1", display_name="A"))
        p2_id = add_participant(db, Participant(conversation_id=conv_id, whatsapp_number="+2", display_name="B"))

        # Create trip options (insert directly for test)
        db.execute(
            "INSERT INTO trip_options (conversation_id, option_number, title) VALUES (?, 1, 'Option A')",
            [conv_id],
        )
        opt1_id = db.execute("SELECT currval('trip_options_seq')").fetchone()[0]

        db.execute(
            "INSERT INTO trip_options (conversation_id, option_number, title) VALUES (?, 2, 'Option B')",
            [conv_id],
        )
        opt2_id = db.execute("SELECT currval('trip_options_seq')").fetchone()[0]

        # Both vote for option 1
        cast_vote(db, Vote(conversation_id=conv_id, participant_id=p1_id, option_id=opt1_id))
        cast_vote(db, Vote(conversation_id=conv_id, participant_id=p2_id, option_id=opt1_id))

        tally = tally_votes(db, conv_id)
        assert tally[0] == (opt1_id, 2)
```
</action>

<acceptance_criteria>
- `uv run pytest tests/test_storage.py -v` exits 0
- Tests cover: schema loading, table creation, raw_messages CRUD, conversations CRUD, participants CRUD, votes cast+tally
- Uses in-memory DuckDB (no file I/O)
- Fixture provides fresh DB per test
</acceptance_criteria>

<verify>
grep -q "class TestSchemaLoading" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_storage.py
grep -q "class TestRawMessages" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_storage.py
grep -q "class TestVotes" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_storage.py
grep -q "def db" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_storage.py
</verify>
</task>

## Verification

Run the full verification sequence:

```bash
cd /Users/christinastejskalova/Andrew-Travel-Bot
python3 -c "import yaml; d=yaml.safe_load(open('schema.yml')); assert len(d['tables']) == 8; print('schema.yml OK')"
uv run pytest tests/test_storage.py -v
echo "Plan 1-2 PASSED"
```
