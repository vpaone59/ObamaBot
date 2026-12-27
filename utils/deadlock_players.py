"""
https://github.com/vpaone59

Deadlock channels and linked players, stored in the deadlock_channels and deadlock_players tables.
"""

from datetime import datetime
from typing import NamedTuple

from .db_helper import get_database_connection, return_database_connection


class DeadlockChannel(NamedTuple):
    channel_id: int
    role_id: int


class DeadlockPlayer(NamedTuple):
    guild_id: int
    discord_id: int
    account_id: int
    enabled: bool
    enabled_at: datetime
    last_match_id: int


class TrackedPlayer(NamedTuple):
    guild_id: int
    discord_id: int
    account_id: int
    enabled_at: datetime
    last_match_id: int
    channel_id: int


def set_channel(guild_id: int, channel_id: int, role_id: int, updated_by: int) -> None:
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO deadlock_channels (guild_id, channel_id, role_id, updated_by)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (guild_id) DO UPDATE
                SET channel_id = EXCLUDED.channel_id,
                    role_id = EXCLUDED.role_id,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (guild_id, channel_id, role_id, updated_by),
            )
    finally:
        return_database_connection(conn)


def get_channel(guild_id: int) -> DeadlockChannel | None:
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                "SELECT channel_id, role_id FROM deadlock_channels WHERE guild_id = %s",
                (guild_id,),
            )
            row = cursor.fetchone()
    finally:
        return_database_connection(conn)
    return DeadlockChannel(*row) if row else None


def get_player(guild_id: int, discord_id: int) -> DeadlockPlayer | None:
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT guild_id, discord_id, account_id, enabled, enabled_at, last_match_id
                FROM deadlock_players
                WHERE guild_id = %s AND discord_id = %s
                """,
                (guild_id, discord_id),
            )
            row = cursor.fetchone()
    finally:
        return_database_connection(conn)
    return DeadlockPlayer(*row) if row else None


def enable_tracking(guild_id: int, discord_id: int, account_id: int) -> None:
    """
    Link a user to a Steam account and turn on post-game posts from now on.
    """
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO deadlock_players (guild_id, discord_id, account_id)
                VALUES (%s, %s, %s)
                ON CONFLICT (guild_id, discord_id) DO UPDATE
                SET account_id = EXCLUDED.account_id,
                    enabled = TRUE,
                    enabled_at = CURRENT_TIMESTAMP
                """,
                (guild_id, discord_id, account_id),
            )
    finally:
        return_database_connection(conn)


def save_account(guild_id: int, discord_id: int, account_id: int) -> None:
    """
    Remember a user's Steam account without turning posts on. Someone already tracked
    stays tracked, and only games from now on are posted for a changed account.
    """
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO deadlock_players (guild_id, discord_id, account_id, enabled)
                VALUES (%s, %s, %s, FALSE)
                ON CONFLICT (guild_id, discord_id) DO UPDATE
                SET account_id = EXCLUDED.account_id,
                    enabled_at = CASE
                        WHEN deadlock_players.account_id = EXCLUDED.account_id
                        THEN deadlock_players.enabled_at
                        ELSE CURRENT_TIMESTAMP
                    END
                """,
                (guild_id, discord_id, account_id),
            )
    finally:
        return_database_connection(conn)


def disable_tracking(guild_id: int, discord_id: int) -> None:
    """
    Turn off post-game posts. The Steam account stays linked for /deadlock stats.
    """
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                "UPDATE deadlock_players SET enabled = FALSE WHERE guild_id = %s AND discord_id = %s",
                (guild_id, discord_id),
            )
    finally:
        return_database_connection(conn)


def disable_guild_tracking(guild_id: int) -> int:
    """
    Turn off post-game posts for everyone in a server, for when its Deadlock channel
    is deleted. Accounts stay linked. Returns how many players were turned off.
    """
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                "UPDATE deadlock_players SET enabled = FALSE WHERE guild_id = %s AND enabled",
                (guild_id,),
            )
            count = cursor.rowcount
    finally:
        return_database_connection(conn)
    return count


def get_tracked_players() -> list[TrackedPlayer]:
    """
    Every opted in player in a server that has a Deadlock channel.
    """
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT p.guild_id, p.discord_id, p.account_id, p.enabled_at,
                       p.last_match_id, c.channel_id
                FROM deadlock_players p
                JOIN deadlock_channels c ON c.guild_id = p.guild_id
                WHERE p.enabled
                """
            )
            rows = cursor.fetchall()
    finally:
        return_database_connection(conn)
    return [TrackedPlayer(*row) for row in rows]


def set_last_match(guild_id: int, discord_id: int, match_id: int) -> None:
    conn = get_database_connection()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE deadlock_players SET last_match_id = %s
                WHERE guild_id = %s AND discord_id = %s AND last_match_id < %s
                """,
                (match_id, guild_id, discord_id, match_id),
            )
    finally:
        return_database_connection(conn)
