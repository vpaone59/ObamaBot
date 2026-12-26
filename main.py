"""
Entry point: initializes the database and starts the Discord bot.
"""

import asyncio
import os
import sys

import psycopg2

from bot import ObamaBot
from utils.command_settings import load_command_statuses
from utils.db_helper import (
    close_all_connections,
    initialize_connection_pool,
    initialize_database,
)
from utils.logging_config import create_new_logger

logger = create_new_logger(__name__)

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
PREFIX = os.getenv("PREFIX")
DEV_GUILD_ID = os.getenv("DEV_GUILD_ID")


async def main() -> None:
    if not DISCORD_TOKEN:
        logger.error("DISCORD_TOKEN environment variable not set")
        sys.exit(1)
    if not PREFIX:
        logger.error("PREFIX environment variable not set")
        sys.exit(1)
    if DEV_GUILD_ID and not DEV_GUILD_ID.isdigit():
        logger.error("DEV_GUILD_ID must be a server ID")
        sys.exit(1)

    try:
        initialize_connection_pool()
        initialize_database()
        load_command_statuses()
    except (OSError, ValueError, psycopg2.Error):
        logger.exception("Failed to initialize database")
        return
    logger.debug("Database initialization complete")

    bot = ObamaBot(PREFIX, dev_guild_id=int(DEV_GUILD_ID) if DEV_GUILD_ID else None)
    try:
        async with bot:
            await bot.start(DISCORD_TOKEN)
    finally:
        close_all_connections()


if __name__ == "__main__":
    asyncio.run(main())
