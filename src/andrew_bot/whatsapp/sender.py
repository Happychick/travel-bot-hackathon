"""Outbound WhatsApp messaging via Twilio REST API."""

from __future__ import annotations

import logging

from twilio.rest import Client

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

# WhatsApp message body limit
MAX_MESSAGE_LENGTH = 1600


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
        chunks = [f"({i+1}/{total}) {chunk}" for i, chunk in enumerate(chunks)]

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
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)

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
