"""Admin auth routes for Auth0 Connected Accounts setup.

The bot admin visits these routes once to connect their Google account.
After connecting, Auth0 Token Vault stores the tokens and the agent
can exchange them at runtime via token_vault.py.

AUTH-05: /auth/connect/{provider} → redirects to Auth0
AUTH-06: /auth/callback → Auth0 stores tokens in Token Vault
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status")
async def auth_status() -> dict:
    """Check which providers are configured."""
    settings = get_settings()
    return {
        "token_vault": {
            "google": bool(settings.auth0_admin_refresh_token),
            "wise": bool(
                settings.wise_connection_name and settings.auth0_admin_refresh_token
            ),
        },
        "env_keys": {
            "twilio": bool(settings.twilio_account_sid and settings.twilio_auth_token),
            "wise_fallback": bool(settings.wise_api_token),
        },
        "auth0_configured": bool(
            settings.auth0_domain
            and settings.auth0_client_id
            and settings.auth0_client_secret
        ),
    }


@router.get("/setup", response_class=HTMLResponse)
async def setup_page(request: Request) -> str:
    """Simple admin page showing connection status and connect buttons."""
    settings = get_settings()
    has_refresh = bool(settings.auth0_admin_refresh_token)
    auth0_ok = bool(settings.auth0_domain and settings.auth0_client_id)

    return f"""
    <html>
    <head><title>Andrew Bot — Auth Setup</title></head>
    <body style="font-family: system-ui; max-width: 600px; margin: 2rem auto;">
        <h1>Andrew Bot Auth Setup</h1>

        <h2>Token Vault (OAuth providers)</h2>
        <table border="1" cellpadding="8">
            <tr><th>Provider</th><th>Status</th><th>Action</th></tr>
            <tr>
                <td>Google (Sheets/Forms)</td>
                <td>{"Connected" if has_refresh else "Not connected"}</td>
                <td>{
        "Done"
        if has_refresh
        else (
            '<a href="/auth/login">Connect Google</a>'
            if auth0_ok
            else "Configure AUTH0_* env vars first"
        )
    }</td>
            </tr>
        </table>

        <h2>Wise (Token Vault or .env fallback)</h2>
        <table border="1" cellpadding="8">
            <tr><th>Method</th><th>Status</th></tr>
            <tr><td>Token Vault (OAuth)</td><td>{
        "Connected"
        if settings.wise_connection_name and has_refresh
        else "Not configured"
    }</td></tr>
            <tr><td>.env fallback</td><td>{
        "Set" if settings.wise_api_token else "Missing"
    }</td></tr>
        </table>

        <h2>API Keys (.env)</h2>
        <table border="1" cellpadding="8">
            <tr><th>Provider</th><th>Status</th></tr>
            <tr><td>Twilio</td><td>{
        "Set" if settings.twilio_account_sid else "Missing"
    }</td></tr>
        </table>

        <p style="margin-top: 2rem; color: #666;">
            Twilio uses API keys (not OAuth). Set in .env file.
            Wise can use Token Vault (if OAuth approved) or .env API token as fallback.
        </p>
    </body>
    </html>
    """


@router.get("/admin/refresh-token")
async def get_refresh_token(request: Request) -> dict:
    """After admin login, display the refresh token to store in .env.

    This is a one-time admin endpoint. The token should be copied to
    AUTH0_ADMIN_REFRESH_TOKEN in .env, then this endpoint can be disabled.
    """
    # auth0-fastapi stores session data — we need to extract the refresh token
    # This depends on auth0-fastapi session implementation
    session = request.session if hasattr(request, "session") else {}
    refresh_token = session.get("refresh_token", "")

    if not refresh_token:
        return {
            "error": "No refresh token found in session. "
            "Complete /auth/login first, then visit this endpoint."
        }

    return {
        "refresh_token": refresh_token,
        "instruction": (
            "Copy this value to AUTH0_ADMIN_REFRESH_TOKEN in your .env file. "
            "The agent will use it to exchange for provider tokens at runtime."
        ),
    }
