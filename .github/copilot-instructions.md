# ObamaBot - AI Coding Agent Instructions

The single source of instructions for every AI agent working on this repo. [CLAUDE.md](../CLAUDE.md) only imports this file.

Keep this file short, since all of it is loaded into every session. Only rules that apply to every task belong here. Steps for a specific kind of task go in a skill.

## Skills

Read the matching skill before starting. Don't copy its contents here.

| Task | Skill |
|---|---|
| Add a cog, or add commands, buttons or listeners to one | [new-cog](../.claude/skills/new-cog/SKILL.md) |
| Add or change a table, column, index or query | [db-change](../.claude/skills/db-change/SKILL.md) |
| Run the bot or test a branch | [test-locally](../.claude/skills/test-locally/SKILL.md) |

## How to Work

Based on [andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills). These lean toward caution over speed, so use judgment on trivial tasks.

**Think before coding.** Don't assume, and don't hide confusion.
- State your assumptions. If a request has more than one meaning, present them instead of picking silently
- If a simpler approach exists, say so. Push back when warranted
- If something is unclear, stop, name what's confusing and ask

**Simplicity first.** Write the minimum code that solves the problem.
- No features, options or configurability that weren't asked for
- No abstractions for code used once, and no error handling for impossible cases
- If 200 lines could be 50, rewrite it

**Surgical changes.** Every changed line should trace back to the request.
- Don't improve, reformat or refactor code that isn't part of the task. Match the existing style
- Remove imports, variables and functions that your change left unused
- Mention unrelated dead code, don't delete it

**Work toward a goal you can check.** Define what success looks like, then loop until it's verified.
- To fix a bug, reproduce it first, then show it's gone
- For multi-step work, give a short plan with a check for each step

**Explain as you go.** Occasionally explain the programming patterns you use, with examples from the code you're writing.

## Branches

- **Never commit or push to `main` from local.** All work goes on a branch that gets merged to `main` through a pull request
- Pull the latest `main` and branch from it before starting work
- Name branches by the type of work: `feature/...`, `bugfix/...`, `docs/...`, `refactor/...`, `maintenance/...`
- If a branch depends on another unmerged branch, branch from that one and say which should be merged first
- Pull requests are opened and merged by the repo owner

## Commits

- **No co-authors.** Never add `Co-Authored-By` trailers, "Generated with" lines, or any other AI attribution to commits, pull requests, or GitHub issues. All work should read as if the repo owner wrote it
- Follow [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<scope>): <description>`, e.g. `fix(logging): keep API keys out of error messages`
- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `ci`, `chore`
- The scope is the cog or module name. Leave it out for project-wide changes
- Use the imperative mood ("add" not "adds"). One line is usually enough, only add a body when the reason isn't obvious
- Mark breaking changes with `BREAKING CHANGE:` and reference issues with `Closes #42`

## Project

A general purpose Discord bot for a group of friends. Python 3.11.5+, discord.py 2.6, PostgreSQL, Docker. Dependencies are managed with uv.

- `main.py`: entry point. Checks required env vars, connects to the database, starts the bot
- `bot.py`: the `ObamaBot` class. Intents, per server command checks, cog loading
- `cogs/`: one module per feature, loaded automatically. `cogs/deprecated/` is never loaded, don't reference it
- `utils/`: database helpers, API clients, logging and permission checks
- `database/init_create.sql`: the schema, run on every startup
- `dynamic/`: JSON data files
- `.env-example`: every environment variable and what it's for

## Code Standards

Hold this project to the same bar as a well run Django project, written in strong, idiomatic Python.

- Explicit is better than implicit. Prefer readable code over clever code
- Fix the cause of a bug, not the symptom
- Keep cogs thin. Business logic and database access belong in `utils/`. Reuse an existing helper before writing a new one
- Add type hints to every function. Use `list[str]` and `str | None`, not `List` and `Optional`
- Use absolute imports in cogs and root scripts (`from utils.db_helper import ...`), relative imports inside `utils/` (`from .db_helper import ...`)
- Configuration comes from environment variables. Document new ones in `.env-example`

**Async:** never block the event loop. Use `httpx.AsyncClient` for HTTP, `asyncio.to_thread()` for database calls and other blocking work, and `asyncio.sleep()` instead of `time.sleep()`.

**Permissions:** check them on every admin command. Prefix commands use `@commands.has_permissions(administrator=True)`. Slash commands use `@app_commands.checks.has_permissions(administrator=True)`, because `commands.has_permissions` does nothing on them.

**Errors:** catch specific exceptions (`discord.DiscordException`, `httpx.HTTPError`, `psycopg2.Error`), never a bare `except Exception:`. Let unexpected ones propagate.

**Logging:** never use `print()`.
- Get a logger with `create_new_logger(__name__)` from `utils.logging_config`
- Format lazily: `logger.info("User %s logged in", username)`, not an f-string
- In an `except` block use `logger.exception()`, not `logger.error(..., exc_info=True)`
- Never log or commit secrets, including URLs or exception text that contain an API key or token

## Before Committing

- On a branch, not `main`
- `uvx ruff check` and `uvx ruff format` are clean on the files you changed
- The change was run, not only linted
- No AI attribution in the commit, pull request or issue
