"""CRUD operations for DuckDB tables."""

from __future__ import annotations

import duckdb

from andrew_bot.storage.models import (
    ChatMessage,
    Conversation,
    Participant,
    RawMessage,
    Vote,
)

# -- raw_messages ------------------------------------------------------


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
        [
            msg.twilio_message_sid,
            msg.from_number,
            msg.to_number,
            msg.body,
            msg.num_media,
        ],
    ).fetchone()
    return result[0]


def get_unprocessed_messages(
    conn: duckdb.DuckDBPyConnection,
) -> list[RawMessage]:
    """Return all messages not yet processed."""
    rows = conn.execute(
        "SELECT id, twilio_message_sid, from_number, to_number, "
        "body, num_media, received_at, processed "
        "FROM raw_messages WHERE processed = false ORDER BY received_at"
    ).fetchall()
    return [
        RawMessage(
            id=r[0],
            twilio_message_sid=r[1],
            from_number=r[2],
            to_number=r[3],
            body=r[4],
            num_media=r[5],
            received_at=r[6],
            processed=r[7],
        )
        for r in rows
    ]


def mark_message_processed(conn: duckdb.DuckDBPyConnection, message_id: int) -> None:
    """Mark a raw message as processed."""
    conn.execute("UPDATE raw_messages SET processed = true WHERE id = ?", [message_id])


# -- conversations -----------------------------------------------------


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
        "SELECT id, trip_name, phase, summary, created_at, updated_at "
        "FROM conversations WHERE id = ?",
        [conversation_id],
    ).fetchone()
    if row is None:
        return None
    return Conversation(
        id=row[0],
        trip_name=row[1],
        phase=row[2],
        summary=row[3] or "",
        created_at=row[4],
        updated_at=row[5],
    )


def update_conversation_phase(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    phase: str,
) -> None:
    """Update the phase of a conversation."""
    conn.execute(
        "UPDATE conversations SET phase = ?, updated_at = current_timestamp "
        "WHERE id = ?",
        [phase, conversation_id],
    )


# -- participants ------------------------------------------------------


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
        [
            participant.conversation_id,
            participant.whatsapp_number,
            participant.display_name,
        ],
    ).fetchone()
    return result[0]


def get_participants(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> list[Participant]:
    """Get all participants for a conversation."""
    rows = conn.execute(
        "SELECT id, conversation_id, whatsapp_number, display_name, "
        "learned_preferences_json, joined_at "
        "FROM participants WHERE conversation_id = ? ORDER BY joined_at",
        [conversation_id],
    ).fetchall()
    return [
        Participant(
            id=r[0],
            conversation_id=r[1],
            whatsapp_number=r[2],
            display_name=r[3],
            learned_preferences_json=r[4],
            joined_at=r[5],
        )
        for r in rows
    ]


# -- votes -------------------------------------------------------------


def cast_vote(
    conn: duckdb.DuckDBPyConnection,
    vote: Vote,
) -> int:
    """Cast a vote. Returns the new row id."""
    result = conn.execute(
        "INSERT INTO votes (conversation_id, participant_id, option_id) "
        "VALUES (?, ?, ?) RETURNING id",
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


# -- chat_messages ---------------------------------------------------------


def insert_chat_message(
    conn: duckdb.DuckDBPyConnection,
    msg: ChatMessage,
) -> int:
    """Insert a chat message. Returns the new row id."""
    result = conn.execute(
        """
        INSERT INTO chat_messages (conversation_id, sender_name, role, body, platform)
        VALUES (?, ?, ?, ?, ?)
        RETURNING id
        """,
        [msg.conversation_id, msg.sender_name, msg.role, msg.body, msg.platform],
    ).fetchone()
    return result[0]


def get_recent_messages(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    limit: int = 6,
) -> list[ChatMessage]:
    """Return the most recent messages for a conversation, ordered oldest-first."""
    rows = conn.execute(
        "SELECT id, conversation_id, sender_name, role, body, platform, created_at "
        "FROM chat_messages WHERE conversation_id = ? "
        "ORDER BY created_at DESC LIMIT ?",
        [conversation_id, limit],
    ).fetchall()
    # Reverse so oldest is first (chronological order)
    return [
        ChatMessage(
            id=r[0],
            conversation_id=r[1],
            sender_name=r[2],
            role=r[3],
            body=r[4],
            platform=r[5],
            created_at=r[6],
        )
        for r in reversed(rows)
    ]


def get_message_count(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> int:
    """Return the total number of messages in a conversation."""
    result = conn.execute(
        "SELECT COUNT(*) FROM chat_messages WHERE conversation_id = ?",
        [conversation_id],
    ).fetchone()
    return result[0]


def update_conversation_summary(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    summary: str,
) -> None:
    """Update the rolling summary of a conversation."""
    conn.execute(
        "UPDATE conversations SET summary = ?, updated_at = current_timestamp "
        "WHERE id = ?",
        [summary, conversation_id],
    )
