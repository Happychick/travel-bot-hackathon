"""Tests for Auth0 Token Vault integration (AUTH-01 through AUTH-07)."""

from unittest.mock import MagicMock, patch

import pytest

# ── AUTH-01: Google token exchange via Token Vault ────────────────


def test_google_token_exchange():
    """exchange_token() calls GetToken.access_token_for_connection with correct params."""
    mock_response = {"access_token": "ya29.google-access-token", "expires_in": 3599}

    with (
        patch("andrew_bot.auth.token_vault.GetToken") as MockGetToken,
        patch("andrew_bot.auth.token_vault.get_settings") as mock_settings,
    ):
        mock_settings.return_value = MagicMock(
            auth0_domain="test.auth0.com",
            auth0_client_id="client123",
            auth0_client_secret="secret456",
            auth0_admin_refresh_token="rt_admin_token",
        )
        mock_instance = MockGetToken.return_value
        mock_instance.access_token_for_connection.return_value = mock_response

        from andrew_bot.auth.token_vault import get_google_token

        token = get_google_token()

        assert token == "ya29.google-access-token"
        mock_instance.access_token_for_connection.assert_called_once_with(
            subject_token="rt_admin_token",
            subject_token_type="urn:ietf:params:oauth:token-type:refresh_token",
            requested_token_type="http://auth0.com/oauth/token-type/federated-connection-access-token",
            connection="google-oauth2",
        )


def test_google_token_exchange_no_refresh_token():
    """exchange_token() raises RuntimeError if admin refresh token not set."""
    with patch("andrew_bot.auth.token_vault.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            auth0_domain="test.auth0.com",
            auth0_client_id="client123",
            auth0_client_secret="secret456",
            auth0_admin_refresh_token="",
        )

        from andrew_bot.auth.token_vault import get_google_token

        with pytest.raises(RuntimeError, match="AUTH0_ADMIN_REFRESH_TOKEN not set"):
            get_google_token()


# ── AUTH-02: Wise credentials (Token Vault or .env fallback) ──────


def test_wise_token_from_env():
    """get_wise_token() returns .env token when no Token Vault configured."""
    with patch("andrew_bot.auth.token_vault.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            auth0_admin_refresh_token="",
            wise_connection_name="",
            wise_api_token="wise-sandbox-token",
        )

        from andrew_bot.auth.token_vault import get_wise_token

        assert get_wise_token() == "wise-sandbox-token"


def test_wise_token_via_token_vault():
    """get_wise_token() uses Token Vault when OAuth connection is configured."""
    mock_response = {"access_token": "wise-oauth-token", "expires_in": 3599}

    with (
        patch("andrew_bot.auth.token_vault.GetToken") as MockGetToken,
        patch("andrew_bot.auth.token_vault.get_settings") as mock_settings,
    ):
        mock_settings.return_value = MagicMock(
            auth0_domain="test.auth0.com",
            auth0_client_id="client123",
            auth0_client_secret="secret456",
            auth0_admin_refresh_token="rt_admin_token",
            wise_connection_name="wise-oauth2",
            wise_api_token="fallback-token",
        )
        mock_instance = MockGetToken.return_value
        mock_instance.access_token_for_connection.return_value = mock_response

        from andrew_bot.auth.token_vault import get_wise_token

        token = get_wise_token()
        assert token == "wise-oauth-token"


def test_wise_token_vault_fails_falls_back():
    """get_wise_token() falls back to .env if Token Vault exchange fails."""
    with (
        patch("andrew_bot.auth.token_vault.GetToken") as MockGetToken,
        patch("andrew_bot.auth.token_vault.get_settings") as mock_settings,
    ):
        mock_settings.return_value = MagicMock(
            auth0_domain="test.auth0.com",
            auth0_client_id="client123",
            auth0_client_secret="secret456",
            auth0_admin_refresh_token="rt_admin_token",
            wise_connection_name="wise-oauth2",
            wise_api_token="fallback-token",
        )
        mock_instance = MockGetToken.return_value
        mock_instance.access_token_for_connection.side_effect = Exception(
            "exchange failed"
        )

        from andrew_bot.auth.token_vault import get_wise_token

        token = get_wise_token()
        assert token == "fallback-token"


def test_wise_no_credentials_raises():
    """get_wise_token() raises RuntimeError if neither Token Vault nor .env configured."""
    with patch("andrew_bot.auth.token_vault.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            auth0_admin_refresh_token="",
            wise_connection_name="",
            wise_api_token="",
        )

        from andrew_bot.auth.token_vault import get_wise_token

        with pytest.raises(RuntimeError, match="WISE_API_TOKEN not set"):
            get_wise_token()


# ── AUTH-03: Twilio credentials from .env ─────────────────────────


def test_twilio_credentials():
    """get_twilio_credentials() returns account_sid and auth_token from .env."""
    with patch("andrew_bot.auth.token_vault.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            twilio_account_sid="AC123",
            twilio_auth_token="tw_token",
        )

        from andrew_bot.auth.token_vault import get_twilio_credentials

        creds = get_twilio_credentials()
        assert creds.account_sid == "AC123"
        assert creds.auth_token == "tw_token"


# ── AUTH-05: /auth endpoints ──────────────────────────────────────


def test_auth_status_endpoint(client):
    """GET /auth/status returns provider configuration status."""
    response = client.get("/auth/status")
    assert response.status_code == 200
    data = response.json()
    assert "token_vault" in data
    assert "env_keys" in data
    assert "google" in data["token_vault"]
    assert "wise" in data["token_vault"]
    assert "twilio" in data["env_keys"]


def test_auth_setup_page(client):
    """GET /auth/setup returns HTML admin page."""
    response = client.get("/auth/setup")
    assert response.status_code == 200
    assert "Andrew Bot Auth Setup" in response.text


# ── AUTH-07: Unified get_credentials interface ────────────────────


def test_get_credentials_dispatches():
    """get_credentials() routes to the correct provider function."""
    with patch("andrew_bot.auth.token_vault.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            twilio_account_sid="AC-test",
            twilio_auth_token="tw-test",
            auth0_admin_refresh_token="",
            wise_connection_name="",
            wise_api_token="wise-test",
        )

        from andrew_bot.auth.token_vault import get_credentials

        assert get_credentials("wise") == "wise-test"

        twilio = get_credentials("twilio")
        assert twilio.account_sid == "AC-test"


def test_get_credentials_unknown_provider():
    """get_credentials() raises ValueError for unknown providers."""
    from andrew_bot.auth.token_vault import get_credentials

    with pytest.raises(ValueError, match="Unknown provider"):
        get_credentials("unknown_service")
