"""Tests for agent core and tool executor."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from andrew_bot.storage.database import init_db

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema.yml"


# ── Agent core ────────────────────────────────────────────────────


def test_personality_loads():
    """Personality.md is loaded into the system prompt."""
    from andrew_bot.agent.core import _PERSONALITY

    assert "Andrew" in _PERSONALITY
    assert "anatomically" in _PERSONALITY.lower() or "phallic" in _PERSONALITY.lower()


def test_build_system_prompt_includes_context():
    """System prompt includes trip state when provided."""
    from andrew_bot.agent.core import _build_system_prompt

    prompt = _build_system_prompt(
        {
            "trip_phase": "voting",
            "trip_name": "Summer 2026",
            "participants": ["Alice", "Bob"],
            "budget": "EUR 2000",
        }
    )

    assert "voting" in prompt
    assert "Summer 2026" in prompt
    assert "Alice" in prompt
    assert "EUR 2000" in prompt


def test_build_messages_from_history():
    """Messages are built correctly from history with role collapsing."""
    from andrew_bot.agent.core import _build_messages_from_history
    from andrew_bot.storage.models import ChatMessage

    history = [
        ChatMessage(conversation_id=1, sender_name="Alice", role="user", body="Hey!"),
        ChatMessage(conversation_id=1, sender_name="Bob", role="user", body="Hi there"),
        ChatMessage(conversation_id=1, sender_name="Andrew", role="assistant", body="Oi oi!"),
    ]

    messages = _build_messages_from_history(history, None, "Alice", "What's the plan?")

    # First two user messages should be collapsed into one
    assert messages[0]["role"] == "user"
    assert "Alice" in messages[0]["content"]
    assert "Bob" in messages[0]["content"]
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"] == "Oi oi!"
    # Current message appended as user
    assert messages[2]["role"] == "user"
    assert "What's the plan?" in messages[2]["content"]


def test_build_messages_with_summary():
    """Conversation summary is prepended to messages."""
    from andrew_bot.agent.core import _build_messages_from_history

    messages = _build_messages_from_history(
        [], "Group wants Lisbon in July, budget ~1000 EUR", "Alice", "Any news?"
    )

    assert len(messages) >= 3  # summary user + summary assistant + current
    assert "Lisbon" in messages[0]["content"]
    assert messages[0]["role"] == "user"


def test_build_system_prompt_empty_context():
    """System prompt works with empty context."""
    from andrew_bot.agent.core import _build_system_prompt

    prompt = _build_system_prompt({})
    assert "Andrew" in prompt  # personality still loads


def test_tool_definitions_are_valid():
    """All tool definitions have required fields."""
    from andrew_bot.agent.core import _get_tool_definitions

    tools = _get_tool_definitions()
    assert len(tools) >= 8

    for tool in tools:
        assert "name" in tool
        assert "description" in tool
        assert "input_schema" in tool
        assert tool["input_schema"]["type"] == "object"

    tool_names = {t["name"] for t in tools}
    assert "save_preferences" in tool_names
    assert "get_preferences" in tool_names


@pytest.mark.asyncio
async def test_run_agent_returns_text():
    """Agent returns text when Claude responds with end_turn."""
    mock_text_block = MagicMock()
    mock_text_block.type = "text"
    mock_text_block.text = "Let's plan a trip!"

    mock_response = MagicMock()
    mock_response.stop_reason = "end_turn"
    mock_response.content = [mock_text_block]

    with (
        patch("andrew_bot.agent.core.anthropic") as mock_anthropic,
        patch("andrew_bot.agent.core.get_settings") as mock_settings,
    ):
        mock_settings.return_value = MagicMock(
            anthropic_api_key="test-key",
            claude_model="claude-sonnet-4-20250514",
        )
        mock_client = MagicMock()
        mock_anthropic.Anthropic.return_value = mock_client
        mock_client.messages.create.return_value = mock_response

        from andrew_bot.agent.core import run_agent

        result = await run_agent("Hello!", from_number="whatsapp:+1234")

    assert result == "Let's plan a trip!"


# ── Tool executor ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_executor_web_search():
    """Executor routes web_search to activities module."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    executor = ToolExecutor(conn=conn)

    with patch("andrew_bot.tools.activities.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(tavily_api_key="")
        # Without a real Tavily key, it should return an error gracefully
        result = await executor("web_search", {"query": "best beaches portugal"})
        assert "query" in result


@pytest.mark.asyncio
async def test_executor_check_balance():
    """Executor routes check_balance to banking module."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    executor = ToolExecutor(conn=conn)

    with (
        patch("andrew_bot.tools.banking.get_settings") as mock_banking_settings,
        patch("andrew_bot.tools.banking.get_wise_token", return_value="test-token"),
        patch("andrew_bot.tools.banking.httpx") as mock_httpx,
    ):
        mock_banking_settings.return_value = MagicMock(demo_mode=False)
        # Mock the profile endpoint
        mock_profile_resp = MagicMock()
        mock_profile_resp.json.return_value = [{"id": 123, "type": "BUSINESS"}]
        mock_profile_resp.raise_for_status = MagicMock()

        # Mock the balances endpoint
        mock_balance_resp = MagicMock()
        mock_balance_resp.json.return_value = [
            {
                "amount": {"currency": "EUR", "value": 500.00},
                "type": "STANDARD",
                "name": "",
            }
        ]
        mock_balance_resp.raise_for_status = MagicMock()

        mock_httpx.get.side_effect = [mock_profile_resp, mock_balance_resp]

        result = await executor("check_balance", {})
        assert "balances" in result
        assert "EUR 500.00" in result["balances"][0]

    conn.close()


@pytest.mark.asyncio
async def test_executor_send_telegram_poll_fallback():
    """Executor returns poll as text when no Telegram bot available."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    conv_id = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES ('Test Trip') RETURNING id"
    ).fetchone()[0]

    # No telegram_bot passed — should fallback to text
    executor = ToolExecutor(conn=conn, conversation_id=conv_id)
    result = await executor(
        "send_telegram_poll",
        {
            "question": "Where should we go?",
            "options": ["Lisbon", "Barcelona", "Split"],
        },
    )

    assert result["status"] == "poll_created_as_text"
    assert result["question"] == "Where should we go?"
    assert "Lisbon" in result["options"]

    conn.close()


@pytest.mark.asyncio
async def test_executor_advance_phase():
    """Executor can advance the trip phase."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    conv_id = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES ('Test Trip') RETURNING id"
    ).fetchone()[0]

    executor = ToolExecutor(conn=conn, conversation_id=conv_id)
    result = await executor(
        "advance_phase",
        {"target_phase": "dates", "reason": "Starting trip planning"},
    )

    assert result["status"] == "advanced"
    assert result["new_phase"] == "dates"

    conn.close()


@pytest.mark.asyncio
async def test_executor_save_preferences():
    """Executor saves participant preferences."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    conv_id = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES ('Test Trip') RETURNING id"
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number, display_name) "
        "VALUES (?, '+111', 'Alice')",
        [conv_id],
    )

    executor = ToolExecutor(conn=conn, conversation_id=conv_id)
    result = await executor(
        "save_preferences",
        {"participant_name": "Alice", "preferences": {"budget_min": 500, "budget_max": 1000}},
    )
    assert result["saved"] is True
    assert result["participant"] == "Alice"
    assert result["preferences"]["budget_min"] == 500

    conn.close()


@pytest.mark.asyncio
async def test_executor_get_preferences():
    """Executor returns group preference summary."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    conv_id = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES ('Test Trip') RETURNING id"
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number, display_name, "
        "learned_preferences_json) VALUES (?, '+111', 'Alice', ?)",
        [conv_id, '{"budget_min": 500, "budget_max": 1000}'],
    )

    executor = ToolExecutor(conn=conn, conversation_id=conv_id)
    result = await executor("get_preferences", {})
    assert result["participant_count"] == 1
    assert result["budget_range"]["min"] == 500

    conn.close()


@pytest.mark.asyncio
async def test_executor_unknown_tool():
    """Executor returns error for unknown tools."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    executor = ToolExecutor(conn=conn)
    result = await executor("nonexistent_tool", {})
    assert "error" in result

    conn.close()


@pytest.mark.asyncio
async def test_executor_handles_exceptions():
    """Executor catches exceptions and returns error dict."""
    from andrew_bot.tools.executor import ToolExecutor

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    executor = ToolExecutor(conn=conn)

    with patch(
        "andrew_bot.tools.executor.web_search", side_effect=RuntimeError("boom")
    ):
        result = await executor("web_search", {"query": "test"})
        assert "error" in result
        assert "boom" in result["error"]

    conn.close()


# ── Voting ────────────────────────────────────────────────────────


def test_record_vote_and_tally():
    """Votes are recorded and tallied correctly."""
    from andrew_bot.tools.voting import create_poll, get_tally, record_vote

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)

    # Setup
    conv_id = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES ('Test') RETURNING id"
    ).fetchone()[0]
    p1_id = conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number, display_name) "
        "VALUES (?, '+111', 'Alice') RETURNING id",
        [conv_id],
    ).fetchone()[0]
    p2_id = conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number, display_name) "
        "VALUES (?, '+222', 'Bob') RETURNING id",
        [conv_id],
    ).fetchone()[0]

    # Create poll
    create_poll(conn, conv_id, "Where?", ["Lisbon", "Barcelona"])

    # Vote
    msg1 = record_vote(conn, conv_id, p1_id, 1)
    assert "Lisbon" in msg1

    msg2 = record_vote(conn, conv_id, p2_id, 1)
    assert "Lisbon" in msg2

    # Tally
    tally = get_tally(conn, conv_id)
    assert "Lisbon" in tally
    assert "(2)" in tally

    conn.close()


def test_record_vote_changes():
    """A participant can change their vote."""
    from andrew_bot.tools.voting import create_poll, record_vote

    conn = init_db(":memory:", schema_path=SCHEMA_PATH)

    conv_id = conn.execute(
        "INSERT INTO conversations (trip_name) VALUES ('Test') RETURNING id"
    ).fetchone()[0]
    p_id = conn.execute(
        "INSERT INTO participants (conversation_id, whatsapp_number) "
        "VALUES (?, '+111') RETURNING id",
        [conv_id],
    ).fetchone()[0]

    create_poll(conn, conv_id, "Where?", ["A", "B"])

    record_vote(conn, conv_id, p_id, 1)
    msg = record_vote(conn, conv_id, p_id, 2)
    assert "Changed" in msg

    # Should only have 1 vote total
    count = conn.execute(
        "SELECT COUNT(*) FROM votes WHERE conversation_id = ?", [conv_id]
    ).fetchone()[0]
    assert count == 1

    conn.close()
