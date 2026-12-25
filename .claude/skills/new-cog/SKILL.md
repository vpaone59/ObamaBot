---
name: new-cog
description: Add a new feature cog to ObamaBot. Use when creating a cog, a new command group, or a feature that needs its own table or env var.
---

# New cog

Follow `.github/copilot-instructions.md`. `cogs/deadlock.py` is the reference for a full feature.

## Files

- `cogs/<feature>.py`: commands and listeners only. Keep them thin
- `utils/<feature>.py`: database access and API clients. Relative imports (`from .db_helper import ...`)
- `database/init_create.sql`: new tables, see the `db-change` skill
- `.env-example` and the env var list in `.github/copilot-instructions.md`: any new env var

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

    @commands.Cog.listener()
    async def on_ready(self):
        logger.info("%s ready", self.__cog_name__)

    async def cog_app_command_error(self, interaction, error) -> None:
        # The command tree already logs the traceback, only answer the user
        ...


async def setup(bot: commands.Bot):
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

## Done when

- `uvx ruff check` and `uvx ruff format` are clean on the new files
- The cog loads and its commands show up with `DEV_GUILD_ID` set (see `test-locally`)
