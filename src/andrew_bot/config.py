"""Application configuration loaded from environment variables."""

from pathlib import Path

from pydantic_settings import BaseSettings

# Find .env relative to this file (project root)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = {"env_file": str(_ENV_FILE), "env_file_encoding": "utf-8"}

    # Auth0 Token Vault
    auth0_domain: str = ""
    auth0_client_id: str = ""
    auth0_client_secret: str = ""
    auth0_audience: str = ""
    auth0_session_secret: str = ""  # openssl rand -hex 64
    auth0_admin_refresh_token: str = ""  # stored after admin completes OAuth flow
    app_base_url: str = "http://localhost:8000"

    # Messaging platform: "telegram" or "whatsapp"
    messaging_platform: str = "telegram"

    # Telegram
    telegram_bot_token: str = ""
    telegram_bot_name: str = ""  # display name (optional, for reference only)

    # Twilio (WhatsApp — production only)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = "whatsapp:+14155238886"

    # Anthropic
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-4-6"

    # Tavily (web search)
    tavily_api_key: str = ""

    # Google
    google_sheets_spreadsheet_id: str = ""

    # Wise
    wise_api_token: str = ""  # personal API token (sandbox or production)
    wise_connection_name: str = ""  # Auth0 connection name if OAuth configured
    wise_sandbox: bool = True  # use sandbox API endpoint

    # Database
    db_path: str = "data/andrew_bot.db"

    # Demo mode — hides real identity and financial data
    demo_mode: bool = False
    demo_participant_name: str = "Alex"  # replaces real Telegram first name
    demo_balance: str = "EUR 1,847.50"  # shown instead of real Wise balance


def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
