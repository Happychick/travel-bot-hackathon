"""Google Calendar integration — create trip events via Token Vault."""

from __future__ import annotations

import logging
from datetime import datetime

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from andrew_bot.auth.token_vault import get_google_token

logger = logging.getLogger(__name__)


def create_trip_event(
    summary: str,
    location: str,
    check_in: str,
    check_out: str,
    description: str = "",
    attendee_emails: list[str] | None = None,
) -> dict:
    """Create a Google Calendar event for the booked trip.

    Uses Token Vault to get a fresh Google access token.

    Args:
        summary: Event title (e.g. "Summer 2026 — Amalfi Coast")
        location: Destination (e.g. "Amalfi, Italy")
        check_in: Start date YYYY-MM-DD
        check_out: End date YYYY-MM-DD
        description: Extra details (accommodation link, itinerary summary)
        attendee_emails: Optional list of emails to invite

    Returns:
        Dict with event_id, link, and status.
    """
    try:
        access_token = get_google_token()
    except Exception as e:
        logger.error("Failed to get Google token: %s", e)
        return {
            "error": (
                "Google not connected via Token Vault. "
                "Admin needs to complete /auth/login first."
            )
        }

    creds = Credentials(token=access_token)
    service = build("calendar", "v3", credentials=creds)

    event_body = {
        "summary": summary,
        "location": location,
        "description": description,
        "start": {
            "date": check_in,  # all-day event
        },
        "end": {
            "date": check_out,
        },
    }

    if attendee_emails:
        event_body["attendees"] = [{"email": e} for e in attendee_emails]

    event = (
        service.events()
        .insert(calendarId="primary", body=event_body, sendUpdates="all")
        .execute()
    )

    logger.info("Created calendar event: %s (%s)", event["id"], event.get("htmlLink"))
    return {
        "status": "created",
        "event_id": event["id"],
        "link": event.get("htmlLink", ""),
        "summary": summary,
        "dates": f"{check_in} to {check_out}",
    }
