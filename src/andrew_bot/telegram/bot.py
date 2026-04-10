"""Telegram bot — group chat integration with native polls and inline keyboards.

This is the hackathon messaging layer. The WhatsApp module (whatsapp/) is kept
for production use later via Meta Business API.
"""

from __future__ import annotations

import logging
from pathlib import Path

from telegram import (
    Bot,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PollAnswerHandler,
    filters,
)

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

# Track active polls: poll_id -> {conversation_id, question, options}
_active_polls: dict[str, dict] = {}


def _display_name(update) -> str:
    """Return the participant display name, respecting demo mode."""
    settings = get_settings()
    if settings.demo_mode:
        return settings.demo_participant_name
    return update.effective_user.first_name or "Unknown"


async def _process_message(
    text: str, from_user: str, chat_id: int, bot: Bot | None = None
) -> str:
    """Process a message through the agent and return the response."""
    from andrew_bot.agent.core import run_agent, summarize_messages
    from andrew_bot.agent.flows import (
        find_or_create_conversation,
        get_trip_context,
    )
    from andrew_bot.storage.database import init_db
    from andrew_bot.storage.models import ChatMessage
    from andrew_bot.storage.queries import (
        get_message_count,
        get_recent_messages,
        insert_chat_message,
        update_conversation_summary,
    )
    from andrew_bot.tools.executor import ToolExecutor

    settings = get_settings()
    conn = init_db(settings.db_path)
    try:
        # Use chat_id as the identifier (group-aware)
        conversation_id = find_or_create_conversation(conn, str(chat_id))

        # Store the incoming user message
        insert_chat_message(conn, ChatMessage(
            conversation_id=conversation_id,
            sender_name=from_user,
            role="user",
            body=text,
        ))

        # Load conversation context
        context = get_trip_context(conn, conversation_id)

        # Load recent messages for agent context
        recent_messages = get_recent_messages(conn, conversation_id, limit=6)

        # Get conversation summary (rolling summary of older messages)
        from andrew_bot.storage.queries import get_conversation
        conv = get_conversation(conn, conversation_id)
        conversation_summary = conv.summary if conv and conv.summary else None

        # Rolling summary: if we have more than 6 messages, summarize older ones
        total_count = get_message_count(conn, conversation_id)
        if total_count > 6:
            try:
                # Get the messages that are beyond our recent window
                all_older = conn.execute(
                    "SELECT id, conversation_id, sender_name, role, body, platform, created_at "
                    "FROM chat_messages WHERE conversation_id = ? "
                    "ORDER BY created_at DESC LIMIT ? OFFSET 6",
                    [conversation_id, 10],
                ).fetchall()
                if all_older:
                    older_msgs = [
                        ChatMessage(
                            id=r[0], conversation_id=r[1], sender_name=r[2],
                            role=r[3], body=r[4], platform=r[5], created_at=r[6],
                        )
                        for r in reversed(all_older)
                    ]
                    new_summary = await summarize_messages(
                        older_msgs, existing_summary=conversation_summary
                    )
                    update_conversation_summary(conn, conversation_id, new_summary)
                    conversation_summary = new_summary
            except Exception as e:
                logger.warning("Summary generation failed (non-fatal): %s", e)

        # Pass bot + chat_id so tools can send polls directly
        executor = ToolExecutor(
            conn=conn,
            conversation_id=conversation_id,
            chat_id=chat_id,
            telegram_bot=bot,
        )

        response_text = await run_agent(
            user_message=text,
            from_number=from_user,
            context=context,
            tool_executor=executor,
            message_history=recent_messages,
            conversation_summary=conversation_summary,
        )

        # Store Andrew's response
        if response_text:
            insert_chat_message(conn, ChatMessage(
                conversation_id=conversation_id,
                sender_name="Andrew",
                role="assistant",
                body=response_text,
            ))

        return response_text or ""

    except Exception as e:
        logger.exception("Failed to process message from %s: %s", from_user, e)
        return "Something went wrong on my end. Give me a sec and try again."
    finally:
        conn.close()


# ── Handlers ─────────────────────────────────────────────────────


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    await update.message.reply_text(
        "Oi oi! I'm Andrew, your travel concierge. 🏖️\n\n"
        "Add me to your group chat and say 'let's plan a trip!' to get started.\n\n"
        "I'll help you pick a destination, find accommodation, "
        "manage the budget, and plan activities. "
        "And yes, I will find the best phallic art sculptures nearby. You're welcome."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    await update.message.reply_text(
        "*Andrew's Commands:*\n\n"
        "/start — Wake me up\n"
        "/plan — Start planning a new trip\n"
        "/status — Check trip status\n"
        "/balance — Check the group fund\n"
        "/vote — Start a vote on current options\n"
        "/remind — Nudge the slackers\n"
        "/reset — Archive current trip and start fresh\n"
        "/help — This message\n\n"
        "Or just chat with me — I'm always listening. 👀",
        parse_mode="Markdown",
    )


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /reset — archive current conversation so Andrew starts fresh.

    Historical data (past trips, learned preferences) stays in the DB;
    only the current conversation's working memory is retired. The next
    message creates a new conversation.
    """
    from andrew_bot.agent.flows import find_or_create_conversation
    from andrew_bot.storage.database import init_db
    from andrew_bot.storage.queries import update_conversation_phase

    settings = get_settings()
    conn = init_db(settings.db_path)
    try:
        chat_id = update.effective_chat.id
        conv_id = find_or_create_conversation(conn, str(chat_id))
        # Mark as confirmed → find_or_create will make a new conversation next time
        update_conversation_phase(conn, conv_id, "confirmed")
        logger.info("Reset conversation %d for chat %d", conv_id, chat_id)
    finally:
        conn.close()

    await update.message.reply_text(
        "Fresh slate. Previous trip is in the archive — preferences stay. "
        "What are we planning? :)"
    )


async def plan_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /plan — kickstart trip planning."""
    response = await _process_message(
        "let's plan a trip!",
        _display_name(update),
        update.effective_chat.id,
        bot=context.bot,
    )
    if response:
        await update.message.reply_text(response)


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /status — check trip phase."""
    response = await _process_message(
        "what's the trip status?",
        _display_name(update),
        update.effective_chat.id,
        bot=context.bot,
    )
    if response:
        await update.message.reply_text(response)


async def balance_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /balance — check group fund."""
    response = await _process_message(
        "check the balance",
        _display_name(update),
        update.effective_chat.id,
        bot=context.bot,
    )
    if response:
        await update.message.reply_text(response)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle any text message in the group or DM."""
    if not update.message or not update.message.text:
        return

    text = update.message.text
    user_name = _display_name(update)
    chat_id = update.effective_chat.id

    # In group chats, Andrew sees everything and decides whether to respond.
    # The agent's personality handles when to stay quiet vs speak up.
    if update.effective_chat.type in ("group", "supergroup"):
        bot_username = context.bot.username
        # Strip the @mention from the text if present
        if bot_username:
            text = text.replace(f"@{bot_username}", "").strip()

    response = await _process_message(text, user_name, chat_id, bot=context.bot)
    if response:
        await update.message.reply_text(response)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline keyboard button presses."""
    query = update.callback_query
    await query.answer()

    # Process the button press as a message
    user_name = _display_name(update)
    chat_id = update.effective_chat.id

    response = await _process_message(query.data, user_name, chat_id, bot=context.bot)
    if response:
        await query.edit_message_text(text=response)


async def handle_poll_answer(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle when someone answers a Telegram poll."""
    answer = update.poll_answer
    poll_id = answer.poll_id
    user = answer.user

    poll_info = _active_polls.get(poll_id)
    if not poll_info:
        return

    chosen = [poll_info["options"][i] for i in answer.option_ids]
    logger.info(
        "Poll answer from %s: %s (poll: %s)",
        user.first_name,
        chosen,
        poll_info["question"],
    )

    # Record the vote in the database
    from andrew_bot.storage.database import init_db
    from andrew_bot.tools.voting import record_vote

    settings = get_settings()
    conn = init_db(settings.db_path)
    try:
        if answer.option_ids:
            # Use the first selected option (single-choice poll)
            option_number = answer.option_ids[0] + 1  # 1-indexed
            record_vote(
                conn,
                poll_info["conversation_id"],
                participant_id=0,  # TODO: resolve from user.id
                option_number=option_number,
            )
    finally:
        conn.close()


# ── Telegram-native messaging helpers ────────────────────────────


async def send_poll_to_chat(
    bot: Bot,
    chat_id: int,
    question: str,
    options: list[str],
    conversation_id: int,
) -> str:
    """Send a native Telegram poll to a chat.

    Returns the poll message_id.
    """
    message = await bot.send_poll(
        chat_id=chat_id,
        question=question,
        options=options,
        is_anonymous=False,  # We want to know who voted
        allows_multiple_answers=False,
    )

    # Track the poll
    _active_polls[message.poll.id] = {
        "conversation_id": conversation_id,
        "question": question,
        "options": options,
    }

    logger.info("Sent poll to chat %d: %s", chat_id, question)
    return str(message.message_id)


async def send_buttons_to_chat(
    bot: Bot,
    chat_id: int,
    text: str,
    buttons: list[tuple[str, str]],
) -> int:
    """Send a message with inline keyboard buttons.

    Args:
        bot: Telegram Bot instance
        chat_id: Target chat
        text: Message text
        buttons: List of (label, callback_data) tuples

    Returns:
        Message ID.
    """
    keyboard = [
        [InlineKeyboardButton(label, callback_data=data)]
        for label, data in buttons
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    message = await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup,
    )
    return message.message_id


# ── Proactive daily check ────────────────────────────────────────


async def _daily_goal_check(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Andrew's daily wake-up — checks goals and messages the group if needed.

    Runs as a recurring job. If any goals are overdue or at risk,
    Andrew sends a proactive message to the group.
    """
    from andrew_bot.agent.goals import GoalTracker, sync_goals_from_db
    from andrew_bot.storage.database import init_db

    settings = get_settings()
    conn = init_db(settings.db_path)

    try:
        # Find active conversations
        rows = conn.execute(
            "SELECT id FROM conversations WHERE phase != 'confirmed' AND phase != 'idle'"
        ).fetchall()

        for (conv_id,) in rows:
            tracker = GoalTracker.for_year(2026)
            tracker = sync_goals_from_db(conn, conv_id, tracker)

            # Only message if something needs attention
            overdue = tracker.overdue_goals
            at_risk = tracker.at_risk_goals
            current = tracker.current_goal

            if not (overdue or at_risk):
                continue

            # Find the chat_id for this conversation
            participant = conn.execute(
                "SELECT whatsapp_number FROM participants "
                "WHERE conversation_id = ? LIMIT 1",
                [conv_id],
            ).fetchone()

            if not participant:
                continue

            chat_id = participant[0]  # we store chat_id as whatsapp_number

            # Generate a proactive message through the agent
            try:
                chat_id_int = int(chat_id)
            except ValueError:
                continue

            briefing = tracker.get_briefing()
            response = await _process_message(
                text=f"[DAILY CHECK] {briefing}\nSend a brief, Andrew-style update to the group about what needs to happen.",
                from_user="Andrew (internal)",
                chat_id=chat_id_int,
                bot=context.bot,
            )

            if response:
                await context.bot.send_message(chat_id=chat_id_int, text=response)
                logger.info("Sent daily goal check to chat %s", chat_id)

    except Exception:
        logger.exception("Daily goal check failed")
    finally:
        conn.close()


# ── App builder ──────────────────────────────────────────────────


def create_telegram_app() -> Application:
    """Build and configure the Telegram bot application."""
    settings = get_settings()

    if not settings.telegram_bot_token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN not set. "
            "Talk to @BotFather on Telegram to create a bot."
        )

    # Ensure data directory exists
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)

    # Initialize database
    from andrew_bot.storage.database import init_db
    conn = init_db(settings.db_path)
    conn.close()

    app = Application.builder().token(settings.telegram_bot_token).build()

    # Register handlers
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("plan", plan_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("balance", balance_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(PollAnswerHandler(handle_poll_answer))
    # Message handler last — catches everything else
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Schedule daily goal check (every day at 9am)
    # For the hackathon demo, also run every 2 hours so it's visible
    if app.job_queue:
        app.job_queue.run_repeating(
            _daily_goal_check,
            interval=7200,  # every 2 hours
            first=30,  # first check 30 seconds after startup
        )
        logger.info("Daily goal check scheduled (every 2 hours)")

    logger.info("Telegram bot configured with %d handlers", len(app.handlers[0]))
    return app
