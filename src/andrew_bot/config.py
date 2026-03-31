"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    # Auth0
    auth0_domain: str = ""
    auth0_client_id: str = ""
    auth0_client_secret: str = ""
    auth0_audience: str = ""

    # Twilio
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = "whatsapp:+14155238886"

    # Anthropic
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-4-6"

    # Tavily
    tavily_api_key: str = ""

    # Google
    google_sheets_spreadsheet_id: str = ""

    # Revolut
    revolut_sandbox_url: str = "https://sandbox-b2b.revolut.com/api/1.0"

    # Database
    db_path: str = "data/andrew_bot.db"


def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
