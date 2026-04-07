"""Gmail integration — read recent inbox messages via Token Vault."""

from __future__ import annotations

import base64
import logging

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from andrew_bot.auth.token_vault import get_google_token

logger = logging.getLogger(__name__)


def search_recent_emails(query: str = "", max_results: int = 5) -> dict:
    """Search the bot's Gmail inbox for recent messages.

    Uses Token Vault to get a fresh Google access token.

    Args:
        query: Gmail search query (e.g. "booking confirmation",
               "from:airbnb.com", "subject:lisbon"). Empty = most recent.
        max_results: Max messages to return (default 5).

    Returns:
        Dict with "emails" list — each entry has subject, from, snippet, id.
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
    service = build("gmail", "v1", credentials=creds)

    try:
        list_resp = (
            service.users()
            .messages()
            .list(userId="me", q=query or None, maxResults=max_results)
            .execute()
        )
    except Exception as e:
        logger.error("Gmail list failed: %s", e)
        return {"error": f"Gmail API error: {e}"}

    message_refs = list_resp.get("messages", [])
    if not message_refs:
        return {"emails": [], "query": query, "message": "No matching emails"}

    emails: list[dict] = []
    for ref in message_refs:
        try:
            msg = (
                service.users()
                .messages()
                .get(
                    userId="me",
                    id=ref["id"],
                    format="metadata",
                    metadataHeaders=["Subject", "From", "Date"],
                )
                .execute()
            )
        except Exception as e:
            logger.warning("Gmail get failed for %s: %s", ref["id"], e)
            continue

        headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
        emails.append({
            "id": msg.get("id"),
            "subject": headers.get("Subject", "(no subject)"),
            "from": headers.get("From", "(unknown)"),
            "date": headers.get("Date", ""),
            "snippet": msg.get("snippet", "")[:200],
        })

    logger.info("Gmail search '%s' returned %d emails", query, len(emails))
    return {"query": query, "emails": emails, "count": len(emails)}
