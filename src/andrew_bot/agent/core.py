"""AndrewAgent — Claude-powered agentic loop with tool_use.

The agent is proactive: it drives the holiday planning pipeline forward,
uses Telegram polls for voting, and chases people who haven't responded.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import anthropic

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

# Load personality from personality.md at import time
_PERSONALITY_PATH = Path(__file__).parent / "personality.md"
_PERSONALITY = _PERSONALITY_PATH.read_text() if _PERSONALITY_PATH.exists() else ""

# Maximum tool_use turns before forcing a text response
MAX_TURNS = 10


def _build_system_prompt(context: dict[str, Any]) -> str:
    """Build dynamic system prompt with personality + current trip context."""
    parts = [_PERSONALITY]

    parts.append("\n## Current Trip State")

    if context.get("trip_phase"):
        parts.append(f"- **Phase:** {context['trip_phase']}")
    if context.get("phase_goal"):
        parts.append(f"- **Phase goal:** {context['phase_goal']}")
    if context.get("phase_next_action"):
        parts.append(f"- **Your next action:** {context['phase_next_action']}")
    if context.get("trip_name"):
        parts.append(f"- **Trip:** {context['trip_name']}")
    if context.get("participants"):
        names = ", ".join(context["participants"])
        parts.append(f"- **Participants ({context.get('participant_count', '?')}):** {names}")
    if context.get("budget"):
        parts.append(f"- **Group fund:** {context['budget']}")
    if context.get("next_phase"):
        parts.append(f"- **After this phase:** {context['next_phase']}")
    if context.get("options"):
        opts = ", ".join(f"{o['number']}. {o['title']}" for o in context["options"])
        parts.append(f"- **Current options:** {opts}")

    # Add known group preferences
    pref = context.get("preference_summary", {})
    if pref.get("responses_with_prefs", 0) > 0:
        parts.append("\n## Known Group Preferences")
        if pref.get("budget_range"):
            br = pref["budget_range"]
            parts.append(
                f"- Budget range: EUR {br['min']:.0f} – {br['max']:.0f}"
                f" (avg {br['avg']:.0f})"
            )
        if pref.get("location_preferences"):
            parts.append(f"- Location vibes: {', '.join(pref['location_preferences'])}")
        if pref.get("activity_levels"):
            parts.append(f"- Activity levels: {', '.join(pref['activity_levels'])}")
        if pref.get("dietary_needs"):
            parts.append(f"- Dietary needs: {', '.join(pref['dietary_needs'])}")

    parts.append(
        "\n## Key Instructions"
        "\n- After handling the user's message, check if the current phase goal is met. "
        "If yes, use the advance_phase tool immediately."
        "\n- When someone shares preferences (budget, dates, dietary needs), use save_preferences."
        "\n- Use get_preferences before suggesting destinations or accommodation."
        "\n- Don't wait to be asked — you ARE the momentum of this holiday."
        "\n- Keep messages short. You're Andrew, not an essay writer."
    )

    return "\n".join(parts)


def _get_tool_definitions() -> list[dict]:
    """Return all tool definitions for Claude."""
    return [
        {
            "name": "web_search",
            "description": (
                "Search the web for travel destinations, activities, restaurants, "
                "or any travel-related information. Use this to research destinations, "
                "find activities at a location, or answer travel questions."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query about travel, destinations, or activities",
                    }
                },
                "required": ["query"],
            },
        },
        {
            "name": "search_accommodation",
            "description": (
                "Search Airbnb for accommodation at a specific location. "
                "Returns up to 4 listings with prices, descriptions, and URLs. "
                "Use this during the ACCOMMODATION phase."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "City or region to search (e.g. 'Lisbon, Portugal')",
                    },
                    "check_in": {
                        "type": "string",
                        "description": "Check-in date in YYYY-MM-DD format",
                    },
                    "check_out": {
                        "type": "string",
                        "description": "Check-out date in YYYY-MM-DD format",
                    },
                    "guests": {
                        "type": "integer",
                        "description": "Number of guests",
                    },
                    "max_price": {
                        "type": "number",
                        "description": "Maximum price per night in EUR (optional)",
                    },
                },
                "required": ["location", "check_in", "check_out", "guests"],
            },
        },
        {
            "name": "check_balance",
            "description": (
                "Check the shared Wise account balance. "
                "Returns current balances in all currencies. "
                "Use during BOOKING phase to track who's paid."
            ),
            "input_schema": {
                "type": "object",
                "properties": {},
            },
        },
        {
            "name": "send_telegram_poll",
            "description": (
                "Send a native Telegram poll to the group chat. "
                "Use this for voting on destinations (LOCATION phase) "
                "and accommodation options (ACCOMMODATION phase). "
                "Telegram polls are interactive — people tap to vote, "
                "results update in real-time."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "The poll question (max 300 chars)",
                    },
                    "options": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Poll options (2-10 items, each max 100 chars)",
                    },
                },
                "required": ["question", "options"],
            },
        },
        {
            "name": "save_trip_option",
            "description": (
                "Save a destination or accommodation option to the database. "
                "Call this for each option before sending a poll."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "option_number": {
                        "type": "integer",
                        "description": "Option number (1, 2, 3, or 4)",
                    },
                    "title": {
                        "type": "string",
                        "description": "Short title for the option",
                    },
                    "description": {
                        "type": "string",
                        "description": "Description with key details",
                    },
                    "airbnb_url": {
                        "type": "string",
                        "description": "Airbnb listing URL (if accommodation)",
                    },
                    "price_per_night": {
                        "type": "number",
                        "description": "Price per night in EUR",
                    },
                    "total_price": {
                        "type": "number",
                        "description": "Total price for the stay in EUR",
                    },
                },
                "required": ["option_number", "title"],
            },
        },
        {
            "name": "advance_phase",
            "description": (
                "Move the trip to the next phase in the pipeline. "
                "Call this when the current phase goal is achieved. "
                "Phases: idle → dates → location → accommodation → booking → activities → confirmed"
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "target_phase": {
                        "type": "string",
                        "enum": [
                            "dates", "location", "accommodation",
                            "booking", "activities", "confirmed",
                        ],
                        "description": "The phase to advance to",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Why we're moving to this phase",
                    },
                },
                "required": ["target_phase"],
            },
        },
        {
            "name": "send_reminder",
            "description": (
                "Check who hasn't responded/voted/paid and return their names. "
                "Use this to know who to chase."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "reminder_type": {
                        "type": "string",
                        "enum": ["vote", "payment"],
                        "description": "What to remind about",
                    },
                },
                "required": ["reminder_type"],
            },
        },
        {
            "name": "save_preferences",
            "description": (
                "Save a participant's stated preferences for the trip. "
                "Call this whenever someone shares what they want — budget, dates, "
                "dietary needs, activity level, location preference, or anything else. "
                "This persists across conversations so Andrew remembers for next time."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "participant_name": {
                        "type": "string",
                        "description": "Display name of the person whose preferences to save",
                    },
                    "preferences": {
                        "type": "object",
                        "description": (
                            "Key-value pairs of preferences. Common keys: "
                            "budget_min, budget_max, available_dates, dietary_needs, "
                            "location_pref, activity_level. Any key is valid."
                        ),
                    },
                },
                "required": ["participant_name", "preferences"],
            },
        },
        {
            "name": "get_preferences",
            "description": (
                "Get a summary of all participants' known preferences for this trip. "
                "Returns budget ranges, location preferences, dietary needs, and activity "
                "levels across the group. Use this to make informed suggestions about "
                "destinations, accommodation, and activities."
            ),
            "input_schema": {
                "type": "object",
                "properties": {},
            },
        },
        {
            "name": "search_emails",
            "description": (
                "Search the bot's Gmail inbox for recent messages. "
                "Use this to check for booking confirmations, vendor receipts, "
                "or any travel-related email. Uses Auth0 Token Vault to securely "
                "access the Google account."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Gmail search query. Examples: 'booking confirmation', "
                            "'from:airbnb.com', 'subject:lisbon'. Empty for most recent."
                        ),
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Max number of emails to return (default 5)",
                    },
                },
                "required": [],
            },
        },
        {
            "name": "create_calendar_event",
            "description": (
                "Create a Google Calendar event for the booked trip. "
                "Uses Auth0 Token Vault to securely access Google Calendar API. "
                "Call this when the trip is confirmed (BOOKING or CONFIRMED phase) "
                "to add the trip dates to everyone's calendar."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "Event title (e.g. 'Summer 2026 — Amalfi Coast')",
                    },
                    "location": {
                        "type": "string",
                        "description": "Destination (e.g. 'Amalfi, Italy')",
                    },
                    "check_in": {
                        "type": "string",
                        "description": "Start date YYYY-MM-DD",
                    },
                    "check_out": {
                        "type": "string",
                        "description": "End date YYYY-MM-DD",
                    },
                    "description": {
                        "type": "string",
                        "description": "Details (accommodation link, itinerary)",
                    },
                },
                "required": ["summary", "location", "check_in", "check_out"],
            },
        },
    ]


def _build_messages_from_history(
    message_history: list | None,
    conversation_summary: str | None,
    from_number: str,
    user_message: str,
) -> list[dict]:
    """Build the messages array from history + current message.

    Handles Claude API's strict user/assistant alternation by collapsing
    consecutive same-role messages (common in group chats where multiple
    users message before Andrew responds).
    """
    messages: list[dict] = []

    # If we have a conversation summary, include it as the first user context
    if conversation_summary:
        messages.append({
            "role": "user",
            "content": f"[Conversation summary so far]: {conversation_summary}",
        })
        messages.append({
            "role": "assistant",
            "content": "Got it, I have the context. What's the latest?",
        })

    # Add recent message history
    if message_history:
        for msg in message_history:
            role = msg.role
            if role == "user":
                content = f"[Message from {msg.sender_name}]: {msg.body}"
            else:
                content = msg.body

            # Collapse consecutive same-role messages
            if messages and messages[-1]["role"] == role:
                messages[-1]["content"] += f"\n{content}"
            else:
                messages.append({"role": role, "content": content})

    # Append the current message
    current = f"[Message from {from_number}]: {user_message}"
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"] += f"\n{current}"
    else:
        messages.append({"role": "user", "content": current})

    # Ensure messages start with user role (Claude API requirement)
    if messages and messages[0]["role"] != "user":
        messages.insert(0, {"role": "user", "content": "[conversation start]"})

    return messages


async def summarize_messages(
    messages_to_summarize: list,
    existing_summary: str | None = None,
) -> str:
    """Summarize older messages into a rolling conversation summary using Haiku."""
    settings = get_settings()
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    lines = []
    for msg in messages_to_summarize:
        if msg.role == "user":
            lines.append(f"{msg.sender_name}: {msg.body}")
        else:
            lines.append(f"Andrew: {msg.body}")
    chat_text = "\n".join(lines)

    prompt_parts = []
    if existing_summary:
        prompt_parts.append(f"Previous summary: {existing_summary}\n\nNew messages:")
    prompt_parts.append(chat_text)

    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=300,
        system=(
            "Summarize this group holiday planning chat in 2-3 sentences. "
            "Focus on: decisions made, preferences stated, current planning phase, "
            "and any action items. Be concise."
        ),
        messages=[{"role": "user", "content": "\n".join(prompt_parts)}],
    )
    return response.content[0].text


async def run_agent(
    user_message: str,
    from_number: str,
    context: dict[str, Any] | None = None,
    tool_executor: Any = None,
    message_history: list | None = None,
    conversation_summary: str | None = None,
) -> str:
    """Run the Andrew agent loop. Returns the final text response.

    Args:
        user_message: The inbound message text.
        from_number: Sender's name or identifier.
        context: Trip state (phase, participants, budget, etc.).
        tool_executor: Callable(tool_name, tool_input) -> tool_result.
                       If None, tools return placeholder results.
        message_history: Recent ChatMessage objects for conversation context.
        conversation_summary: Rolling summary of older conversation.
    """
    settings = get_settings()
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    system_prompt = _build_system_prompt(context or {})
    messages = _build_messages_from_history(
        message_history, conversation_summary, from_number, user_message
    )

    for turn in range(MAX_TURNS):
        response = client.messages.create(
            model=settings.claude_model,
            max_tokens=2048,
            system=system_prompt,
            tools=_get_tool_definitions(),
            messages=messages,
        )

        # If stop_reason is "end_turn", return the text
        if response.stop_reason == "end_turn":
            text_parts = [
                block.text for block in response.content if block.type == "text"
            ]
            return "\n".join(text_parts) if text_parts else ""

        # If stop_reason is "tool_use", execute tools and continue
        if response.stop_reason == "tool_use":
            # Add assistant's response (with tool_use blocks) to messages
            messages.append({"role": "assistant", "content": response.content})

            # Execute each tool call
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    logger.info(
                        "Tool call: %s(%s)", block.name, json.dumps(block.input)[:200]
                    )
                    if tool_executor:
                        result = await tool_executor(block.name, block.input)
                    else:
                        result = {"status": "ok", "message": "Tool not connected yet"}

                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result)
                            if isinstance(result, dict)
                            else str(result),
                        }
                    )

            messages.append({"role": "user", "content": tool_results})
            continue

        # Unexpected stop reason — return whatever text we have
        text_parts = [block.text for block in response.content if block.type == "text"]
        return "\n".join(text_parts) if text_parts else "Something went wrong, mate."

    # Hit max turns — return last text
    return "Alright, I've been thinking too hard. Let me get back to you."
