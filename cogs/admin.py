"""
Admin Cog for ObamaBot by Vincent Paone https://github.com/vpaone59

Bot management commands: load, unload and reload cogs, and sync slash commands.
"""

from pathlib import Path

from discord.ext import commands

from utils.logging_config import create_new_logger

logger = create_new_logger(__name__)

COGS_DIR = Path("./cogs")
COG_ACTIONS = {"load", "unload", "reload"}
SYNC_SPECS = {None, "global", "clear", "clear global"}


class Admin(commands.Cog):
    """
    Bot management commands
    """

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        """
        Runs when the cog is loaded
        """
        logger.info("%s ready", self.__cog_name__)

    async def manage_cog(self, action: str, cog_name: str) -> tuple[bool, str]:
        """
        Load, unload or reload one cog. Returns (success, message).
        """
        extension = f"cogs.{cog_name}"
        try:
            if action == "load":
                await self.bot.load_extension(extension)
            elif action == "unload":
                await self.bot.unload_extension(extension)
            elif action == "reload":
                await self.bot.reload_extension(extension)
            return True, f"{cog_name}.py {action}ed"

        except commands.ExtensionAlreadyLoaded as e:
            logger.error("%s - %s already loaded", e, cog_name)
            return False, f"{cog_name}.py is already loaded\n{e}"
        except commands.ExtensionNotLoaded as e:
            logger.error("%s - %s is not loaded", e, cog_name)
            return False, f"{cog_name}.py is not loaded\n{e}"
        except commands.ExtensionNotFound as e:
            logger.error("%s - %s does not exist", e, cog_name)
            return False, f"{cog_name}.py does not exist\n{e}"
        except commands.ExtensionFailed as e:
            logger.error("%s", e)
            return False, f"{cog_name}.py could not be {action}ed\n{e}"

    @commands.command(help="Load, unload, or reload cogs")
    @commands.has_permissions(administrator=True)
    async def cog(self, ctx: commands.Context, action: str, cog_name: str = "") -> None:
        """
        Usage:
        !cog load <cog_name>
        !cog unload <cog_name>
        !cog reload <cog_name> (or just !cog reload to reload all)
        """
        if action not in COG_ACTIONS:
            await ctx.send(f"```Invalid action. Use: {', '.join(COG_ACTIONS)}```")
            return

        if action == "reload" and not cog_name:
            reloaded, failed = [], []
            for cog_file in sorted(COGS_DIR.glob("*.py")):
                success, _ = await self.manage_cog("reload", cog_file.stem)
                (reloaded if success else failed).append(cog_file.name)

            await ctx.send(
                f"```Reloaded: {', '.join(reloaded) or 'None'}\n"
                f"Failed: {', '.join(failed) or 'None'}```"
            )
            return

        if not cog_name:
            await ctx.send(f"```Cog name required for {action} action```")
            return

        _, message = await self.manage_cog(action, cog_name)
        await ctx.send(f"```{message}```")

    @commands.command(name="sync")
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def sync_command(
        self, ctx: commands.Context, *, spec: str | None = None
    ) -> None:
        """
        Syncs slash commands with Discord.

        Without arguments, copies every command to the current guild and syncs it.
        Shows up right away, good for testing
        `!sync global` - sync global commands to every server
        `!sync clear` - clear the current guild's copy. Run this after `!sync global`
        in a server you synced directly, or the commands show up twice
        `!sync clear global` - clear all global commands (dangerous!)
        """
        if spec not in SYNC_SPECS:
            await ctx.send(
                "Invalid option. Use `!sync`, `!sync global`, `!sync clear`, or `!sync clear global`"
            )
            return

        tree = self.bot.tree

        if spec is None:
            tree.copy_global_to(guild=ctx.guild)
            synced = await tree.sync(guild=ctx.guild)
            logger.info(
                "Synced %d commands to guild %s (%d)",
                len(synced),
                ctx.guild,
                ctx.guild.id,
            )
            await ctx.send(f"Synced {len(synced)} commands to the current guild.")

        elif spec == "global":
            await tree.sync(guild=None)
            logger.info("Synced commands globally (requested by %s)", ctx.author)
            await ctx.send(
                "Synced commands globally. Reload Discord (Ctrl+R) if they don't show up."
            )

        elif spec == "clear":
            tree.clear_commands(guild=ctx.guild)
            await tree.sync(guild=ctx.guild)
            logger.info(
                "Cleared all commands from guild %s (%d)", ctx.guild, ctx.guild.id
            )
            await ctx.send("Cleared all commands from the current guild.")

        elif spec == "clear global":
            tree.clear_commands(guild=None)
            await tree.sync(guild=None)
            logger.info("Cleared all global commands (requested by %s)", ctx.author)
            await ctx.send(
                "Cleared all global commands. This can take up to 1 hour to take effect."
            )


async def setup(bot):
    """
    Add the cog to the bot
    """
    await bot.add_cog(Admin(bot))
