"""Channel locking that remembers each channel's previous state, so unlocking
restores exactly what was there (and never opens channels that were already closed)."""

from __future__ import annotations

import discord

_ENCODE = {True: "allow", False: "deny", None: "none"}
_DECODE = {v: k for k, v in _ENCODE.items()}


async def lock_channel(db, channel: discord.TextChannel, reason: str) -> bool:
    everyone = channel.guild.default_role
    overwrite = channel.overwrites_for(everyone)
    if overwrite.send_messages is False:
        return False  # already closed by someone else; leave it alone
    exists = await db.fetchone(
        "SELECT 1 FROM lockdowns WHERE guild_id = ? AND channel_id = ?", channel.guild.id, channel.id)
    if exists:
        return False
    previous = overwrite.send_messages
    overwrite.send_messages = False
    overwrite.send_messages_in_threads = False
    overwrite.create_public_threads = False
    await channel.set_permissions(everyone, overwrite=overwrite, reason=reason)
    await db.execute(
        "INSERT INTO lockdowns (guild_id, channel_id, previous) VALUES (?, ?, ?)",
        channel.guild.id, channel.id, _ENCODE[previous])
    return True


async def unlock_channel(db, channel: discord.TextChannel, reason: str) -> bool:
    row = await db.fetchone(
        "SELECT previous FROM lockdowns WHERE guild_id = ? AND channel_id = ?",
        channel.guild.id, channel.id)
    if not row:
        return False
    everyone = channel.guild.default_role
    overwrite = channel.overwrites_for(everyone)
    overwrite.send_messages = _DECODE[row["previous"]]
    overwrite.send_messages_in_threads = None
    overwrite.create_public_threads = None
    await channel.set_permissions(
        everyone, overwrite=None if overwrite.is_empty() else overwrite, reason=reason)
    await db.execute("DELETE FROM lockdowns WHERE guild_id = ? AND channel_id = ?",
                     channel.guild.id, channel.id)
    return True


async def lock_guild(db, guild: discord.Guild, reason: str) -> int:
    count = 0
    for channel in guild.text_channels:
        if not channel.permissions_for(guild.me).manage_roles:
            continue
        try:
            if await lock_channel(db, channel, reason):
                count += 1
        except discord.HTTPException:
            continue
    return count


async def unlock_guild(db, guild: discord.Guild, reason: str) -> int:
    count = 0
    rows = await db.fetchall("SELECT channel_id FROM lockdowns WHERE guild_id = ?", guild.id)
    for row in rows:
        channel = guild.get_channel(row["channel_id"])
        if not isinstance(channel, discord.TextChannel):
            await db.execute("DELETE FROM lockdowns WHERE guild_id = ? AND channel_id = ?",
                             guild.id, row["channel_id"])
            continue
        try:
            if await unlock_channel(db, channel, reason):
                count += 1
        except discord.HTTPException:
            continue
    return count


async def is_locked(db, guild_id: int) -> bool:
    return bool(await db.fetchone("SELECT 1 FROM lockdowns WHERE guild_id = ? LIMIT 1", guild_id))
