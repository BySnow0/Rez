"""Rez — security-first Discord bot. Entry point."""

import asyncio
import logging
import sys

import discord

from api import start_api
from core import config
from core.bot import RezBot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logging.getLogger("discord.gateway").setLevel(logging.WARNING)
logging.getLogger("werkzeug").setLevel(logging.WARNING)


async def main() -> None:
    if not config.TOKEN:
        sys.exit("DISCORD_TOKEN is missing. Copy backend/.env.example to backend/.env and fill it in.")
    bot = RezBot()
    start_api(lambda: bot.snapshot)
    async with bot:
        await bot.start(config.TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except discord.LoginFailure:
        sys.exit("Discord rejected the token. Check DISCORD_TOKEN in backend/.env.")
    except discord.PrivilegedIntentsRequired:
        sys.exit("Enable the SERVER MEMBERS and MESSAGE CONTENT intents in the Discord Developer Portal.")
