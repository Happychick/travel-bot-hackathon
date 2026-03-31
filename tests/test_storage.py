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
