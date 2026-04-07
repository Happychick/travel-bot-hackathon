"""Tests for DuckDB storage layer."""

from pathlib import Path

import pytest

from andrew_bot.storage.database import _generate_ddl, _load_schema, init_db
from andrew_bot.storage.models import ChatMessage, Participant, RawMessage, Vote
from andrew_bot.storage.queries import (
    add_participant,
    cast_vote,
    create_conversation,
    get_conversation,
    get_message_count,
    get_participants,
    get_recent_messages,
    get_unprocessed_messages,
    insert_chat_message,
    insert_raw_message,
    mark_message_processed,
    tally_votes,
    update_conversation_phase,
    update_conversation_summary,
)

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema.yml"


@pytest.fixture
def db():
    """In-memory DuckDB with all tables created."""
    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    yield conn
    conn.close()


class TestSchemaLoading:
    def test_load_schema_has_9_tables(self):
        schema = _load_schema(SCHEMA_PATH)
        assert len(schema["tables"]) == 9

    def test_generate_ddl_produces_statements(self):
        schema = _load_schema(SCHEMA_PATH)
        stmts = _generate_ddl(schema)
        # 9 sequences + 9 tables = 18 statements
        assert len(stmts) == 18

    def test_all_tables_created(self, db):
        tables = db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
        table_names = {t[0] for t in tables}
        expected = {
            "raw_messages",
            "conversations",
            "participants",
            "survey_responses",
            "trip_options",
            "votes",
            "budget",
            "transactions",
            "chat_messages",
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
        p = Participant(
            conversation_id=conv_id,
            whatsapp_number="whatsapp:+1234567890",
            display_name="Alice",
        )
        p_id = add_participant(db, p)
        assert p_id >= 1

        participants = get_participants(db, conv_id)
        assert len(participants) == 1
        assert participants[0].display_name == "Alice"


class TestChatMessages:
    def test_insert_and_retrieve(self, db):
        conv_id = create_conversation(db, "Trip")
        msg = ChatMessage(
            conversation_id=conv_id,
            sender_name="Alice",
            role="user",
            body="Let's go to Lisbon!",
        )
        msg_id = insert_chat_message(db, msg)
        assert msg_id >= 1

        messages = get_recent_messages(db, conv_id, limit=10)
        assert len(messages) == 1
        assert messages[0].sender_name == "Alice"
        assert messages[0].body == "Let's go to Lisbon!"
        assert messages[0].role == "user"

    def test_recent_messages_ordering_and_limit(self, db):
        conv_id = create_conversation(db, "Trip")
        for i in range(5):
            insert_chat_message(db, ChatMessage(
                conversation_id=conv_id,
                sender_name="User",
                role="user",
                body=f"Message {i}",
            ))

        # Limit to 3 — should get the 3 most recent, in chronological order
        messages = get_recent_messages(db, conv_id, limit=3)
        assert len(messages) == 3
        assert messages[0].body == "Message 2"
        assert messages[2].body == "Message 4"

    def test_message_count(self, db):
        conv_id = create_conversation(db, "Trip")
        assert get_message_count(db, conv_id) == 0

        for i in range(3):
            insert_chat_message(db, ChatMessage(
                conversation_id=conv_id, sender_name="User", role="user", body=f"msg {i}",
            ))
        assert get_message_count(db, conv_id) == 3

    def test_conversation_summary(self, db):
        conv_id = create_conversation(db, "Trip")
        conv = get_conversation(db, conv_id)
        assert conv.summary == ""

        update_conversation_summary(db, conv_id, "Group decided on Lisbon, July dates.")
        conv = get_conversation(db, conv_id)
        assert conv.summary == "Group decided on Lisbon, July dates."


class TestVotes:
    def test_cast_and_tally(self, db):
        conv_id = create_conversation(db, "Trip")

        # Add two participants
        p1_id = add_participant(
            db,
            Participant(
                conversation_id=conv_id, whatsapp_number="+1", display_name="A"
            ),
        )
        p2_id = add_participant(
            db,
            Participant(
                conversation_id=conv_id, whatsapp_number="+2", display_name="B"
            ),
        )

        # Create trip options (insert directly for test)
        db.execute(
            "INSERT INTO trip_options (conversation_id, option_number, title) "
            "VALUES (?, 1, 'Option A')",
            [conv_id],
        )
        opt1_id = db.execute("SELECT currval('trip_options_seq')").fetchone()[0]

        db.execute(
            "INSERT INTO trip_options (conversation_id, option_number, title) "
            "VALUES (?, 2, 'Option B')",
            [conv_id],
        )
        db.execute("SELECT currval('trip_options_seq')").fetchone()[0]

        # Both vote for option 1
        cast_vote(
            db, Vote(conversation_id=conv_id, participant_id=p1_id, option_id=opt1_id)
        )
        cast_vote(
            db, Vote(conversation_id=conv_id, participant_id=p2_id, option_id=opt1_id)
        )

        tally = tally_votes(db, conv_id)
        assert tally[0] == (opt1_id, 2)
