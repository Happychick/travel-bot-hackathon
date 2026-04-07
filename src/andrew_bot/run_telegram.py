"""Run the Telegram bot (polling mode for development).

Usage:
    uv run python -m andrew_bot.run_telegram
"""

import logging

from andrew_bot.telegram.bot import create_telegram_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
# Suppress httpx logs that leak the bot token in URLs
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def main() -> None:
    """Start the Telegram bot in long-polling mode."""
    logger.info("Starting Andrew Travel Bot (Telegram)...")
    app = create_telegram_app()
    logger.info("Bot is running! Send /start in Telegram to begin.")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
