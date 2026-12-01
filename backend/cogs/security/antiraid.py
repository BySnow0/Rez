"""Anti-raid: detects join floods and blocks throwaway accounts.

When too many accounts join inside the window, raid mode starts for a few minutes:
either every text channel is locked, or every new joiner is kicked. Raid mode ends
by itself (restoring channels) or with /antiraid end.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core import lockdown
from core.utils import DANGER, OK, WARN, embed, fmt_duration

log = logging.getLogger("rez.antiraid")


class AntiRaid(commands.Cog):
    CATEGORY = "Security"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot
        self.joins: dict[int, deque[tuple[float, int]]] = defaultdict(deque)
        self.raid_until: dict[int, float] = {}
        self._end_tasks: dict[int, asyncio.Task] = {}

    def in_raid(self, guild_id: int) -> bool:
        return self.raid_until.get(guild_id, 0) > time.monotonic()

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        guild = member.guild
        s = (await self.bot.get_config(guild.id))["antiraid"]
        if not s["enabled"]:
            return

        # 1. Account-age gate
        min_days = s["min_account_age_days"]
        age = discord.utils.utcnow() - member.created_at
        if min_days and age.days < min_days:
            await self._remove(member, f"account younger than {min_days} day(s)")
            await self.bot.security_event(
                guild, "young_account", member,
                f"Kicked: account is {fmt_duration(age.total_seconds())} old (minimum {min_days}d).")
            return

        # 2. Already in raid mode with kick action
        if self.in_raid(guild.id) and s["action"] == "kick":
            await self._remove(member, "raid in progress")
            await self.bot.db.add_event(guild.id, "raid_kick", member.id, "Kicked during raid mode")
            return

        # 3. Join-rate detection
        now = time.monotonic()
        window = self.joins[guild.id]
        window.append((now, member.id))
        while window and now - window[0][0] > s["join_seconds"]:
            window.popleft()
        if len(window) >= s["join_threshold"] and not self.in_raid(guild.id):
            suspects = [uid for _, uid in window]
            window.clear()
            await self._start_raid(guild, s, suspects)

    async def _remove(self, member: discord.Member, why: str) -> None:
        try:
            await member.send(f"You were removed from **{member.guild.name}** by Rez security: {why}. "
                              "If this is a mistake, try again later.")
        except discord.HTTPException:
            pass
        try:
            await member.kick(reason=f"Rez anti-raid: {why}")
        except discord.HTTPException:
            pass

    async def _start_raid(self, guild: discord.Guild, s: dict, suspects: list[int]) -> None:
        minutes = s["raid_minutes"]
        self.raid_until[guild.id] = time.monotonic() + minutes * 60
        detail = f"**{len(suspects)} joins** in {s['join_seconds']}s. Raid mode for {minutes} min."
        if s["action"] == "lockdown":
            locked = await lockdown.lock_guild(self.bot.db, guild, "Rez anti-raid: raid detected")
            detail += f"\nLocked **{locked}** channels."
        else:
            kicked = 0
            for uid in suspects:
                member = guild.get_member(uid)
                if member:
                    await self._remove(member, "raid detected")
                    kicked += 1
            detail += f"\nKicked **{kicked}** raid accounts; new joins are kicked until it ends."
        await self.bot.security_event(guild, "raid_detected", None, detail)
        log.warning("Raid detected in %s: %s", guild.id, detail)

        old = self._end_tasks.pop(guild.id, None)
        if old:
            old.cancel()
        self._end_tasks[guild.id] = asyncio.create_task(self._auto_end(guild, minutes * 60))

    async def _auto_end(self, guild: discord.Guild, delay: float) -> None:
        await asyncio.sleep(delay)
        await self._end_raid(guild, automatic=True)

    async def _end_raid(self, guild: discord.Guild, *, automatic: bool) -> int:
        self.raid_until.pop(guild.id, None)
        task = self._end_tasks.pop(guild.id, None)
        if task and not automatic:
            task.cancel()
        unlocked = await lockdown.unlock_guild(self.bot.db, guild, "Rez anti-raid: raid over")
        await self.bot.send_log(guild, embed(
            f"Raid mode ended {'automatically' if automatic else 'manually'}. Unlocked **{unlocked}** channels.",
            title="Security · Raid Over", color=OK))
        return unlocked

    # ── commands ───────────────────────────────────────────
    @commands.hybrid_group(name="antiraid", fallback="status", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    async def antiraid(self, ctx: commands.Context):
        """Show anti-raid settings."""
        s = (await self.bot.get_config(ctx.guild.id))["antiraid"]
        e = embed(title="Anti-raid", color=OK if s["enabled"] else DANGER)
        e.description = "**Enabled**" if s["enabled"] else "**Disabled** — turn it on with `/antiraid enable`."
        if self.in_raid(ctx.guild.id):
            left = self.raid_until[ctx.guild.id] - time.monotonic()
            e.description += f"\n🚨 **Raid mode active** — ends in {fmt_duration(left)}."
            e.color = WARN
        e.add_field(name="Trigger", value=f"{s['join_threshold']} joins / {s['join_seconds']}s")
        e.add_field(name="Action", value=s["action"])
        e.add_field(name="Raid mode", value=f"{s['raid_minutes']} min")
        age = s["min_account_age_days"]
        e.add_field(name="Min. account age", value=f"{age} day(s)" if age else "off")
        await ctx.send(embed=e)

    async def _update(self, ctx, **changes) -> None:
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["antiraid"].update(changes)
        await self.bot.save_config(ctx.guild.id, cfg)

    @antiraid.command(name="enable")
    @commands.has_permissions(manage_guild=True)
    async def ar_enable(self, ctx: commands.Context):
        """Turn anti-raid on."""
        await self._update(ctx, enabled=True)
        await ctx.send(embed=embed("Anti-raid is **on**.", color=OK))

    @antiraid.command(name="disable")
    @commands.has_permissions(manage_guild=True)
    async def ar_disable(self, ctx: commands.Context):
        """Turn anti-raid off."""
        await self._update(ctx, enabled=False)
        await ctx.send(embed=embed("Anti-raid is **off**.", color=DANGER))

    @antiraid.command(name="limit")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(joins="Joins that trigger raid mode (3-50)", seconds="Time window (3-120)")
    async def ar_limit(self, ctx: commands.Context, joins: commands.Range[int, 3, 50],
                       seconds: commands.Range[int, 3, 120]):
        """Set the join-flood trigger."""
        await self._update(ctx, join_threshold=joins, join_seconds=seconds)
        await ctx.send(embed=embed(f"Raid mode triggers at **{joins} joins in {seconds}s**.", color=OK))

    @antiraid.command(name="action")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(action="lockdown = close all channels, kick = kick raiders and new joins",
                           minutes="How long raid mode lasts (1-120)")
    async def ar_action(self, ctx: commands.Context, action: Literal["lockdown", "kick"],
                        minutes: commands.Range[int, 1, 120] = 10):
        """Choose what raid mode does."""
        await self._update(ctx, action=action, raid_minutes=minutes)
        await ctx.send(embed=embed(f"Raid mode will **{action}** for **{minutes} min**.", color=OK))

    @antiraid.command(name="accountage")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(days="Kick accounts younger than this (0 = off, max 60)")
    async def ar_age(self, ctx: commands.Context, days: commands.Range[int, 0, 60]):
        """Kick brand-new accounts on join."""
        await self._update(ctx, min_account_age_days=days)
        msg = f"Accounts younger than **{days} day(s)** will be kicked." if days else "Account-age gate is **off**."
        await ctx.send(embed=embed(msg, color=OK))

    @antiraid.command(name="end")
    @commands.has_permissions(manage_guild=True)
    async def ar_end(self, ctx: commands.Context):
        """End raid mode now and unlock channels."""
        await ctx.defer()
        unlocked = await self._end_raid(ctx.guild, automatic=False)
        await ctx.send(embed=embed(f"Raid mode ended. Unlocked **{unlocked}** channels.", color=OK))


async def setup(bot):
    await bot.add_cog(AntiRaid(bot))
