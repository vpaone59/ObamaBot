---
name: new-cog
description: Add a feature cog to ObamaBot, or extend one. Use when creating a cog, adding commands, buttons or listeners, or building a feature that needs its own table or env var.
---

# New cog

Follow `.github/copilot-instructions.md`. `cogs/deadlock.py` is the reference for a full feature.

## Files

- `cogs/<feature>.py`: commands and listeners only. Keep them thin
- `utils/<feature>.py`: database access and API clients. Relative imports (`from .db_helper import ...`)
- `database/init_create.sql`: new tables, see the `db-change` skill
- `.env-example`: any new env var, with a comment saying what it's for

## Cog shape

```python
from discord import app_commands
from discord.ext import commands

from utils.logging_config import create_new_logger

logger = create_new_logger(__name__)


@app_commands.guild_only()
class Feature(commands.GroupCog, group_name="feature", group_description="..."):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_app_command_error(self, interaction, error) -> None:
        # The command tree already logs the traceback, only answer the user
        ...


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Feature(bot))
```

`setup()` calls `bot.add_cog()` once per cog class. Every file in `cogs/` loads on startup. While the bot is running, use `!cog load feature` or `!cog reload feature`.

If the cog can't work without an env var, log it and skip the cog so the bot still starts:

```python
async def setup(bot: commands.Bot) -> None:
    if not FEATURE_API_KEY:
        logger.warning("FEATURE_API_KEY is not set. Feature cog not loaded.")
        return
    await bot.add_cog(Feature(bot))
```

## Rules

- Slash commands for new features, grouped under one `GroupCog`
- Admin commands use `@app_commands.checks.has_permissions(administrator=True)`. Add `bot_has_permissions` when the bot needs extra permissions
- Database calls are blocking, run them with `await asyncio.to_thread(helper, ...)`
- HTTP goes through one `httpx.AsyncClient` per cog, closed in `cog_unload`
- Background work uses `tasks.loop`, started in `cog_load`, cancelled in `cog_unload`, with a `before_loop` that waits for `bot.wait_until_ready()`
- Defer before slow work (`await interaction.response.defer()`) and answer with `interaction.followup`
- Return rows from helpers as `NamedTuple`s, not raw tuples
- Errors only the user needs to see are sent with `ephemeral=True`
- In code shared by commands, check `interaction.response.is_done()` to choose between `interaction.response` and `interaction.followup`
- Without `guild_only()`, check `interaction.guild` is not `None` before using it
- `on_ready` can run more than once. Don't sync commands or do one-time setup there, use `cog_load`

## Listeners

An `on_message` listener skips bots (`message.author.bot`) and messages that start with the command prefix.

## Buttons and other views

- Set a `timeout` on every `discord.ui.View`, and disable its items in `on_timeout`
- If only the person who ran the command should use it, check `interaction.user.id` in `interaction_check`
- A view that has to survive a restart uses `timeout=None`, a fixed `custom_id` on each item, and `bot.add_view()` in `cog_load`

## Done when

- `uvx ruff check` and `uvx ruff format` are clean on the new files
- The cog loads and its commands show up with `DEV_GUILD_ID` set (see `test-locally`)
