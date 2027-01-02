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

# The database may still be starting when the bot does, e.g. after a server reboot
DATABASE_CONNECT_ATTEMPTS = 24
DATABASE_RETRY_SECONDS = 5


async def connect_to_database() -> None:
    """
    Open the connection pool, retrying while the database starts up.
    Raises psycopg2.OperationalError if the last attempt fails.
    """
    for attempt in range(1, DATABASE_CONNECT_ATTEMPTS + 1):
        try:
            initialize_connection_pool()
            return
        except psycopg2.OperationalError:
            if attempt == DATABASE_CONNECT_ATTEMPTS:
                raise
            logger.warning(
                "Database not ready, retrying in %ds | Attempt %d of %d",
                DATABASE_RETRY_SECONDS,
                attempt,
                DATABASE_CONNECT_ATTEMPTS,
            )
            await asyncio.sleep(DATABASE_RETRY_SECONDS)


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
        await connect_to_database()
        initialize_database()
        load_command_statuses()
    except (OSError, ValueError, psycopg2.Error):
        logger.exception("Failed to initialize database")
        sys.exit(1)
    logger.debug("Database initialization complete")

    bot = ObamaBot(PREFIX, dev_guild_id=int(DEV_GUILD_ID) if DEV_GUILD_ID else None)
    try:
        async with bot:
            await bot.start(DISCORD_TOKEN)
    finally:
        close_all_connections()


if __name__ == "__main__":
    asyncio.run(main())
