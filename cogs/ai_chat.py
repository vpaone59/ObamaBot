"""
Obama AI Cog for ObamaBot by Vincent Paone https://github.com/vpaone59

Chat with an AI that replies in the style of Barack Obama, using Ollama.
Remembers the recent conversation with each user.
"""

import asyncio
import os
import random
import re
import time
from pathlib import Path

import discord
import httpx
import ollama
import psycopg2
from discord import Interaction, app_commands
from discord.ext import commands

from utils.conversations import get_recent_messages, save_exchange
from utils.logging_config import create_new_logger

logger = create_new_logger(__name__)

OLLAMA_API_URL = os.getenv("OLLAMA_API_URL")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:1b")
OLLAMA_OPTIONS = {"temperature": 0.7, "num_ctx": 2048}
OLLAMA_TIMEOUT_SECONDS = 60
# Errors from an unreachable, slow or failing Ollama server
OLLAMA_ERRORS = (ollama.ResponseError, ConnectionError, httpx.HTTPError)

SYSTEM_PROMPT_FILE = Path("./system_prompt.txt")
FALLBACK_SYSTEM_PROMPT = (
    "You are Barack Obama, the 44th President of the United States."
)

# Older messages are cut to this length so long ones don't crowd out the context window
MAX_HISTORY_MESSAGE_CHARS = 500
DISCORD_MESSAGE_LIMIT = 2000
FAILED_REPLY = "I'm unable to generate a response right now. Please try again."

# Catch requests for code, scripts, regex, SQL queries, etc. and refuse them.
CODE_REQUEST = re.compile(
    r"\b(write|make|create|generate|build|give|show|send|code|need|want)\b.{0,60}"
    r"\b(code|script|program|function|one-?liner|regex|(sql|bash|shell) (query|command))\b",
    re.IGNORECASE | re.DOTALL,
)
CODE_REFUSALS = (
    "Now, look, I've been asked to do a lot of things in my career, but writing code isn't one of them. ",
    "I had a whole administration, and not once did anybody hand me the keyboard.",
    "Let me be clear: I do speeches, not scripts.",
    "I appreciate the confidence, but the last time I touched a computer, three agencies had to get involved.",
)


def load_system_prompt() -> str:
    try:
        return SYSTEM_PROMPT_FILE.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        logger.warning(
            "Could not read %s, using the fallback prompt", SYSTEM_PROMPT_FILE
        )
        return FALLBACK_SYSTEM_PROMPT


def strip_speaker_prefix(text: str, user_name: str) -> str:
    """Remove a leading "ObamaBot:" or "<user_name>:" the model may echo."""
    pattern = rf"^\s*(ObamaBot|{re.escape(user_name)})\s*:\s*"
    return re.sub(pattern, "", text.strip(), flags=re.IGNORECASE).strip()


def is_code_request(query: str) -> bool:
    """Whether the user is asking the bot to write code, e.g. "write me a python script"."""
    return CODE_REQUEST.search(query) is not None


def shorten(content: str) -> str:
    if len(content) <= MAX_HISTORY_MESSAGE_CHARS:
        return content
    return content[:MAX_HISTORY_MESSAGE_CHARS] + "..."


class AIChat(commands.Cog):
    """
    Chat with ObamaBot
    """

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.client = ollama.AsyncClient(
            host=OLLAMA_API_URL, timeout=OLLAMA_TIMEOUT_SECONDS
        )
        self.system_prompt = load_system_prompt()

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        await self.check_model_available()

    async def check_model_available(self) -> None:
        try:
            response = await self.client.list()
        except OLLAMA_ERRORS:
            logger.warning(
                "Ollama is not reachable at %s. Chat won't work until it is running",
                OLLAMA_API_URL,
            )
            return

        models = [model.model for model in response.models]
        if OLLAMA_MODEL in models:
            logger.info("Ollama model %s is available", OLLAMA_MODEL)
        else:
            logger.warning(
                "Ollama model %s not found | Available: %s",
                OLLAMA_MODEL,
                ", ".join(models),
            )

    @app_commands.command(name="askobama", description="Ask ObamaBot a question")
    async def askobama(self, interaction: Interaction, query: str) -> None:
        await interaction.response.defer()
        reply = await self.reply_to(interaction.user, query)
        await interaction.followup.send(
            reply, allowed_mentions=discord.AllowedMentions.none()
        )

    @commands.command(aliases=["obama", "askobama"])
    async def chat(self, ctx: commands.Context, *, query: str | None = None) -> None:
        """
        Ask ObamaBot a question, e.g. !obama What do you think about pineapple on pizza?
        """
        if not query or query.isspace():
            await ctx.send(
                "Please provide a question after the command. Example: `!obama What do you think about climate change?`"
            )
            return

        async with ctx.typing():
            reply = await self.reply_to(ctx.author, query)
        await ctx.send(reply, allowed_mentions=discord.AllowedMentions.none())

    async def reply_to(self, user: discord.abc.User, query: str) -> str:
        """
        Generate a reply to a user's message with their recent history, and save the exchange.
        Requests for code get a canned refusal and are not saved.
        """
        if is_code_request(query):
            logger.info("Refused a code request from user %s", user.id)
            return random.choice(CODE_REFUSALS)

        try:
            history = await asyncio.to_thread(get_recent_messages, user.id)
        except psycopg2.Error:
            logger.exception("Could not load conversation history for user %s", user.id)
            history = []

        reply = await self.generate_reply(query, user.display_name, history)
        if not reply:
            return FAILED_REPLY

        try:
            await asyncio.to_thread(
                save_exchange, user.id, user.display_name, query, reply
            )
        except psycopg2.Error:
            logger.exception("Could not save conversation for user %s", user.id)

        return reply[:DISCORD_MESSAGE_LIMIT]

    async def generate_reply(
        self, query: str, user_name: str, history: list[dict[str, str]]
    ) -> str:
        """
        Ask the model for a reply. Returns an empty string if Ollama fails.
        """
        messages = [
            {
                "role": "system",
                "content": self.system_prompt.replace("{USER_NAME}", user_name),
            },
            *(
                {"role": message["role"], "content": shorten(message["content"])}
                for message in history
            ),
            {"role": "user", "content": query},
        ]

        start = time.perf_counter()
        try:
            response = await self.client.chat(
                model=OLLAMA_MODEL,
                messages=messages,
                options=OLLAMA_OPTIONS,
                think=False,
            )
        except OLLAMA_ERRORS:
            logger.exception("Ollama chat request failed | Model: %s", OLLAMA_MODEL)
            return ""

        reply = strip_speaker_prefix(response.message.content or "", user_name)
        logger.info(
            "AI reply generated | Model: %s | History: %d | Length: %d | Time: %.2fs",
            OLLAMA_MODEL,
            len(history),
            len(reply),
            time.perf_counter() - start,
        )
        if "```" in reply:
            logger.info("AI reply contained code, sending a refusal instead")
            return random.choice(CODE_REFUSALS)
        return reply


async def setup(bot: commands.Bot) -> None:
    """
    Add the cog to the bot, only if an Ollama URL is set
    """
    if not OLLAMA_API_URL:
        logger.warning("OLLAMA_API_URL is not set. Chat feature not loaded.")
        return
    await bot.add_cog(AIChat(bot))
