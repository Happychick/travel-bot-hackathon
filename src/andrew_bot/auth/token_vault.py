"""Unified credential retrieval via Token Vault (OAuth) or .env (API keys)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from auth0.authentication.get_token import GetToken

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

# Token Vault grant constants (from auth0-ai 1.0.2 source)
_SUBJECT_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:refresh_token"
_REQUESTED_TOKEN_TYPE = (
    "http://auth0.com/oauth/token-type/federated-connection-access-token"
)
_GRANT_TYPE = (
    "urn:auth0:params:oauth:grant-type:token-exchange:federated-connection-access-token"
)


@dataclass
class TwilioCredentials:
    account_sid: str
    auth_token: str


def _get_token_client() -> GetToken:
    """Build a reusable GetToken client."""
    settings = get_settings()
    return GetToken(
        domain=settings.auth0_domain,
        client_id=settings.auth0_client_id,
        client_secret=settings.auth0_client_secret,
    )


def exchange_token(connection: str) -> str:
    """Exchange Auth0 admin refresh token for a fresh provider access token.

    Uses RFC 8693 token exchange via Auth0 Token Vault.
    Only works for OAuth providers (e.g. google-oauth2).
    """
    settings = get_settings()
    if not settings.auth0_admin_refresh_token:
        raise RuntimeError(
            "AUTH0_ADMIN_REFRESH_TOKEN not set. "
            "Admin must complete /auth/login and /auth/connect first."
        )

    client = _get_token_client()
    response = client.access_token_for_connection(
        subject_token=settings.auth0_admin_refresh_token,
        subject_token_type=_SUBJECT_TOKEN_TYPE,
        requested_token_type=_REQUESTED_TOKEN_TYPE,
        connection=connection,
    )
    logger.info("Token exchanged for connection=%s", connection)
    return response["access_token"]


# ── OAuth providers (Token Vault) ─────────────────────────────────


def get_google_token() -> str:
    """Get a fresh Google access token via Token Vault (AUTH-01)."""
    return exchange_token("google-oauth2")


# ── Wise (Token Vault if OAuth approved, .env fallback) ───────────


def get_wise_token() -> str:
    """Get Wise API token (AUTH-02).

    If Wise OAuth is configured as an Auth0 connection, exchanges via Token Vault.
    Otherwise falls back to the personal API token from .env.
    """
    settings = get_settings()
    # Try Token Vault first if admin has connected Wise via OAuth
    if settings.auth0_admin_refresh_token and settings.wise_connection_name:
        try:
            return exchange_token(settings.wise_connection_name)
        except Exception:
            logger.warning("Wise Token Vault exchange failed, falling back to .env")
    # Fallback: personal API token from .env
    if not settings.wise_api_token:
        raise RuntimeError(
            "WISE_API_TOKEN not set. Either configure Wise OAuth in Auth0 "
            "or set a personal API token in .env."
        )
    return settings.wise_api_token


# ── API-key providers (.env) ──────────────────────────────────────
# Twilio is API-key-based, not OAuth2. Token Vault cannot store it.


def get_twilio_credentials() -> TwilioCredentials:
    """Return Twilio credentials from .env (AUTH-03)."""
    settings = get_settings()
    return TwilioCredentials(
        account_sid=settings.twilio_account_sid,
        auth_token=settings.twilio_auth_token,
    )


# ── Unified interface ─────────────────────────────────────────────


def get_credentials(provider: str) -> str | TwilioCredentials:
    """Get credentials for any provider. Routes to Token Vault or .env as needed.

    AUTH-07: Agent code calls this — never touches raw tokens directly.
    """
    dispatch = {
        "google": get_google_token,
        "wise": get_wise_token,
        "twilio": get_twilio_credentials,
    }
    fn = dispatch.get(provider)
    if fn is None:
        raise ValueError(f"Unknown provider: {provider}")
    return fn()
