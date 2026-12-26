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
    def __init__(self, prefix: str, dev_guild_id: int | None = None) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(
            command_prefix=prefix,
            intents=intents,
            case_insensitive=True,
            tree_cls=ObamaBotTree,
        )
        self.add_check(command_enabled_in_guild)
        self.dev_guild_id = dev_guild_id

    async def setup_hook(self) -> None:
        """
        Runs once before the bot connects to Discord
        """
        await self.load_all_cogs()
        if self.dev_guild_id:
            await self.sync_dev_guild()

    async def sync_dev_guild(self) -> None:
        """
        Sync every slash command to the dev server on startup. Guild syncs show up
        right away, so a test bot always has the current commands. Production
        leaves DEV_GUILD_ID unset and uses `!sync global` after a deploy.
        """
        guild = discord.Object(id=self.dev_guild_id)
        self.tree.copy_global_to(guild=guild)
        try:
            synced = await self.tree.sync(guild=guild)
        except discord.HTTPException:
            logger.exception("Could not sync commands to dev server %s", guild.id)
            return
        logger.info("Synced %d commands to dev server %s", len(synced), guild.id)

    async def load_all_cogs(self) -> None:
        """
        Load every cog in cogs/ (not cogs/deprecated/) and log one summary line.
        """
        loaded: list[str] = []
        failed: list[str] = []
        for cog_file in sorted(COGS_DIR.glob("*.py")):
            name = cog_file.stem
            try:
                await self.load_extension(f"cogs.{name}")
            except commands.ExtensionError as e:
                reason = e.original if isinstance(e, commands.ExtensionFailed) else e
                failed.append(f"{name}: {type(reason).__name__} {reason}")
                continue
            loaded.append(name)

        if failed:
            logger.warning(
                "%d cogs loaded, %d not loaded (%s)",
                len(loaded),
                len(failed),
                "; ".join(failed),
            )
        else:
            logger.info("%d cogs loaded", len(loaded))

    async def on_ready(self) -> None:
        logger.info("Logged in as %s | %d servers", self.user, len(self.guilds))

    async def on_message(self, message: discord.Message) -> None:
        # Ignore messages from the bot itself and other bots to prevent infinite loops
        if message.author == self.user or message.author.bot:
            return

        await self.process_commands(message)
