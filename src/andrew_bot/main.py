"""FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from andrew_bot.auth.routes import router as auth_router
from andrew_bot.config import get_settings
from andrew_bot.storage.database import init_db
from andrew_bot.whatsapp.webhook import router as whatsapp_router

logger = logging.getLogger(__name__)


def _mount_auth0(app: FastAPI, settings) -> None:
    """Mount auth0-fastapi AuthClient if Auth0 is configured."""
    if not (settings.auth0_domain and settings.auth0_client_id):
        logger.info("Auth0 not configured — skipping auth0-fastapi mount")
        return

    try:
        from auth0_fastapi.auth.auth_client import AuthClient
        from auth0_fastapi.config import Auth0Config

        auth0_config = Auth0Config(
            domain=settings.auth0_domain,
            client_id=settings.auth0_client_id,
            client_secret=settings.auth0_client_secret,
            app_base_url=settings.app_base_url,
            secret=settings.auth0_session_secret or "dev-secret-change-me",
            mount_connected_account_routes=True,
            authorization_params={
                "audience": f"https://{settings.auth0_domain}/me/",
                "scope": (
                    "openid profile email offline_access "
                    "create:me:connected_accounts "
                    "read:me:connected_accounts"
                ),
            },
        )
        auth_client = AuthClient(auth0_config)
        app.state.auth_client = auth_client
        logger.info("Auth0 Token Vault routes mounted")
    except ImportError:
        logger.warning(
            "auth0-fastapi not installed — admin connect flow unavailable. "
            "Run: uv add auth0-fastapi"
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and auth on startup."""
    settings = get_settings()
    # Ensure data directory exists
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = init_db(settings.db_path)
    conn.close()
    logger.info("Database initialized at %s", settings.db_path)

    # Mount auth0-fastapi (Connected Accounts flow)
    _mount_auth0(app, settings)

    yield


app = FastAPI(title="Andrew Travel Bot", version="0.1.0", lifespan=lifespan)
app.include_router(whatsapp_router)
app.include_router(auth_router)


@app.get("/health")
async def health() -> dict:
    """Health check endpoint."""
    return {"status": "ok"}
