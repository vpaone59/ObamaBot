---
name: db-change
description: Change the ObamaBot database schema or queries safely. Use when adding or changing a table, column or index in database/init_create.sql, or a database helper in utils/.
---

# Database change

`database/init_create.sql` runs on every startup against databases that already have data. Every statement has to be safe to run again.

## Patterns

```sql
CREATE TABLE IF NOT EXISTS feature_things (...);
CREATE INDEX IF NOT EXISTS idx_feature_things_guild_id ON feature_things (guild_id);
ALTER TABLE feature_things ADD COLUMN IF NOT EXISTS note TEXT;
```

- A new column on an existing table goes in an `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, not in the `CREATE TABLE`. The `CREATE TABLE` is skipped on databases that already have the table
- A new `NOT NULL` column on a table with rows needs a `DEFAULT`
- Discord IDs are `BIGINT`. Timestamps are `TIMESTAMP WITH TIME ZONE`
- Never drop or rename columns in this file. Do that by hand on the server, after the code that uses them is gone

## Helpers

Database access lives in `utils/`, using the pool. `with conn` commits or rolls back, and `finally` returns the connection:

```python
from .db_helper import get_database_connection, return_database_connection

conn = get_database_connection()
try:
    with conn, conn.cursor() as cursor:
        cursor.execute("...", (param,))
finally:
    return_database_connection(conn)
```

Always pass values as parameters, never format them into the SQL.

## Test

With the test database from the `test-locally` skill running, apply the script twice. Both runs must succeed:

```bash
for run in 1 2; do
  docker exec -i -e PGOPTIONS='-c client_min_messages=warning' obamabot-test-db psql -U obamabot -d obamabot -v ON_ERROR_STOP=1 -q < database/init_create.sql
done
```

Then start the bot against it and exercise the feature.
