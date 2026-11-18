"""
The Discord bot: intents, per server command checks, cog loading and global events.
"""

from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from utils.command_settings import is_command_enabled
from utils.logging_config import create_new_logger

logger = create_new_logger(__name__)

COGS_DIR = Path("./cogs")


class ObamaBotTree(app_commands.CommandTree):
    """
    Slash command tree that blocks commands turned off in a server.
    """

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """
        Runs before every slash command
        """
        if interaction.guild is None or interaction.command is None:
            return True

        if is_command_enabled(interaction.guild.id, interaction.command):
            return True

        if interaction.type is discord.InteractionType.application_command:
            await interaction.response.send_message(
                "This command is turned off in this server.", ephemeral=True
            )
        return False


async def command_enabled_in_guild(ctx: commands.Context) -> bool:
    """
    Runs before every prefix command. Blocks commands turned off in a server.
    Help also uses this check, so turned off commands are hidden from it.
    """
    return ctx.guild is None or is_command_enabled(ctx.guild.id, ctx.command)


class ObamaBot(commands.Bot):
    def __init__(self, prefix: str) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(
            command_prefix=prefix,
            intents=intents,
            case_insensitive=True,
            tree_cls=ObamaBotTree,
        )
        self.add_check(command_enabled_in_guild)

    async def setup_hook(self) -> None:
        """
        Runs once before the bot connects to Discord
        """
        await self.load_all_cogs()

    async def load_all_cogs(self) -> None:
        for cog_file in COGS_DIR.rglob("*.py"):
            try:
                await self.load_extension(f"cogs.{cog_file.stem}")
            except commands.ExtensionNotFound:
                logger.debug(
                    "%s - cog file not found (may be in deprecated/)", cog_file.stem
                )
            except commands.ExtensionError as e:
                logger.error("%s - %s not loaded", e, cog_file.stem)

        logger.info("Loaded *%s* cogs", len(self.cogs))

    async def on_ready(self) -> None:
        logger.info("Logged in as %s", self.user)
        logger.info("Connected to %d servers", len(self.guilds))

    async def on_message(self, message: discord.Message) -> None:
        # Ignore messages from the bot itself and other bots to prevent infinite loops
        if message.author == self.user or message.author.bot:
            return

        await self.process_commands(message)
