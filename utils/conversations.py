"""
https://github.com/vpaone59

Conversation history for the AI chat, stored in the users and conversations tables.
"""

from datetime import timedelta

from .db_helper import get_database_connection, return_database_connection

HISTORY_LIMIT = 10
HISTORY_WINDOW = timedelta(hours=24)


def get_recent_messages(discord_id: int) -> list[dict[str, str]]:
    """
    Return a user's recent messages with the bot, oldest first, as {"role", "content"} dicts.
    """
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT role, content
                FROM conversations
                WHERE discord_id = %s AND created_at > CURRENT_TIMESTAMP - %s
                ORDER BY created_at DESC, id DESC
                LIMIT %s
                """,
                (discord_id, HISTORY_WINDOW, HISTORY_LIMIT),
            )
            rows = cursor.fetchall()
    finally:
        return_database_connection(conn)

    return [{"role": role, "content": content} for role, content in reversed(rows)]


def save_exchange(discord_id: int, display_name: str, prompt: str, reply: str) -> None:
    """
    Save a user's message and the bot's reply, creating the user or updating their name.
    """
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users (discord_id, display_name)
                VALUES (%s, %s)
                ON CONFLICT (discord_id) DO UPDATE
                SET display_name = EXCLUDED.display_name, updated_at = CURRENT_TIMESTAMP
                WHERE users.display_name IS DISTINCT FROM EXCLUDED.display_name
                """,
                (discord_id, display_name),
            )
            cursor.executemany(
                "INSERT INTO conversations (discord_id, role, content) VALUES (%s, %s, %s)",
                [(discord_id, "user", prompt), (discord_id, "assistant", reply)],
            )
    finally:
        return_database_connection(conn)
