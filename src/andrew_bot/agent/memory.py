"""Memory and preference learning — cross-trip retention.

Extracts and stores participant preferences from conversations and survey
responses. Preferences persist in the `learned_preferences_json` column
of the participants table, building up over time.
"""

from __future__ import annotations

import json
import logging

import duckdb

logger = logging.getLogger(__name__)


def get_learned_preferences(
    conn: duckdb.DuckDBPyConnection,
    whatsapp_number: str,
) -> dict:
    """Get all learned preferences for a participant across all trips."""
    row = conn.execute(
        "SELECT learned_preferences_json FROM participants "
        "WHERE whatsapp_number = ? ORDER BY joined_at DESC LIMIT 1",
        [whatsapp_number],
    ).fetchone()

    if row and row[0]:
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return {}
    return {}


def update_learned_preferences(
    conn: duckdb.DuckDBPyConnection,
    participant_id: int,
    new_prefs: dict,
) -> dict:
    """Merge new preferences into existing learned preferences.

    New values override old ones. Returns the merged result.
    """
    row = conn.execute(
        "SELECT learned_preferences_json FROM participants WHERE id = ?",
        [participant_id],
    ).fetchone()

    existing = {}
    if row and row[0]:
        try:
            existing = json.loads(row[0])
        except json.JSONDecodeError:
            pass

    # Merge — new prefs override existing
    merged = {**existing, **new_prefs}

    conn.execute(
        "UPDATE participants SET learned_preferences_json = ? WHERE id = ?",
        [json.dumps(merged), participant_id],
    )
    logger.info(
        "Updated preferences for participant %d: %s",
        participant_id,
        list(new_prefs.keys()),
    )
    return merged


def extract_preferences_from_survey(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> list[dict]:
    """Extract preferences from survey responses and store in learned_preferences.

    Returns list of {participant_id, preferences} dicts.
    """
    rows = conn.execute(
        "SELECT sr.participant_id, sr.budget_min, sr.budget_max, "
        "sr.location_pref, sr.activity_level, sr.available_dates, sr.dietary_needs "
        "FROM survey_responses sr WHERE sr.conversation_id = ?",
        [conversation_id],
    ).fetchall()

    results = []
    for r in rows:
        prefs = {}
        if r[1] is not None:
            prefs["budget_min"] = r[1]
        if r[2] is not None:
            prefs["budget_max"] = r[2]
        if r[3]:
            prefs["location_pref"] = r[3]
        if r[4]:
            prefs["activity_level"] = r[4]
        if r[5]:
            prefs["available_dates"] = r[5]
        if r[6]:
            prefs["dietary_needs"] = r[6]

        if prefs:
            merged = update_learned_preferences(conn, r[0], prefs)
            results.append({"participant_id": r[0], "preferences": merged})

    logger.info(
        "Extracted preferences from %d survey responses for conversation %d",
        len(results),
        conversation_id,
    )
    return results


def get_group_preference_summary(
    conn: duckdb.DuckDBPyConnection,
    conversation_id: int,
) -> dict:
    """Aggregate all participants' preferences into a group summary.

    Useful for the agent to understand what the group wants collectively.
    """
    participants = conn.execute(
        "SELECT id, display_name, whatsapp_number, learned_preferences_json "
        "FROM participants WHERE conversation_id = ?",
        [conversation_id],
    ).fetchall()

    budgets = []
    locations = []
    activity_levels = []
    dietary = []

    for p in participants:
        prefs = {}
        if p[3]:
            try:
                prefs = json.loads(p[3])
            except json.JSONDecodeError:
                pass

        if "budget_min" in prefs:
            budgets.append((prefs.get("budget_min", 0), prefs.get("budget_max", 0)))
        if "location_pref" in prefs:
            locations.append(prefs["location_pref"])
        if "activity_level" in prefs:
            activity_levels.append(prefs["activity_level"])
        if "dietary_needs" in prefs:
            dietary.append(prefs["dietary_needs"])

    summary = {
        "participant_count": len(participants),
        "responses_with_prefs": len(budgets),
    }

    if budgets:
        summary["budget_range"] = {
            "min": min(b[0] for b in budgets),
            "max": max(b[1] for b in budgets),
            "avg": sum((b[0] + b[1]) / 2 for b in budgets) / len(budgets),
        }

    if locations:
        summary["location_preferences"] = locations

    if activity_levels:
        summary["activity_levels"] = activity_levels

    if dietary:
        summary["dietary_needs"] = dietary

    return summary
