"""
Deadlock Cog for ObamaBot by Vincent Paone https://github.com/vpaone59

Post Deadlock games to a server channel for players who opt in, and look up stats.
Uses the Deadlock API https://api.deadlock-api.com
"""

import asyncio
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

import discord
import httpx
import psycopg2
from discord import app_commands
from discord.ext import commands, tasks

from utils.deadlock_api import (
    DeadlockAPI,
    LifetimeStats,
    brawl_rounds,
    mode_label,
    parse_account_id,
    player_won,
    rank_name,
    result_label,
    summarize_hero_stats,
)
from utils.deadlock_players import (
    TrackedPlayer,
    disable_guild_tracking,
    disable_tracking,
    enable_tracking,
    get_channel,
    get_player,
    get_tracked_players,
    save_account,
    set_channel,
    set_last_match,
)
from utils.logging_config import create_new_logger

logger = create_new_logger(__name__)

# /deadlock stats mode choice -> (label, game_mode, match_mode)
STATS_MODES: dict[str, tuple[str, str, str | None]] = {
    "normal": ("Normal", "normal", None),
    "street_brawl": ("Street Brawl", "street_brawl", None),
    "ranked": ("Ranked", "normal", "ranked"),
}
CHANNEL_NAME = "deadlock"
ROLE_NAME = "Deadlock"
# Without an API key, live Steam match history allows 10 requests an hour per IP
CHECK_MINUTES = 10
# Hero and rank names are reloaded this often so new heroes show up without a restart
ASSET_REFRESH = timedelta(days=1)
# How long to stop asking for refetches after the API says no, when it doesn't say how long
REFETCH_BACKOFF = timedelta(hours=1)
API_DOWN_MESSAGE = "Couldn't reach the Deadlock API right now. Try again in a bit."
STALE_HISTORY_NOTE = "Couldn't get a fresh copy from Steam right now, so this might not be the very latest game."
FRIEND_CODE_HINT = (
    "Use your Steam friend code (on Steam's Add a Friend page) or a "
    "`steamcommunity.com/profiles/...` link. Custom `/id/` links aren't supported."
)


def format_duration(seconds: int) -> str:
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes}:{seconds:02d}"


def format_mode_stats(stats: LifetimeStats) -> str:
    hours = stats.seconds_played // 3600
    return "\n".join(
        [
            f"{stats.matches:,} games - {stats.wins / stats.matches:.0%} wins",
            f"K/D/A {stats.kills / stats.matches:.1f} / {stats.deaths / stats.matches:.1f} / {stats.assists / stats.matches:.1f}",
            f"{hours:,} hour{'' if hours == 1 else 's'}",
        ]
    )


def format_souls(net_worth: int) -> str:
    return f"{net_worth / 1000:.1f}k" if net_worth >= 1000 else str(net_worth)


@app_commands.guild_only()
class Deadlock(
    commands.GroupCog, group_name="deadlock", group_description="Deadlock stats"
):
    """
    Deadlock post-game stats and lookups
    """

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.api = DeadlockAPI()
        self.heroes: dict[int, dict[str, str | None]] = {}
        self.rank_tiers: dict[int, str] = {}
        self.assets_loaded_at: datetime | None = None
        self.refetch_blocked_until: datetime | None = None

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        """
        Turn off tracking for the server when its Deadlock channel is deleted.
        """
        try:
            saved = await asyncio.to_thread(get_channel, channel.guild.id)
            if saved is None or saved.channel_id != channel.id:
                return
            await self.turn_off_guild(channel.guild.id)
        except psycopg2.Error:
            logger.exception(
                "Could not turn off Deadlock tracking for server %s", channel.guild.id
            )

    async def turn_off_guild(self, guild_id: int) -> None:
        count = await asyncio.to_thread(disable_guild_tracking, guild_id)
        logger.info(
            "Deadlock channel in server %s is gone, turned off tracking for %d players",
            guild_id,
            count,
        )

    async def cog_load(self) -> None:
        self.post_new_games.start()

    async def cog_unload(self) -> None:
        self.post_new_games.cancel()
        await self.api.close()

    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        # discord.py's command tree logs the traceback, this only answers the user
        if isinstance(error, app_commands.MissingPermissions):
            message = "Only server admins can do that."
        elif isinstance(error, app_commands.BotMissingPermissions):
            message = (
                "I need the Manage Channels and Manage Roles permissions for that."
            )
        else:
            message = "Something went wrong. Try again in a bit."

        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)

    async def load_assets(self) -> None:
        """
        Load hero and rank names, and reload them once they're a day old.
        If a reload fails the old names are kept. Lookups fall back to IDs until
        the first load succeeds.
        """
        now = datetime.now(UTC)
        if self.assets_loaded_at and now - self.assets_loaded_at < ASSET_REFRESH:
            return
        try:
            self.heroes, self.rank_tiers = await asyncio.gather(
                self.api.heroes(), self.api.rank_tiers()
            )
        except httpx.HTTPError:
            logger.warning("Could not load Deadlock hero and rank names")
            return
        self.assets_loaded_at = now

    def hero_name(self, hero_id: int) -> str:
        return (self.heroes.get(hero_id) or {}).get("name") or f"Hero {hero_id}"

    def match_embed(
        self, entries: list[tuple[int | None, dict[str, Any]]]
    ) -> discord.Embed:
        """
        One embed for a match, with a field for each (discord_id, match history entry).
        discord_id is None for an account looked up by friend code.
        """
        match = entries[0][1]
        results = {player_won(entry) for _, entry in entries}
        if results == {True}:
            color = discord.Color.green()
        elif results == {False}:
            color = discord.Color.red()
        else:
            color = discord.Color.greyple()

        embed = discord.Embed(
            title="Deadlock match",
            color=color,
            timestamp=datetime.fromtimestamp(match["start_time"], UTC),
        )
        for discord_id, entry in entries:
            result = result_label(entry)
            stat_line = " - ".join(
                [
                    f"K/D/A {entry['player_kills']}/{entry['player_deaths']}/{entry['player_assists']}",
                    f"Souls {format_souls(entry['net_worth'])}",
                    f"Last hits {entry['last_hits']}",
                    f"Denies {entry['denies']}",
                ]
            )
            rounds = brawl_rounds(entry)
            if rounds:
                stat_line = f"Rounds {rounds} - {stat_line}"
            player = (
                f"<@{discord_id}>"
                if discord_id
                else f"Friend code {entry['account_id']}"
            )
            lines = [player, stat_line]
            if entry.get("ranked_display_badge"):
                lines.append(
                    f"Rank {rank_name(entry['ranked_display_badge'], self.rank_tiers)}"
                )
            embed.add_field(
                name=f"{result} as {self.hero_name(entry['hero_id'])} - {mode_label(entry)}",
                value="\n".join(lines),
                inline=False,
            )

        embed.set_footer(
            text=f"Match {match['match_id']} - {format_duration(match['match_duration_s'])}"
        )
        icon = (self.heroes.get(match["hero_id"]) or {}).get("icon")
        if len(entries) == 1 and icon:
            embed.set_thumbnail(url=icon)
        return embed

    async def linked_account_or_reply(
        self, interaction: discord.Interaction, member: discord.abc.User
    ) -> int | None:
        """
        Return the member's linked Steam account, or tell the user they haven't linked one.
        """
        player = await asyncio.to_thread(get_player, interaction.guild_id, member.id)
        if player:
            return player.account_id

        who = (
            "You haven't"
            if member == interaction.user
            else f"{member.display_name} hasn't"
        )
        await interaction.response.send_message(
            f"{who} linked a Deadlock account. Link one with `/deadlock link`.",
            ephemeral=True,
        )
        return None

    @app_commands.command(
        name="setup",
        description="Create the Deadlock channel and the role that can see it",
    )
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.checks.bot_has_permissions(manage_channels=True, manage_roles=True)
    async def setup_channel(self, interaction: discord.Interaction) -> None:
        """
        Create (or repair) a channel only the Deadlock role can see, so the rest of
        the server never sees the posts. Admins hand out the role by hand.
        Running it again reuses the saved channel and role if they still exist.
        """
        guild = interaction.guild
        await interaction.response.defer(ephemeral=True)
        saved = await asyncio.to_thread(get_channel, guild.id)
        reason = f"/deadlock setup by {interaction.user}"

        role = guild.get_role(saved.role_id) if saved else None
        if role is None:
            role = await guild.create_role(name=ROLE_NAME, reason=reason)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            role: discord.PermissionOverwrite(view_channel=True),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, embed_links=True
            ),
        }
        channel = guild.get_channel(saved.channel_id) if saved else None
        if channel is None:
            channel = await guild.create_text_channel(
                CHANNEL_NAME,
                overwrites=overwrites,
                category=getattr(interaction.channel, "category", None),
                topic="Deadlock games for players who opt in with /deadlock track",
                reason=reason,
            )
        else:
            # Only touch these three, so any overwrites an admin added stay
            for target, overwrite in overwrites.items():
                await channel.set_permissions(
                    target, overwrite=overwrite, reason=reason
                )

        await asyncio.to_thread(
            set_channel, guild.id, channel.id, role.id, interaction.user.id
        )
        await interaction.followup.send(
            f"Deadlock games go in {channel.mention}, which only {role.mention} can see. "
            "Give the role to anyone who wants in, then they opt in with `/deadlock track` from any channel.",
            ephemeral=True,
        )

    @app_commands.command(
        name="track", description="Turn posting your Deadlock games on or off"
    )
    @app_commands.describe(
        account="Your Steam friend code or profile link. Not needed after /deadlock link"
    )
    async def track(
        self, interaction: discord.Interaction, account: str | None = None
    ) -> None:
        guild_id, user = interaction.guild_id, interaction.user

        saved = await asyncio.to_thread(get_channel, guild_id)
        if saved is None:
            await interaction.response.send_message(
                "An admin needs to set up the Deadlock channel first with `/deadlock setup`.",
                ephemeral=True,
            )
            return
        if interaction.guild.get_channel(saved.channel_id) is None:
            await interaction.response.send_message(
                "The Deadlock channel was deleted. An admin can make a new one with `/deadlock setup`.",
                ephemeral=True,
            )
            return
        where = f"<#{saved.channel_id}>"

        player = await asyncio.to_thread(get_player, guild_id, user.id)

        if account is None:
            if player is None:
                await interaction.response.send_message(
                    f"Add your account the first time: `/deadlock track account:<friend code>`. {FRIEND_CODE_HINT}",
                    ephemeral=True,
                )
            elif player.enabled:
                await asyncio.to_thread(disable_tracking, guild_id, user.id)
                await interaction.response.send_message(
                    f"Your Deadlock games won't be posted in {where} anymore.",
                    ephemeral=True,
                )
            else:
                await asyncio.to_thread(
                    enable_tracking, guild_id, user.id, player.account_id
                )
                await interaction.response.send_message(
                    f"Your Deadlock games will be posted in {where}.",
                    ephemeral=True,
                )
            return

        account_id = parse_account_id(account)
        if account_id is None:
            await interaction.response.send_message(
                f"That isn't a Steam account I can use. {FRIEND_CODE_HINT}",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        await asyncio.to_thread(enable_tracking, guild_id, user.id, account_id)
        message = f"Your Deadlock games will be posted in {where}."
        try:
            if not await self.api.match_history(account_id):
                message += " No games were found for that account yet, so double check the friend code."
        except httpx.HTTPError:
            logger.warning("Could not check match history for account %s", account_id)
        await interaction.followup.send(message, ephemeral=True)

    @app_commands.command(
        name="link", description="Save your Steam account for Deadlock commands"
    )
    @app_commands.describe(
        account="Your Steam friend code or steamcommunity.com/profiles link"
    )
    async def link(self, interaction: discord.Interaction, account: str) -> None:
        """
        Save or change the user's account without turning posts on.
        """
        account_id = parse_account_id(account)
        if account_id is None:
            await interaction.response.send_message(
                f"That isn't a Steam account I can use. {FRIEND_CODE_HINT}",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        guild_id, user_id = interaction.guild_id, interaction.user.id
        await asyncio.to_thread(save_account, guild_id, user_id, account_id)
        player = await asyncio.to_thread(get_player, guild_id, user_id)

        message = f"Saved friend code {account_id}"
        try:
            name = await self.api.steam_name(account_id)
            if name:
                message += f" (Steam name: {discord.utils.escape_markdown(name)})"
        except httpx.HTTPError:
            logger.warning("Could not look up Steam name for account %s", account_id)
        message += ". `/deadlock last` and `/deadlock stats` will use it."
        if player.enabled:
            message += " Your game posts now follow this account."
        else:
            message += " To post your games automatically, run `/deadlock track`."
        await interaction.followup.send(
            message, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @app_commands.command(name="stats", description="Lifetime Deadlock stats")
    @app_commands.describe(
        member="Whose stats to show. Defaults to you",
        mode="Which games to count. Defaults to normal and Street Brawl side by side",
    )
    @app_commands.choices(
        mode=[
            app_commands.Choice(name=label, value=value)
            for value, (label, _, _) in STATS_MODES.items()
        ]
    )
    async def stats(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
        mode: str | None = None,
    ) -> None:
        member = member or interaction.user
        account_id = await self.linked_account_or_reply(interaction, member)
        if account_id is None:
            return

        modes = [mode] if mode else ["normal", "street_brawl"]
        await interaction.response.defer()
        await self.load_assets()
        try:
            results = await asyncio.gather(
                *(
                    self.api.hero_stats(
                        account_id,
                        game_mode=STATS_MODES[key][1],
                        match_mode=STATS_MODES[key][2],
                    )
                    for key in modes
                )
            )
        except httpx.HTTPError:
            await interaction.followup.send(API_DOWN_MESSAGE)
            return
        try:
            badge = await self.api.rank_badge(account_id)
        except httpx.HTTPError:
            badge = None

        per_mode = {
            key: summarize_hero_stats(rows)
            for key, rows in zip(modes, results, strict=True)
        }
        overall = summarize_hero_stats([row for rows in results for row in rows])
        labels = [STATS_MODES[key][0] for key in modes]
        if not overall.matches:
            await interaction.followup.send(
                f"No {' or '.join(labels)} games found for {member.display_name} yet."
            )
            return

        embed = discord.Embed(
            title=f"{member.display_name}'s Deadlock stats",
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="Rank",
            value=rank_name(badge, self.rank_tiers) if badge is not None else "Unknown",
            inline=False,
        )
        for key, stats in per_mode.items():
            embed.add_field(
                name=STATS_MODES[key][0],
                value=format_mode_stats(stats) if stats.matches else "No games yet",
            )
        embed.add_field(
            name="Top heroes",
            value="\n".join(
                f"{self.hero_name(hero_id)}: {matches} games, {wins / matches:.0%} wins"
                for hero_id, matches, wins in overall.top_heroes
            ),
            inline=False,
        )
        embed.set_footer(text=f"{' and '.join(labels)} games")
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="last", description="Stats from the most recent Deadlock game"
    )
    @app_commands.describe(
        member="Whose game to show. Defaults to you",
        account="Any Steam friend code or steamcommunity.com/profiles link, no linking needed",
    )
    async def last(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
        account: str | None = None,
    ) -> None:
        if member and account:
            await interaction.response.send_message(
                "Pick a member or an account, not both.", ephemeral=True
            )
            return

        if account:
            account_id = parse_account_id(account)
            if account_id is None:
                await interaction.response.send_message(
                    f"That isn't a Steam account I can use. {FRIEND_CODE_HINT}",
                    ephemeral=True,
                )
                return
            discord_id, who = None, f"friend code {account_id}"
        else:
            member = member or interaction.user
            account_id = await self.linked_account_or_reply(interaction, member)
            if account_id is None:
                return
            discord_id, who = member.id, member.display_name

        await interaction.response.defer()
        await self.load_assets()
        history = await self.refetched_history(account_id)
        is_fresh = history is not None
        if history is None:
            try:
                history = await self.api.match_history(account_id)
            except httpx.HTTPError:
                await interaction.followup.send(API_DOWN_MESSAGE)
                return

        if not history:
            await interaction.followup.send(f"No Deadlock games found for {who} yet.")
            return
        note = None if is_fresh else STALE_HISTORY_NOTE
        await interaction.followup.send(
            note, embed=self.match_embed([(discord_id, history[0])])
        )

    async def refetched_history(self, account_id: int) -> list[dict[str, Any]] | None:
        """
        Match history pulled from Steam right away, or None when the API won't do a
        refetch right now. A refused refetch pauses them for as long as the API asks.
        A refetch also updates the stored history the post loop reads.
        """
        now = datetime.now(UTC)
        if self.refetch_blocked_until and now < self.refetch_blocked_until:
            return None
        try:
            return await self.api.match_history(account_id, force_refetch=True)
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 429:
                retry_after = error.response.headers.get("Retry-After", "")
                wait = (
                    timedelta(seconds=int(retry_after))
                    if retry_after.isdigit()
                    else REFETCH_BACKOFF
                )
                self.refetch_blocked_until = now + wait
                logger.info(
                    "Deadlock refetch limit hit, pausing refetches for %s", wait
                )
            else:
                logger.warning(
                    "Deadlock refetch failed with status %s", error.response.status_code
                )
        except httpx.RequestError:
            logger.warning("Deadlock refetch request failed")
        return None

    @tasks.loop(minutes=CHECK_MINUTES)
    async def post_new_games(self) -> None:
        """
        Post each tracked player's most recent game to their server's Deadlock channel,
        unless it was already posted or played before they opted in. Older games missed
        while the bot was offline are skipped. Friends in the same match get one post.
        """
        try:
            players = await asyncio.to_thread(get_tracked_players)
        except psycopg2.Error:
            logger.exception("Could not load tracked Deadlock players")
            return
        players = await self.drop_missing_channels(players)
        if not players:
            return

        await self.load_assets()

        by_account: dict[int, list[TrackedPlayer]] = defaultdict(list)
        for player in players:
            by_account[player.account_id].append(player)

        # (channel_id, match_id) -> [(discord_id, match history entry)]
        posts: dict[tuple[int, int], list[tuple[int, dict[str, Any]]]] = defaultdict(
            list
        )
        last_matches: list[tuple[TrackedPlayer, int]] = []

        for account_id, account_players in by_account.items():
            try:
                history = await self.api.match_history(account_id)
            except httpx.HTTPError:
                logger.warning(
                    "Could not load Deadlock match history for account %s", account_id
                )
                continue

            if not history:
                continue
            latest = max(history, key=lambda match: match["match_id"])

            for player in account_players:
                already_posted = latest["match_id"] <= player.last_match_id
                before_opt_in = latest["start_time"] < player.enabled_at.timestamp()
                if already_posted or before_opt_in:
                    continue
                last_matches.append((player, latest["match_id"]))
                posts[(player.channel_id, latest["match_id"])].append(
                    (player.discord_id, latest)
                )

        oldest_first = sorted(
            posts.items(), key=lambda post: post[1][0][1]["start_time"]
        )
        for (channel_id, match_id), entries in oldest_first:
            channel = self.bot.get_channel(channel_id)
            try:
                await channel.send(embed=self.match_embed(entries))
            except discord.DiscordException:
                logger.exception(
                    "Could not post Deadlock match %s to channel %s",
                    match_id,
                    channel_id,
                )
                continue
            match = entries[0][1]
            ended = match["start_time"] + match["match_duration_s"]
            logger.info(
                "Posted Deadlock match %s, %d minutes after it ended",
                match_id,
                (datetime.now(UTC).timestamp() - ended) // 60,
            )

        for player, match_id in last_matches:
            await asyncio.to_thread(
                set_last_match, player.guild_id, player.discord_id, match_id
            )

    async def drop_missing_channels(
        self, players: list[TrackedPlayer]
    ) -> list[TrackedPlayer]:
        """
        Catch Deadlock channels deleted while the bot was offline and turn off
        tracking for those servers. Servers that are unavailable or that the bot
        left are skipped without changing anything.
        """
        usable: list[TrackedPlayer] = []
        gone: set[int] = set()
        for player in players:
            guild = self.bot.get_guild(player.guild_id)
            if guild is None or guild.unavailable:
                continue
            if guild.get_channel(player.channel_id) is None:
                gone.add(player.guild_id)
                continue
            usable.append(player)

        for guild_id in gone:
            try:
                await self.turn_off_guild(guild_id)
            except psycopg2.Error:
                logger.exception(
                    "Could not turn off Deadlock tracking for server %s", guild_id
                )
        return usable

    @post_new_games.before_loop
    async def before_post_new_games(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    """
    Add the cog to the bot
    """
    await bot.add_cog(Deadlock(bot))
