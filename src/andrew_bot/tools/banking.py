"""Wise banking tools — check balance and track payments."""

from __future__ import annotations

import logging

import httpx

from andrew_bot.auth.token_vault import get_wise_token
from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

_SANDBOX_URL = "https://api.sandbox.transferwise.tech"
_PRODUCTION_URL = "https://api.transferwise.com"


def _api_base() -> str:
    settings = get_settings()
    return _SANDBOX_URL if settings.wise_sandbox else _PRODUCTION_URL


def _headers() -> dict[str, str]:
    token = get_wise_token()
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def get_profile_id() -> int:
    """Get the Wise business profile ID."""
    resp = httpx.get(f"{_api_base()}/v2/profiles", headers=_headers())
    resp.raise_for_status()
    profiles = resp.json()
    # Prefer business profile, fall back to personal
    for p in profiles:
        if p.get("type") == "BUSINESS":
            return p["id"]
    return profiles[0]["id"]


def get_balances() -> list[dict]:
    """Get all currency balances from the Wise account.

    Returns list of {currency, amount, type} dicts.
    """
    profile_id = get_profile_id()
    resp = httpx.get(
        f"{_api_base()}/v4/profiles/{profile_id}/balances?types=STANDARD,SAVINGS",
        headers=_headers(),
    )
    resp.raise_for_status()
    balances = resp.json()

    result = []
    for b in balances:
        amount_data = b.get("amount", {})
        result.append(
            {
                "currency": amount_data.get("currency", "?"),
                "amount": amount_data.get("value", 0),
                "type": b.get("type", "STANDARD"),
                "name": b.get("name", ""),
            }
        )

    logger.info("Retrieved %d balances from Wise", len(result))
    return result


def get_balance_summary() -> dict:
    """Get a human-friendly balance summary for the group chat."""
    _s = get_settings()
    if _s.demo_mode:
        return {
            "balances": [_s.demo_balance + " (Holiday fund)"],
            "count": 1,
        }

    try:
        balances = get_balances()
    except Exception as e:
        logger.error("Failed to fetch Wise balances: %s", e)
        return {"error": f"Could not fetch balance: {e}"}

    if not balances:
        return {"total": "0.00", "currency": "EUR", "detail": "No balances found"}

    # Format each balance
    lines = []
    for b in balances:
        name = f" ({b['name']})" if b["name"] else ""
        lines.append(f"{b['currency']} {b['amount']:.2f}{name}")

    return {
        "balances": lines,
        "count": len(balances),
    }
