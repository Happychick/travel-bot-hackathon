"""Google Sheets preferences reader — uses Token Vault for Google API access."""

from __future__ import annotations

import logging

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from andrew_bot.auth.token_vault import get_google_token
from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)


def get_preferences() -> list[dict]:
    """Read travel preferences from the Google Sheet.

    Expects columns: Name, Budget Min, Budget Max, Location Preference,
    Activity Level, Available Dates, Dietary Needs.

    Returns list of dicts, one per respondent.
    """
    settings = get_settings()
    if not settings.google_sheets_spreadsheet_id:
        return [{"error": "GOOGLE_SHEETS_SPREADSHEET_ID not configured"}]

    # Get fresh Google token via Token Vault
    access_token = get_google_token()
    creds = Credentials(token=access_token)

    service = build("sheets", "v4", credentials=creds)
    sheet = service.spreadsheets()

    # Read all data from first sheet
    result = (
        sheet.values()
        .get(
            spreadsheetId=settings.google_sheets_spreadsheet_id,
            range="A1:G100",
        )
        .execute()
    )

    rows = result.get("values", [])
    if len(rows) < 2:
        return [{"message": "No responses yet"}]

    headers = [h.strip().lower().replace(" ", "_") for h in rows[0]]
    preferences = []
    for row in rows[1:]:
        # Pad row to match headers length
        padded = row + [""] * (len(headers) - len(row))
        preferences.append(dict(zip(headers, padded)))

    logger.info("Read %d preference responses from Google Sheets", len(preferences))
    return preferences
