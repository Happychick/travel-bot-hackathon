"""Poll creation and vote tallying for group decisions."""

from __future__ import annotations

import logging

import duckdb

from andrew_bot.storage import queries
from andrew_bot.storage.models import Vote

logger = logging.getLogger(__name__)


def create_poll(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    question: str,
    options: list[str],
) -> str:
    """Create a poll with numbered options. Saves options to DB.

    Returns formatted poll text for WhatsApp.
    """
    lines = [f"*{question}*\n"]

    for i, option_text in enumerate(options, 1):
        # Save to trip_options table
        conn.execute(
            """
            INSERT INTO trip_options (conversation_id, option_number, title, description)
            VALUES (?, ?, ?, ?)
            """,
            [conversation_id, i, option_text, ""],
        )
        lines.append(f"{i}. {option_text}")

    lines.append("\nReply with the number of your choice!")
    poll_text = "\n".join(lines)

    logger.info(
        "Created poll with %d options for conversation %d",
        len(options),
        conversation_id,
    )
    return poll_text


def record_vote(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    participant_id: int,
    option_number: int,
) -> str:
    """Record a vote from a participant. Returns confirmation message."""
    # Look up the trip option by number
    row = conn.execute(
        "SELECT id, title FROM trip_options WHERE conversation_id = ? AND option_number = ?",
        [conversation_id, option_number],
    ).fetchone()

    if row is None:
        return f"Option {option_number} doesn't exist. Try again!"

    option_id, title = row

    # Check if already voted
    existing = conn.execute(
        "SELECT id FROM votes WHERE conversation_id = ? AND participant_id = ?",
        [conversation_id, participant_id],
    ).fetchone()

    if existing:
        # Update vote
        conn.execute(
            "UPDATE votes SET option_id = ?, voted_at = current_timestamp WHERE id = ?",
            [option_id, existing[0]],
        )
        return f"Changed your vote to: {title}"

    # New vote
    vote = Vote(
        conversation_id=conversation_id,
        participant_id=participant_id,
        option_id=option_id,
    )
    queries.cast_vote(conn, vote)
    return f"Voted for: {title}"


def get_tally(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> str:
    """Tally votes and return formatted results."""
    results = queries.tally_votes(conn, conversation_id)

    if not results:
        return "No votes yet!"

    # Get option titles
    lines = ["*Vote Results:*\n"]
    for option_id, count in results:
        row = conn.execute(
            "SELECT title FROM trip_options WHERE id = ?", [option_id]
        ).fetchone()
        title = row[0] if row else f"Option {option_id}"
        bar = "=" * count
        lines.append(f"{title}: {bar} ({count})")

    # Announce winner
    winner_id = results[0][0]
    winner_row = conn.execute(
        "SELECT title FROM trip_options WHERE id = ?", [winner_id]
    ).fetchone()
    winner = winner_row[0] if winner_row else "Unknown"
    lines.append(f"\nWinner: *{winner}*")

    return "\n".join(lines)
