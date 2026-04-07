"""Trip planning pipeline state machine.

Pipeline: dates → location → accommodation → booking → activities → confirmed

The bot drives this pipeline proactively. Each phase has a clear goal
and the bot pushes to the next phase once the goal is met.
"""

from __future__ import annotations

import logging
from enum import StrEnum

import duckdb

from andrew_bot.storage import queries

logger = logging.getLogger(__name__)


class TripPhase(StrEnum):
    IDLE = "idle"
    DATES = "dates"  # Confirm/lock travel dates
    LOCATION = "location"  # Vote on destination (Telegram poll)
    ACCOMMODATION = "accommodation"  # Search & vote on Airbnb options
    BOOKING = "booking"  # Collect money, confirm booking
    ACTIVITIES = "activities"  # Plan itinerary, book activities
    CONFIRMED = "confirmed"  # Everything sorted!

    @property
    def next_phase(self) -> TripPhase | None:
        order = list(TripPhase)
        idx = order.index(self)
        return order[idx + 1] if idx < len(order) - 1 else None

    @property
    def goal(self) -> str:
        return {
            TripPhase.IDLE: "No trip planned. Say 'let's plan!' to kick things off.",
            TripPhase.DATES: "Lock in the travel dates. Nothing moves without dates.",
            TripPhase.LOCATION: "Vote on destination. Create a poll, get everyone to vote.",
            TripPhase.ACCOMMODATION: "Find and vote on Airbnb options for the chosen destination.",
            TripPhase.BOOKING: "Collect money from everyone. Confirm the booking.",
            TripPhase.ACTIVITIES: "Plan the itinerary. Book activities with the group fund.",
            TripPhase.CONFIRMED: "Holiday is fully organized! Celebrate! 🎉",
        }[self]

    @property
    def next_action(self) -> str:
        """What the bot should do next in this phase."""
        return {
            TripPhase.IDLE: "Ask the group if they want to start planning.",
            TripPhase.DATES: "Confirm the dates with the group. If dates are known, move to location.",
            TripPhase.LOCATION: "Suggest 3-4 European destinations and create a Telegram poll.",
            TripPhase.ACCOMMODATION: "Search Airbnb for the winning destination and present 3-4 options.",
            TripPhase.BOOKING: "Calculate per-person cost, share Wise account details, chase payments.",
            TripPhase.ACTIVITIES: "Research activities, collect preferences, build itinerary.",
            TripPhase.CONFIRMED: "Share the final plan. Hype the group up!",
        }[self]


# Valid phase transitions
_VALID_TRANSITIONS = {
    TripPhase.IDLE: {TripPhase.DATES},
    TripPhase.DATES: {TripPhase.LOCATION},
    TripPhase.LOCATION: {TripPhase.ACCOMMODATION},
    TripPhase.ACCOMMODATION: {TripPhase.BOOKING, TripPhase.LOCATION},  # can re-vote
    TripPhase.BOOKING: {TripPhase.ACTIVITIES},
    TripPhase.ACTIVITIES: {TripPhase.CONFIRMED},
    TripPhase.CONFIRMED: {TripPhase.IDLE},  # start a new trip
}


def advance_phase(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
    target_phase: TripPhase,
) -> tuple[bool, str]:
    """Attempt to advance the trip to target_phase.

    Returns (success, message).
    """
    conv = queries.get_conversation(conn, conversation_id)
    if conv is None:
        return False, "No active conversation found."

    current = TripPhase(conv.phase)
    valid_targets = _VALID_TRANSITIONS.get(current, set())

    if target_phase not in valid_targets:
        return False, (
            f"Can't move from {current.value} to {target_phase.value}. "
            f"Valid next phases: {', '.join(p.value for p in valid_targets)}"
        )

    queries.update_conversation_phase(conn, conversation_id, target_phase.value)
    logger.info(
        "Conversation %d: %s → %s", conversation_id, current.value, target_phase.value
    )
    return True, f"Trip phase updated to: {target_phase.value}"


def get_trip_context(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> dict:
    """Load full trip context for the agent's system prompt."""
    conv = queries.get_conversation(conn, conversation_id)
    if conv is None:
        return {"trip_phase": "idle"}

    participants = queries.get_participants(conn, conversation_id)
    participant_names = [p.display_name or p.whatsapp_number for p in participants]

    # Get budget info
    budget_row = conn.execute(
        "SELECT total_budget, currency FROM budget WHERE conversation_id = ? "
        "ORDER BY updated_at DESC LIMIT 1",
        [conversation_id],
    ).fetchone()

    # Get current trip options if in accommodation/voting phase
    options = []
    if conv.phase in ("accommodation", "location"):
        option_rows = conn.execute(
            "SELECT option_number, title, price_per_night, currency "
            "FROM trip_options WHERE conversation_id = ? ORDER BY option_number",
            [conversation_id],
        ).fetchall()
        options = [
            {"number": r[0], "title": r[1], "price": r[2], "currency": r[3]}
            for r in option_rows
        ]

    # Get current phase info
    try:
        phase = TripPhase(conv.phase)
        phase_goal = phase.goal
        phase_next_action = phase.next_action
        next_phase = phase.next_phase
    except ValueError:
        phase_goal = ""
        phase_next_action = ""
        next_phase = None

    # Get group preference summary
    from andrew_bot.agent.memory import get_group_preference_summary

    preference_summary = get_group_preference_summary(conn, conversation_id)

    return {
        "trip_name": conv.trip_name,
        "trip_phase": conv.phase,
        "phase_goal": phase_goal,
        "phase_next_action": phase_next_action,
        "next_phase": next_phase.value if next_phase else None,
        "participants": participant_names,
        "participant_count": len(participants),
        "budget": f"{budget_row[1]} {budget_row[0]:.0f}" if budget_row else None,
        "options": options,
        "preference_summary": preference_summary,
    }


def detect_phase_trigger(message: str, current_phase: str) -> TripPhase | None:
    """Detect if a message should trigger a phase transition.

    Returns the target phase or None if no transition detected.
    """
    msg = message.lower().strip()

    if current_phase == "idle":
        triggers = [
            "let's plan", "plan a trip", "holiday time", "vacation time",
            "start planning", "/plan",
        ]
        if any(t in msg for t in triggers):
            return TripPhase.DATES

    if current_phase == "dates":
        triggers = [
            "dates confirmed", "dates locked", "dates are set",
            "we're going", "dates sorted",
        ]
        if any(t in msg for t in triggers):
            return TripPhase.LOCATION

    if current_phase == "location":
        triggers = [
            "winner is", "destination chosen", "we're going to",
            "location locked", "voted",
        ]
        if any(t in msg for t in triggers):
            return TripPhase.ACCOMMODATION

    if current_phase == "accommodation":
        triggers = [
            "book it", "let's book", "accommodation chosen",
            "place locked", "house sorted",
        ]
        if any(t in msg for t in triggers):
            return TripPhase.BOOKING

    if current_phase == "booking":
        triggers = [
            "everyone paid", "money in", "booking confirmed",
            "all paid", "booked",
        ]
        if any(t in msg for t in triggers):
            return TripPhase.ACTIVITIES

    if current_phase == "activities":
        triggers = [
            "all set", "itinerary done", "trip confirmed",
            "we're ready", "everything planned",
        ]
        if any(t in msg for t in triggers):
            return TripPhase.CONFIRMED

    return None


def find_or_create_conversation(
    conn: duckdb.DuckDBPyConnection,
    from_number: str,
) -> int:
    """Find the active conversation for a participant, or create one.

    For the hackathon, we assume one active conversation at a time.
    Uses chat_id (from_number parameter) as the group identifier.
    """
    # Check if participant exists in any active (non-confirmed) conversation
    row = conn.execute(
        "SELECT c.id FROM conversations c "
        "JOIN participants p ON p.conversation_id = c.id "
        "WHERE p.whatsapp_number = ? AND c.phase != 'confirmed' "
        "ORDER BY c.updated_at DESC LIMIT 1",
        [from_number],
    ).fetchone()

    if row:
        return row[0]

    # Check if there's any active conversation (group chat — everyone shares one)
    row = conn.execute(
        "SELECT id FROM conversations WHERE phase != 'confirmed' "
        "ORDER BY updated_at DESC LIMIT 1",
    ).fetchone()

    if row:
        conv_id = row[0]
        # Add this person as a participant if not already in
        existing = conn.execute(
            "SELECT id FROM participants WHERE conversation_id = ? AND whatsapp_number = ?",
            [conv_id, from_number],
        ).fetchone()
        if not existing:
            conn.execute(
                "INSERT INTO participants (conversation_id, whatsapp_number) VALUES (?, ?)",
                [conv_id, from_number],
            )
            logger.info("Added %s to conversation %d", from_number, conv_id)
        return conv_id

    # No active conversation — create one
    conv_id = queries.create_conversation(conn, "Summer Trip")
    conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number) VALUES (?, ?)",
        [conv_id, from_number],
    )
    logger.info("Created new conversation %d for %s", conv_id, from_number)
    return conv_id
