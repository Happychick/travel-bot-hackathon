"""FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from andrew_bot.config import get_settings
from andrew_bot.storage.database import init_db
from andrew_bot.whatsapp.webhook import router as whatsapp_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database on startup."""
    settings = get_settings()
    # Ensure data directory exists
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = init_db(settings.db_path)
    conn.close()
    logger.info("Database initialized at %s", settings.db_path)
    yield


app = FastAPI(title="Andrew Travel Bot", version="0.1.0", lifespan=lifespan)
app.include_router(whatsapp_router)


@app.get("/health")
async def health() -> dict:
    """Health check endpoint."""
    return {"status": "ok"}
