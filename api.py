"""
FastAPI server that exposes read-only bot stats.
"""

from typing import Annotated, TypeAlias

import discord
import uvicorn
from discord.ext import commands
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel

from utils.logging_config import create_new_logger

logger = create_new_logger(__name__)


class ServerInfo(BaseModel):
    server_id: str
    name: str
    member_count: int | None
    description: str | None
    icon_url: str | None

    @classmethod
    def from_guild(cls, guild: discord.Guild) -> "ServerInfo":
        return cls(
            server_id=str(guild.id),
            name=guild.name,
            member_count=guild.member_count,
            description=guild.description,
            icon_url=str(guild.icon.url) if guild.icon else None,
        )


def get_bot(request: Request) -> commands.Bot:
    return request.app.state.bot


Bot: TypeAlias = Annotated[commands.Bot, Depends(get_bot)]


def get_ready_bot(bot: Bot) -> commands.Bot:
    if not bot.is_ready():
        raise HTTPException(status_code=503, detail="Bot not connected")
    return bot


ReadyBot: TypeAlias = Annotated[commands.Bot, Depends(get_ready_bot)]

router = APIRouter()


@router.get("/health")
async def health_check(bot: Bot) -> dict[str, str]:
    return {"status": "ok", "bot": bot.user.name if bot.is_ready() else "disconnected"}


@router.get("/api/servers", response_model=list[ServerInfo])
async def get_all_servers(bot: ReadyBot) -> list[ServerInfo]:
    return [ServerInfo.from_guild(guild) for guild in bot.guilds]


@router.get("/api/servers/{server_id}", response_model=ServerInfo)
async def get_server(bot: ReadyBot, server_id: int) -> ServerInfo:
    guild = bot.get_guild(server_id)
    if not guild:
        raise HTTPException(status_code=404, detail="Server not found")
    return ServerInfo.from_guild(guild)


def create_app(bot: commands.Bot) -> FastAPI:
    app = FastAPI(title="ObamaBot API", version="1.0.0")
    app.state.bot = bot
    app.include_router(router)
    return app


def create_api_server(bot: commands.Bot, host: str, port: int) -> uvicorn.Server:
    config = uvicorn.Config(create_app(bot), host=host, port=port, log_level="info")
    return uvicorn.Server(config)
