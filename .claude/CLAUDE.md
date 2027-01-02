# CLAUDE.md
This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.
When you write code, I like when you occasionally explain the programming patterns you use with examples and context from what you’re building for me.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

---

## Project Overview

Python Discord bot built with `discord.py` (v2.x). Uses `commands.Bot`, modular `commands.Cog` extensions, and `discord.app_commands` (slash commands / hybrid commands).

## Commands & Workflow

- **Run bot:** `python -m bot` (or `python main.py` — adjust to entry point)
- **Install dependencies:** `uv sync` or `pip install -r requirements.txt`
- **Lint & format:** `ruff check . && ruff format .`
- **Type check:** `mypy .` (or `pyright`)
- **Run tests:** `pytest`

## Architecture & Directory Structure

- `bot/`
  - `__init__.py` / `main.py` — Entry point, `Bot` subclass initialization, `setup_hook`, and extension loading.
  - `cogs/` — Feature modules. Each file defines a `commands.Cog` subclass with an async `setup(bot)` function.
  - `ui/` — Reusable `discord.ui.View`, `Modal`, `Select`, and `Button` components.
  - `services/` — External API clients, database repositories, and business logic decoupled from Discord objects.
  - `utils/` — Custom checks (`@app_commands.check`), converters, embed builders, and formatters.
  - `config.py` — Environment variable loading (via `pydantic-settings` or `python-dotenv`).

## `discord.py` v2.x Conventions

### Async & Event Loop Rules
- **Never block the event loop.** Use `aiohttp` or `httpx.AsyncClient` instead of `requests`. Use async database drivers (`asyncpg`, `aiosqlite`, `SQLAlchemy[asyncio]`).
- Offload unavoidable CPU-bound or synchronous I/O work using `await asyncio.to_thread(...)`.
- Perform async startup tasks (loading cogs, creating DB pools, opening `aiohttp.ClientSession`, syncing app commands) inside `Bot.setup_hook()`, **not** `on_ready()` (which can fire multiple times on reconnect).

### Commands & Interactions (`app_commands`)
- Prefer slash commands (`@app_commands.command`) or hybrid commands (`@commands.hybrid_command`) over legacy prefix-only commands unless explicitly requested.
- **3-second interaction rule:** If a command does any network call, DB query, or heavy work, call `await interaction.response.defer(ephemeral=...)` immediately, then respond with `await interaction.followup.send(...)`.
- Always check `if interaction.response.is_done():` before deciding between `interaction.response.send_message` and `interaction.followup.send` in shared helpers or error handlers.
- Do **not** call `bot.tree.sync()` inside `on_ready()`. Sync via an owner-only admin command or conditional flag in `setup_hook()` to avoid hitting Discord's global command sync rate limits.

### Intents & Permissions
- Explicitly enable only required `discord.Intents` (e.g., `intents.message_content = True` only if reading message text).
- Validate both bot permissions (`@app_commands.checks.bot_has_permissions(...)`) and user permissions (`@app_commands.default_permissions(...)` / `@app_commands.checks.has_permissions(...)`) on administrative commands.
- Check `interaction.guild` is not `None` before accessing guild-only attributes (`guild.id`, `Member` roles) when commands aren't marked `@app_commands.guild_only()`.

### UI Components (`discord.ui`)
- Always set an explicit `timeout` on `discord.ui.View` subclasses and implement `on_timeout` to disable buttons/selects and edit the message cleanly.
- Verify the user interacting with a component matches the command author (`interaction.user.id == self.author_id`) inside `interaction_check`.
- Store persistent views (`timeout=None`) with unique `custom_id`s and register them via `bot.add_view(...)` in `setup_hook()`.

### Error Handling & Logging
- Use Python's `logging` module (`logger = logging.getLogger(__name__)`); never use `print()` for runtime output.
- Route cog-level slash command errors through `Cog.cog_app_command_error` and global errors through `bot.tree.on_error`.
- Send user-facing error messages as `ephemeral=True` embeds so channels stay clean.

## Code Style & Guardrails

- Target Python 3.11+ with full type annotations on all function signatures, event listeners, and command callbacks.
- Never hardcode Discord bot tokens, webhook URLs, or API keys; load them strictly from environment variables.
- Keep cogs thin: parse Discord arguments/interactions in the cog, delegate business logic and persistence to `bot/services/`, and format responses with `bot/utils/` embed helpers.
