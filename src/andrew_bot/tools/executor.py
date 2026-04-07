"""Tool executor — dispatches agent tool calls to actual implementations."""

from __future__ import annotations

import logging
from typing import Any

import duckdb

from andrew_bot.tools.accommodation import search_accommodation
from andrew_bot.tools.activities import web_search
from andrew_bot.tools.banking import get_balance_summary

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes tool calls from the agent, routing to the right implementation.

    Holds a reference to the Telegram chat_id and bot so it can send polls
    directly to the group chat.
    """

    def __init__(
        self,
        conn: duckdb.DuckDBPyConnection,
        conversation_id: int | None = None,
        chat_id: int | None = None,
        telegram_bot: Any = None,
    ):
        self.conn = conn
        self.conversation_id = conversation_id
        self.chat_id = chat_id
        self.telegram_bot = telegram_bot

    async def __call__(self, tool_name: str, tool_input: dict[str, Any]) -> Any:
        """Dispatch a tool call. Returns the result dict/string."""
        try:
            return await self._dispatch(tool_name, tool_input)
        except Exception as e:
            logger.error("Tool %s failed: %s", tool_name, e)
            return {"error": str(e)}

    async def _dispatch(self, name: str, inp: dict[str, Any]) -> Any:
        if name == "web_search":
            return web_search(inp["query"])

        if name == "search_accommodation":
            return await search_accommodation(
                location=inp["location"],
                check_in=inp["check_in"],
                check_out=inp["check_out"],
                guests=inp["guests"],
                max_price=inp.get("max_price"),
            )

        if name == "check_balance":
            return get_balance_summary()

        if name == "send_telegram_poll":
            return await self._send_telegram_poll(
                inp["question"], inp["options"]
            )

        if name == "save_trip_option":
            if not self.conversation_id:
                return {"error": "No active conversation"}
            self.conn.execute(
                """
                INSERT INTO trip_options
                    (conversation_id, option_number, title, description, airbnb_url,
                     price_per_night, total_price)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    self.conversation_id,
                    inp["option_number"],
                    inp["title"],
                    inp.get("description", ""),
                    inp.get("airbnb_url", ""),
                    inp.get("price_per_night"),
                    inp.get("total_price"),
                ],
            )
            return {"saved": True, "option": inp["title"]}

        if name == "advance_phase":
            return self._advance_phase(inp["target_phase"], inp.get("reason", ""))

        if name == "send_reminder":
            return self._get_reminder_info(inp["reminder_type"])

        if name == "save_preferences":
            return self._save_preferences(
                inp["participant_name"], inp["preferences"]
            )

        if name == "get_preferences":
            return self._get_preferences()

        if name == "search_emails":
            from andrew_bot.tools.gmail import search_recent_emails

            return search_recent_emails(
                query=inp.get("query", ""),
                max_results=inp.get("max_results", 5),
            )

        if name == "create_calendar_event":
            from andrew_bot.tools.calendar import create_trip_event

            return create_trip_event(
                summary=inp["summary"],
                location=inp["location"],
                check_in=inp["check_in"],
                check_out=inp["check_out"],
                description=inp.get("description", ""),
            )

        return {"error": f"Unknown tool: {name}"}

    async def _send_telegram_poll(self, question: str, options: list[str]) -> dict:
        """Send a native Telegram poll to the group chat."""
        if not self.telegram_bot or not self.chat_id:
            # Fallback: return poll as text for the agent to include in response
            return {
                "status": "poll_created_as_text",
                "message": (
                    "Telegram bot not available. "
                    "Include the poll in your text response instead."
                ),
                "question": question,
                "options": options,
            }

        from andrew_bot.telegram.bot import send_poll_to_chat

        try:
            msg_id = await send_poll_to_chat(
                bot=self.telegram_bot,
                chat_id=self.chat_id,
                question=question,
                options=options,
                conversation_id=self.conversation_id or 0,
            )
            return {
                "status": "poll_sent",
                "message_id": msg_id,
                "question": question,
                "options": options,
            }
        except Exception as e:
            logger.error("Failed to send Telegram poll: %s", e)
            return {"error": f"Poll failed: {e}", "question": question, "options": options}

    def _advance_phase(self, target_phase: str, reason: str) -> dict:
        """Advance the trip to a new phase."""
        if not self.conversation_id:
            return {"error": "No active conversation"}

        from andrew_bot.agent.flows import TripPhase, advance_phase

        try:
            target = TripPhase(target_phase)
        except ValueError:
            return {"error": f"Invalid phase: {target_phase}"}

        success, message = advance_phase(self.conn, self.conversation_id, target)
        if success:
            return {
                "status": "advanced",
                "new_phase": target_phase,
                "reason": reason,
                "next_action": target.next_action,
            }
        return {"error": message}

    def _get_reminder_info(self, reminder_type: str) -> dict:
        """Get info about who needs reminding."""
        if not self.conversation_id:
            return {"error": "No active conversation"}

        participants = self.conn.execute(
            "SELECT whatsapp_number, display_name FROM participants "
            "WHERE conversation_id = ?",
            [self.conversation_id],
        ).fetchall()

        if reminder_type == "vote":
            voted = self.conn.execute(
                "SELECT DISTINCT p.whatsapp_number FROM votes v "
                "JOIN participants p ON p.id = v.participant_id "
                "WHERE v.conversation_id = ?",
                [self.conversation_id],
            ).fetchall()
            voted_numbers = {r[0] for r in voted}
            missing = [
                p[1] or p[0] for p in participants if p[0] not in voted_numbers
            ]
            return {"reminder_type": "vote", "missing": missing}

        if reminder_type == "payment":
            return {
                "reminder_type": "payment",
                "message": (
                    "Check the Wise balance to see current total. "
                    "Compare against expected amount to find who hasn't paid."
                ),
                "all_participants": [p[1] or p[0] for p in participants],
            }

        return {"error": f"Unknown reminder type: {reminder_type}"}

    def _save_preferences(self, participant_name: str, preferences: dict) -> dict:
        """Save a participant's preferences."""
        if not self.conversation_id:
            return {"error": "No active conversation"}

        from andrew_bot.agent.memory import update_learned_preferences

        # Look up participant by display_name (case-insensitive)
        row = self.conn.execute(
            "SELECT id, display_name FROM participants "
            "WHERE conversation_id = ? AND LOWER(display_name) = LOWER(?)",
            [self.conversation_id, participant_name],
        ).fetchone()

        if not row:
            # Try partial match
            row = self.conn.execute(
                "SELECT id, display_name FROM participants "
                "WHERE conversation_id = ? AND LOWER(display_name) LIKE LOWER(?)",
                [self.conversation_id, f"%{participant_name}%"],
            ).fetchone()

        if not row:
            return {
                "error": f"Participant '{participant_name}' not found",
                "hint": "Check the participant list in the system prompt",
            }

        merged = update_learned_preferences(self.conn, row[0], preferences)
        return {
            "saved": True,
            "participant": row[1],
            "preferences": merged,
        }

    def _get_preferences(self) -> dict:
        """Get group preference summary."""
        if not self.conversation_id:
            return {"error": "No active conversation"}

        from andrew_bot.agent.memory import get_group_preference_summary

        return get_group_preference_summary(self.conn, self.conversation_id)
