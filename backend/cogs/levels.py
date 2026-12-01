"""Per-server XP levels. One XP grant per minute per member, so spamming doesn't farm levels."""

from __future__ import annotations

import math
import random
import time
from typing import Optional

import discord
from discord.ext import commands

from core.utils import OK, embed, money

XP_COOLDOWN = 60


def level_for(xp: int) -> int:
    return int(math.sqrt(xp / 100))


def xp_for(level: int) -> int:
    return level * level * 100


class Levels(commands.Cog):
    CATEGORY = "Levels"
    ROLE = "user"

    def __init__(self, bot):
        self.bot = bot

    async def on_chat(self, message: discord.Message) -> None:
        """Called by the bot's message pipeline (after AutoMod)."""
        cfg = (await self.bot.get_config(message.guild.id))["levels"]
        if not cfg["enabled"]:
            return
        row = await self.bot.db.level_row(message.guild.id, message.author.id)
        now = time.time()
        messages = row["messages"] + 1
        if now - row["last_xp_at"] < XP_COOLDOWN:
            await self.bot.db.save_level(message.guild.id, message.author.id, row["xp"], row["level"], messages,
                                         row["last_xp_at"])
            return
        xp = row["xp"] + random.randint(15, 25)
        level = level_for(xp)
        await self.bot.db.save_level(message.guild.id, message.author.id, xp, level, messages, now)
        if level > row["level"]:
            reward = level * 100
            await self.bot.db.add_money(message.author.id, reward)
            if cfg["announce"]:
                try:
                    await message.channel.send(
                        embed=embed(f"{message.author.mention} reached **level {level}** · +{money(reward)}", color=OK),
                        delete_after=15)
                except discord.HTTPException:
                    pass

    @commands.hybrid_command(name="level", aliases=["lvl", "rank", "xp"])
    @commands.guild_only()
    async def level(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        """Show level and progress."""
        member = member or ctx.author
        row = await self.bot.db.level_row(ctx.guild.id, member.id)
        cur, nxt = xp_for(row["level"]), xp_for(row["level"] + 1)
        progress = row["xp"] - cur
        need = max(1, nxt - cur)
        pct = min(100, int(progress * 100 / need))
        bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
        rank_row = await self.bot.db.fetchone(
            "SELECT COUNT(*) + 1 AS r FROM levels WHERE guild_id = ? AND xp > ?", ctx.guild.id, row["xp"])
        e = embed(f"`{bar}` {pct}%\n{progress:,} / {need:,} XP to level {row['level'] + 1}")
        e.set_author(name=member.display_name, icon_url=member.display_avatar.url)
        e.add_field(name="Level", value=str(row["level"]))
        e.add_field(name="Rank", value=f"#{rank_row['r']}")
        e.add_field(name="Messages", value=f"{row['messages']:,}")
        await ctx.send(embed=e)

    @commands.hybrid_command(name="leaderboard", aliases=["lb", "top"])
    @commands.guild_only()
    async def leaderboard(self, ctx: commands.Context):
        """Top 10 members by XP in this server."""
        rows = await self.bot.db.level_leaderboard(ctx.guild.id, 10)
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        lines = [f"{medals.get(i, f'`{i}.`')} <@{r['user_id']}> — level **{r['level']}** · {r['xp']:,} XP"
                 for i, r in enumerate(rows, 1)]
        await ctx.send(embed=embed("\n".join(lines) or "No XP yet — start chatting!", title="Leaderboard"))


async def setup(bot):
    await bot.add_cog(Levels(bot))
