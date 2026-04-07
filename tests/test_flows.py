"""Tests for trip phase state machine and memory."""

from pathlib import Path

from andrew_bot.agent.flows import (
    TripPhase,
    advance_phase,
    detect_phase_trigger,
    find_or_create_conversation,
    get_trip_context,
)
from andrew_bot.agent.memory import (
    extract_preferences_from_survey,
    get_group_preference_summary,
    get_learned_preferences,
    update_learned_preferences,
)
from andrew_bot.storage.database import init_db

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema.yml"


def _setup_db():
    """Create in-memory DB with a conversation and participants."""
    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    conv_id = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES ('Summer 2026') RETURNING id"
    ).fetchone()[0]
    p1 = conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number, display_name) "
        "VALUES (?, '+111', 'Alice') RETURNING id",
        [conv_id],
    ).fetchone()[0]
    p2 = conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number, display_name) "
        "VALUES (?, '+222', 'Bob') RETURNING id",
        [conv_id],
    ).fetchone()[0]
    return conn, conv_id, p1, p2


# ── Phase transitions ─────────────────────────────────────────────


class TestPhaseTransitions:
    def test_idle_to_dates(self):
        conn, conv_id, _, _ = _setup_db()
        ok, msg = advance_phase(conn, conv_id, TripPhase.DATES)
        assert ok
        assert "dates" in msg
        conn.close()

    def test_invalid_transition_blocked(self):
        conn, conv_id, _, _ = _setup_db()
        ok, msg = advance_phase(conn, conv_id, TripPhase.BOOKING)
        assert not ok
        assert "Can't move" in msg
        conn.close()

    def test_full_phase_sequence(self):
        conn, conv_id, _, _ = _setup_db()
        for phase in [
            TripPhase.DATES,
            TripPhase.LOCATION,
            TripPhase.ACCOMMODATION,
            TripPhase.BOOKING,
            TripPhase.ACTIVITIES,
            TripPhase.CONFIRMED,
        ]:
            ok, _ = advance_phase(conn, conv_id, phase)
            assert ok, f"Failed to advance to {phase}"
        conn.close()

    def test_accommodation_can_go_back_to_location(self):
        conn, conv_id, _, _ = _setup_db()
        advance_phase(conn, conv_id, TripPhase.DATES)
        advance_phase(conn, conv_id, TripPhase.LOCATION)
        advance_phase(conn, conv_id, TripPhase.ACCOMMODATION)
        ok, _ = advance_phase(conn, conv_id, TripPhase.LOCATION)
        assert ok  # can re-vote on location if accommodation doesn't work
        conn.close()


# ── Phase trigger detection ───────────────────────────────────────


class TestPhaseTriggers:
    def test_detect_start_trip(self):
        assert detect_phase_trigger("Let's plan a trip!", "idle") == TripPhase.DATES

    def test_detect_dates_confirmed(self):
        assert detect_phase_trigger("dates confirmed!", "dates") == TripPhase.LOCATION

    def test_detect_location_voted(self):
        assert (
            detect_phase_trigger("destination chosen", "location")
            == TripPhase.ACCOMMODATION
        )

    def test_detect_book(self):
        assert (
            detect_phase_trigger("book it!", "accommodation") == TripPhase.BOOKING
        )

    def test_no_trigger_on_random_message(self):
        assert detect_phase_trigger("what's for lunch?", "idle") is None

    def test_no_trigger_wrong_phase(self):
        assert detect_phase_trigger("let's vote!", "idle") is None


# ── Trip context loading ──────────────────────────────────────────


class TestTripContext:
    def test_loads_context(self):
        conn, conv_id, _, _ = _setup_db()
        ctx = get_trip_context(conn, conv_id)
        assert ctx["trip_name"] == "Summer 2026"
        assert ctx["trip_phase"] == "idle"
        assert "Alice" in ctx["participants"]
        assert "Bob" in ctx["participants"]
        assert ctx["participant_count"] == 2
        assert ctx["phase_goal"]  # should have a goal
        assert ctx["phase_next_action"]  # should have a next action
        conn.close()

    def test_nonexistent_conversation(self):
        conn = init_db(":memory:", schema_path=SCHEMA_PATH)
        ctx = get_trip_context(conn, 999)
        assert ctx["trip_phase"] == "idle"
        conn.close()


# ── Conversation finding ──────────────────────────────────────────


class TestFindConversation:
    def test_finds_existing(self):
        conn, conv_id, _, _ = _setup_db()
        found = find_or_create_conversation(conn, "+111")
        assert found == conv_id
        conn.close()

    def test_creates_new(self):
        conn = init_db(":memory:", schema_path=SCHEMA_PATH)
        conv_id = find_or_create_conversation(conn, "+999")
        assert conv_id > 0
        # Participant auto-registered
        p = conn.execute(
            "SELECT whatsapp_number FROM participants WHERE conversation_id = ?",
            [conv_id],
        ).fetchone()
        assert p[0] == "+999"
        conn.close()

    def test_joins_existing_conversation(self):
        conn, conv_id, _, _ = _setup_db()
        # New person joins existing active conversation
        found = find_or_create_conversation(conn, "+333")
        assert found == conv_id
        # Should now be a participant
        p = conn.execute(
            "SELECT id FROM participants WHERE conversation_id = ? AND whatsapp_number = '+333'",
            [conv_id],
        ).fetchone()
        assert p is not None
        conn.close()


# ── Memory / Preferences ─────────────────────────────────────────


class TestMemory:
    def test_update_and_get_preferences(self):
        conn, conv_id, p1, _ = _setup_db()
        update_learned_preferences(
            conn, p1, {"budget_min": 500, "location_pref": "beach"}
        )
        prefs = get_learned_preferences(conn, "+111")
        assert prefs["budget_min"] == 500
        assert prefs["location_pref"] == "beach"
        conn.close()

    def test_preferences_merge(self):
        conn, conv_id, p1, _ = _setup_db()
        update_learned_preferences(conn, p1, {"budget_min": 500})
        update_learned_preferences(conn, p1, {"location_pref": "mountain"})
        prefs = get_learned_preferences(conn, "+111")
        assert prefs["budget_min"] == 500  # kept from first update
        assert prefs["location_pref"] == "mountain"  # added in second
        conn.close()

    def test_extract_from_survey(self):
        conn, conv_id, p1, p2 = _setup_db()
        # Insert survey responses
        conn.execute(
            "INSERT INTO survey_responses "
            "(conversation_id, participant_id, budget_min, budget_max, "
            "location_pref, activity_level) "
            "VALUES (?, ?, 400, 800, 'beach', 'medium')",
            [conv_id, p1],
        )
        conn.execute(
            "INSERT INTO survey_responses "
            "(conversation_id, participant_id, budget_min, budget_max, "
            "location_pref, activity_level) "
            "VALUES (?, ?, 600, 1200, 'city', 'high')",
            [conv_id, p2],
        )

        results = extract_preferences_from_survey(conn, conv_id)
        assert len(results) == 2

        # Verify preferences were stored
        alice_prefs = get_learned_preferences(conn, "+111")
        assert alice_prefs["location_pref"] == "beach"
        bob_prefs = get_learned_preferences(conn, "+222")
        assert bob_prefs["location_pref"] == "city"
        conn.close()

    def test_group_summary(self):
        conn, conv_id, p1, p2 = _setup_db()
        update_learned_preferences(
            conn, p1, {"budget_min": 400, "budget_max": 800, "location_pref": "beach"}
        )
        update_learned_preferences(
            conn, p2, {"budget_min": 600, "budget_max": 1200, "location_pref": "city"}
        )

        summary = get_group_preference_summary(conn, conv_id)
        assert summary["participant_count"] == 2
        assert summary["budget_range"]["min"] == 400
        assert summary["budget_range"]["max"] == 1200
        assert "beach" in summary["location_preferences"]
        assert "city" in summary["location_preferences"]
        conn.close()
