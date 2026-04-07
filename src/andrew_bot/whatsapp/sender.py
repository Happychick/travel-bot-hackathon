"""Outbound WhatsApp messaging via Twilio REST API with interactive messages."""

from __future__ import annotations

import json
import logging

from twilio.rest import Client

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

# WhatsApp message body limit
MAX_MESSAGE_LENGTH = 1600


def _get_client() -> Client:
    """Get a Twilio client."""
    settings = get_settings()
    return Client(settings.twilio_account_sid, settings.twilio_auth_token)


def _chunk_message(body: str, max_length: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """
    Split a message into chunks that fit WhatsApp's size limit.

    Splits on newline boundaries when possible, falls back to hard cut.
    Each chunk gets a (1/N) prefix when there are multiple parts.
    """
    if len(body) <= max_length:
        return [body]

    chunks: list[str] = []
    remaining = body

    while remaining:
        if len(remaining) <= max_length:
            chunks.append(remaining)
            break

        # Try to split at last newline within limit
        cut_point = remaining[:max_length].rfind("\n")
        if cut_point <= 0:
            # No newline found, try space
            cut_point = remaining[:max_length].rfind(" ")
        if cut_point <= 0:
            # Hard cut
            cut_point = max_length

        chunks.append(remaining[:cut_point])
        remaining = remaining[cut_point:].lstrip("\n")

    # Add part numbers if multiple chunks
    if len(chunks) > 1:
        total = len(chunks)
        chunks = [f"({i + 1}/{total}) {chunk}" for i, chunk in enumerate(chunks)]

    return chunks


def send_message(to: str, body: str) -> list[str]:
    """
    Send a WhatsApp message via Twilio. Chunks long messages.

    Args:
        to: Recipient in format "whatsapp:+1234567890"
        body: Message text (will be chunked if > 1600 chars)

    Returns:
        List of Twilio message SIDs for each sent chunk.
    """
    settings = get_settings()
    client = _get_client()

    chunks = _chunk_message(body)
    sids: list[str] = []

    for chunk in chunks:
        message = client.messages.create(
            from_=settings.twilio_whatsapp_from,
            to=to,
            body=chunk,
        )
        sids.append(message.sid)
        logger.info("Sent message %s to %s (%d chars)", message.sid, to, len(chunk))

    return sids


def send_interactive_buttons(
    to: str,
    body: str,
    buttons: list[str],
) -> str:
    """Send a WhatsApp message with quick-reply buttons (max 3).

    Uses Twilio's interactive message format for in-session messages.
    Buttons appear as tappable options below the message.

    Args:
        to: Recipient in format "whatsapp:+1234567890"
        body: Message text shown above the buttons
        buttons: List of button labels (max 3, each max 20 chars)

    Returns:
        Twilio message SID.
    """
    settings = get_settings()
    client = _get_client()

    # WhatsApp allows max 3 quick-reply buttons
    buttons = buttons[:3]

    # Build interactive message payload
    interactive = {
        "type": "button",
        "body": {"text": body},
        "action": {
            "buttons": [
                {
                    "type": "reply",
                    "reply": {
                        "id": f"btn_{i}",
                        "title": btn[:20],  # WhatsApp 20-char limit
                    },
                }
                for i, btn in enumerate(buttons)
            ]
        },
    }

    message = client.messages.create(
        from_=settings.twilio_whatsapp_from,
        to=to,
        content_sid=None,  # not using templates
        body=None,
        persistent_action=[
            json.dumps({"type": "interactive", "interactive": interactive})
        ],
    )
    logger.info("Sent interactive buttons to %s: %s", to, [b[:20] for b in buttons])
    return message.sid


def send_interactive_list(
    to: str,
    body: str,
    button_text: str,
    sections: list[dict],
) -> str:
    """Send a WhatsApp list message with selectable options (max 10).

    Great for voting on accommodation, choosing activities, etc.

    Args:
        to: Recipient in format "whatsapp:+1234567890"
        body: Message text shown above the list
        button_text: Text on the button that opens the list (max 20 chars)
        sections: List of sections, each with 'title' and 'rows'.
                  Each row has 'id', 'title' (max 24 chars), and optional 'description'.

    Returns:
        Twilio message SID.
    """
    settings = get_settings()
    client = _get_client()

    interactive = {
        "type": "list",
        "body": {"text": body},
        "action": {
            "button": button_text[:20],
            "sections": sections,
        },
    }

    message = client.messages.create(
        from_=settings.twilio_whatsapp_from,
        to=to,
        persistent_action=[
            json.dumps({"type": "interactive", "interactive": interactive})
        ],
    )
    logger.info("Sent interactive list to %s with %d sections", to, len(sections))
    return message.sid


def send_poll(
    to: str,
    question: str,
    options: list[str],
) -> str:
    """Send a poll-style message. Uses buttons for 2-3 options, list for 4+.

    This is the main function the agent should use for voting and preferences.

    Args:
        to: Recipient in format "whatsapp:+1234567890"
        question: Poll question
        options: List of option labels

    Returns:
        Twilio message SID, or falls back to plain text message SID.
    """
    try:
        if len(options) <= 3:
            return send_interactive_buttons(to=to, body=question, buttons=options)
        else:
            # Use list message for 4+ options
            rows = [
                {"id": f"opt_{i}", "title": opt[:24]}
                for i, opt in enumerate(options)
            ]
            return send_interactive_list(
                to=to,
                body=question,
                button_text="See options",
                sections=[{"title": "Options", "rows": rows}],
            )
    except Exception as e:
        # Fallback to plain text if interactive messages fail
        # (e.g. sandbox limitations)
        logger.warning("Interactive message failed, falling back to text: %s", e)
        numbered = "\n".join(f"{i + 1}. {opt}" for i, opt in enumerate(options))
        fallback = f"*{question}*\n\n{numbered}\n\nReply with the number of your choice!"
        sids = send_message(to=to, body=fallback)
        return sids[0] if sids else ""
