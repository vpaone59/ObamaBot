# ObamaBot
ObamaBot - by Vincent Paone

A general purpose Discord Bot with some fun interactions. Used as a base to learn Python and have some fun with my friends.

## Important Prerequisite Setup Before Running (DO NOT SKIP)
- You **must** have a Discord Bot Token https://discord.com/developers/applications.

- Requires Python 3.11.5 or newer

Setup your environment file with the required variables.
```
cp .env-example .env
```

Required Environment variables (the bot will not run without these):
- ```DISCORD_TOKEN```: your application's token from https://discord.com/developers/applications
- ```PREFIX```: whatever character or string you want to signify the start of a command. The default is set to ```'!'```. I.e, ```'!ping'```

All other environment variables are optional depending on which extension/Cog you want to use.

## Running locally
Dependencies are managed with [uv](https://docs.astral.sh/uv/) in `pyproject.toml` and `uv.lock`.
```
uv sync
uv run --env-file .env main.py
```
`--env-file .env` loads your environment file, since the bot reads its settings from environment variables.

You can view logs for the bot in ```ObamaBot/logs/bot.log```

Use `uv add <package>` and `uv remove <package>` to change dependencies. They keep `pyproject.toml` and `uv.lock` up to date.

## Running with Docker
I recommend setting up the logging file map in ```docker-compose.yml```. This will bind ```/logs``` in the container to the location you choose so you can access the container logs from your host machine.

The bot requires a PostgreSQL database. The defaults in ```.env-example``` start one in a container alongside the bot, you only need to set ```DATABASE_PASSWORD```. To use your own server, remove ```COMPOSE_PROFILES``` and point the ```DATABASE_*``` variables at it.

In ```docker-compose.yml```:
```
volumes:
    ~\Documents\logs\ObamaBot\bot.log:/logs/bot.log
```

Build and run the container with docker compose:
```
docker compose up --build -d
```

Optional, build and run in two steps:
```
docker build -t your_container_name .

docker run -e DISCORD_TOKEN= -e PREFIX= -d your_container_name
```