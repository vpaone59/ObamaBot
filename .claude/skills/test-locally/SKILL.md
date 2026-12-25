---
name: test-locally
description: Run ObamaBot against a throwaway local Postgres and a test bot. Use when testing a branch, a new command, or a schema change before merging.
---

# Test locally

## Database

Start a throwaway Postgres in Docker. It only listens on localhost:

```bash
docker run -d --name obamabot-test-db -p 127.0.0.1:5432:5432 \
  -e POSTGRES_DB=obamabot -e POSTGRES_USER=obamabot -e POSTGRES_PASSWORD=testpass \
  postgres:17-alpine
```

If it already exists, `docker start obamabot-test-db`. Remove it with `docker rm -f obamabot-test-db`.

## .env

Point the bot at the test database and the test server. Never at the production database:

```
DISCORD_TOKEN="<test bot token>"
DATABASE_HOST="localhost"
DATABASE_PORT="5432"
DATABASE_PASSWORD="testpass"
DEV_GUILD_ID="<test server id>"
```

`DEV_GUILD_ID` syncs every slash command to that server on startup, so `!sync` isn't needed. If commands show up twice, run `!sync clear` there once.

## Run

```bash
uv run --env-file .env main.py
```

Tables are created on startup from `database/init_create.sql`.

## Look at the data

- DBeaver: set the connection's Database to `obamabot`, the default `postgres` database is empty. Tables are under `obamabot > Schemas > public`
- Terminal: `docker exec -it obamabot-test-db psql -U obamabot -d obamabot`
