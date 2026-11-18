"""
Entry point: starts the Discord bot and its API server together.
"""

import asyncio
import os
import sys

import psycopg2

from api import create_api_server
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
API_HOST = "0.0.0.0"
API_PORT = 5000


async def main() -> None:
    if not DISCORD_TOKEN:
        logger.error("DISCORD_TOKEN environment variable not set")
        sys.exit(1)
    if not PREFIX:
        logger.error("PREFIX environment variable not set")
        sys.exit(1)

    try:
        initialize_connection_pool()
        initialize_database()
        load_command_statuses()
    except (OSError, ValueError, psycopg2.Error):
        logger.exception("Failed to initialize database")
        return
    logger.info("Database initialization complete")

    bot = ObamaBot(PREFIX)
    api_server = create_api_server(bot, API_HOST, API_PORT)

    # If either one crashes, the TaskGroup cancels the other and the process exits
    try:
        async with bot, asyncio.TaskGroup() as tasks:
            tasks.create_task(bot.start(DISCORD_TOKEN))
            tasks.create_task(api_server.serve())
    finally:
        close_all_connections()


if __name__ == "__main__":
    asyncio.run(main())
