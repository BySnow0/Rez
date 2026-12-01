"""Small shared helpers: durations, embeds, permission hierarchy."""

from __future__ import annotations

import re

import discord
from discord.ext import commands

# Palette — monochrome base with a few semantic accents.
WHITE = 0xFFFFFF
OK = 0x23A559
WARN = 0xF0B232
DANGER = 0xED4245
INFO = 0x5865F2

_DURATION = re.compile(r"(\d+)\s*(w|d|h|m|s)", re.I)
_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text: str | None) -> int | None:
    """'1h30m' -> 5400. Returns None if nothing parseable."""
    if not text:
        return None
    text = text.strip().lower()
    if text.isdigit():
        return int(text) * 60  # bare number = minutes
    total, pos = 0, 0
    for match in _DURATION.finditer(text):
        if text[pos:match.start()].strip():
            return None
        total += int(match.group(1)) * _UNITS[match.group(2).lower()]
        pos = match.end()
    if text[pos:].strip() or total == 0:
        return None
    return total


def fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds <= 0:
        return "0s"
    parts = []
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        if seconds >= size:
            value, seconds = divmod(seconds, size)
            parts.append(f"{value}{unit}")
    return " ".join(parts[:2])


def embed(description: str | None = None, *, title: str | None = None,
          color: int = WHITE) -> discord.Embed:
    return discord.Embed(title=title, description=description, color=color)


def avatar(user: discord.abc.User) -> str:
    return user.display_avatar.url


def money(amount: int) -> str:
    return f"${amount:,}"


class HierarchyError(commands.CheckFailure):
    pass


def ensure_can_act(ctx: commands.Context, target: discord.Member) -> None:
    """Raise HierarchyError if the author or the bot cannot act on target."""
    guild = ctx.guild
    if target.id == ctx.author.id:
        raise HierarchyError("You can't do that to yourself.")
    if target.id == guild.owner_id:
        raise HierarchyError("You can't act on the server owner.")
    if ctx.author.id != guild.owner_id and target.top_role >= ctx.author.top_role:
        raise HierarchyError("That member's top role is equal to or above yours.")
    if target.top_role >= guild.me.top_role:
        raise HierarchyError("That member's top role is above mine — move my role higher.")


def guild_owner_only():
    """Only the server owner (or a bot owner) may pass. Used for anti-nuke settings,
    so a compromised admin cannot simply switch the protection off."""
    async def predicate(ctx: commands.Context) -> bool:
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        if ctx.author.id == ctx.guild.owner_id or await ctx.bot.is_owner(ctx.author):
            return True
        raise commands.CheckFailure("Only the server owner can change anti-nuke settings.")
    return commands.check(predicate)


DANGEROUS_PERMS = (
    "administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members",
    "kick_members", "manage_webhooks", "mention_everyone", "moderate_members",
)


def is_dangerous(role: discord.Role) -> bool:
    perms = role.permissions
    return any(getattr(perms, p) for p in DANGEROUS_PERMS)
