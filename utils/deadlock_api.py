"""
https://github.com/vpaone59

Deadlock API client (https://api.deadlock-api.com/docs) and stat helpers for the Deadlock Cog.
"""

import os
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

DEADLOCK_API_URL = "https://api.deadlock-api.com"
# Optional, raises the API's rate limits
DEADLOCK_API_KEY = os.getenv("DEADLOCK_API_KEY")
REQUEST_TIMEOUT_SECONDS = 15

# A Steam account ID (the friend code) is a SteamID64 minus this number
STEAM_ID64_BASE = 76561197960265728
MAX_ACCOUNT_ID = 2**32 - 1
PROFILE_URL = re.compile(r"steamcommunity\.com/profiles/(\d+)")

# player_match_outcome value for a game that didn't count, e.g. someone else left
OUTCOME_NOT_SCORED = 5
# game_mode and match_mode numbers in match history, in the order of the API's
# ActiveMatchGameMode and ActiveMatchMode enums
GAME_MODE_STREET_BRAWL = 4
MATCH_MODE_LABELS = {1: "Unranked", 2: "Private lobby", 3: "vs Bots", 4: "Ranked"}


def parse_account_id(text: str) -> int | None:
    """
    Get a Steam account ID from a friend code, a SteamID64 or a
    steamcommunity.com/profiles/<id> link. Returns None if it isn't one of those.
    """
    text = text.strip()
    if match := PROFILE_URL.search(text):
        number = int(match.group(1))
    elif text.isdigit():
        number = int(text)
    else:
        return None

    if number >= STEAM_ID64_BASE:
        number -= STEAM_ID64_BASE
    return number if 0 < number <= MAX_ACCOUNT_ID else None


def player_won(match: dict[str, Any]) -> bool:
    return match["match_result"] == match["player_team"]


def result_label(match: dict[str, Any]) -> str:
    """
    "Win" or "Loss" for the player's team, noting when they left early or the game didn't count.
    """
    result = "Win" if player_won(match) else "Loss"
    if match.get("abandoned_time_s"):
        return f"{result} (left early)"
    if match["player_match_outcome"] == OUTCOME_NOT_SCORED:
        return f"{result} (not scored)"
    return result


def rank_name(badge: int | None, tier_names: dict[int, str]) -> str:
    """
    Turn a rank badge (tier * 10 + subrank) into a name like "Mystic 3".
    """
    if not badge:
        return "Unranked"
    tier, subrank = divmod(badge, 10)
    return f"{tier_names.get(tier, f'Tier {tier}')} {subrank}"


@dataclass
class LifetimeStats:
    matches: int = 0
    wins: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    seconds_played: int = 0
    # (hero_id, matches, wins), most played first
    top_heroes: list[tuple[int, int, int]] = field(default_factory=list)


def summarize_hero_stats(rows: list[dict[str, Any]], top: int = 3) -> LifetimeStats:
    """
    Add up per hero rows from /v1/players/hero-stats into lifetime totals.
    Rows from several game modes can be mixed, a hero's rows are combined.
    """
    stats = LifetimeStats()
    per_hero: dict[int, list[int]] = {}
    for row in rows:
        stats.matches += row["matches_played"]
        stats.wins += row["wins"]
        stats.kills += row["kills"]
        stats.deaths += row["deaths"]
        stats.assists += row["assists"]
        stats.seconds_played += row["time_played"]
        hero = per_hero.setdefault(row["hero_id"], [0, 0])
        hero[0] += row["matches_played"]
        hero[1] += row["wins"]

    by_matches = sorted(per_hero.items(), key=lambda item: item[1][0], reverse=True)
    stats.top_heroes = [
        (hero_id, matches, wins) for hero_id, (matches, wins) in by_matches[:top]
    ]
    return stats


def mode_label(match: dict[str, Any]) -> str:
    if match["game_mode"] == GAME_MODE_STREET_BRAWL:
        return "Street Brawl"
    return MATCH_MODE_LABELS.get(match["match_mode"], "Other")


def brawl_rounds(match: dict[str, Any]) -> str | None:
    """
    Street Brawl round score from the player's side, like "3 to 2".
    """
    if match["game_mode"] != GAME_MODE_STREET_BRAWL:
        return None
    scores = (match.get("brawl_score_team0"), match.get("brawl_score_team1"))
    if None in scores:
        return None
    own = scores[match["player_team"]]
    other = scores[1 - match["player_team"]]
    return f"{own} to {other}"


class DeadlockAPI:
    """
    Async client for the endpoints the Deadlock Cog uses. Raises httpx.HTTPError on failure.
    """

    def __init__(self) -> None:
        headers = {"X-API-KEY": DEADLOCK_API_KEY} if DEADLOCK_API_KEY else {}
        self.client = httpx.AsyncClient(
            base_url=DEADLOCK_API_URL, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def _get(self, path: str, **params: Any) -> Any:
        response = await self.client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    async def match_history(
        self, account_id: int, force_refetch: bool = False
    ) -> list[dict[str, Any]]:
        """
        A player's matches, newest first. Stored history can be hours behind.
        `force_refetch` pulls it from Steam right away, but the API only allows
        about one of those an hour, so save it for commands people run by hand.
        """
        params = {"force_refetch": "true"} if force_refetch else {}
        return await self._get(f"/v1/players/{account_id}/match-history", **params)

    async def hero_stats(
        self, account_id: int, game_mode: str = "normal", match_mode: str | None = None
    ) -> list[dict[str, Any]]:
        """
        A player's stats on each hero they've played. `game_mode` is `normal` or
        `street_brawl`. `match_mode` defaults to ranked and unranked together.
        """
        params: dict[str, Any] = {"account_ids": account_id, "game_mode": game_mode}
        if match_mode:
            params["match_mode"] = match_mode
        return await self._get("/v1/players/hero-stats", **params)

    async def steam_name(self, account_id: int) -> str | None:
        """
        The account's Steam display name, or None if the API doesn't know it.
        """
        profiles = await self._get("/v1/players/steam", account_ids=account_id)
        return profiles[0]["personaname"] if profiles else None

    async def rank_badge(self, account_id: int) -> int:
        """
        A player's current rank badge, 0 when unranked.
        """
        data = await self._get(f"/v1/players/{account_id}/rank")
        return data["badge"]

    async def heroes(self) -> dict[int, dict[str, str | None]]:
        """
        Hero ID -> {"name", "icon"}.
        """
        data = await self._get("/v1/assets/heroes")
        return {
            hero["id"]: {
                "name": hero["name"],
                "icon": hero["images"].get("icon_image_small"),
            }
            for hero in data
        }

    async def rank_tiers(self) -> dict[int, str]:
        """
        Rank tier -> name, e.g. 5 -> "Mystic".
        """
        data = await self._get("/v1/assets/ranks")
        return {rank["tier"]: rank["name"] for rank in data}
