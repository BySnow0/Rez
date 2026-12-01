"""Bot-owner tools (prefix only, hidden from /help)."""

from __future__ import annotations

import discord
from discord.ext import commands

from cogs.levels import xp_for
from core import config
from core.utils import OK, embed, fmt_duration, money


class Owner(commands.Cog):
    CATEGORY = "Owner"
    ROLE = "owner"

    def __init__(self, bot):
        self.bot = bot

    async def cog_check(self, ctx: commands.Context) -> bool:
        if not await self.bot.is_owner(ctx.author):
            raise commands.NotOwner()
        return True

    @commands.command(name="addmoney")
    async def addmoney(self, ctx, user: discord.User, amount: int):
        """Give money."""
        bal = await self.bot.db.add_money(user.id, amount, earned=False)
        await ctx.send(embed=embed(f"+{money(amount)} → {user.mention} (now {money(bal)})", color=OK))

    @commands.command(name="removemoney")
    async def removemoney(self, ctx, user: discord.User, amount: int):
        """Take money."""
        taken = await self.bot.db.take_up_to(user.id, amount)
        await ctx.send(embed=embed(f"-{money(taken)} from {user.mention}", color=OK))

    @commands.command(name="setbalance", aliases=["setbal"])
    async def setbalance(self, ctx, user: discord.User, amount: int):
        """Set an exact balance."""
        await self.bot.db.set_balance(user.id, amount)
        await ctx.send(embed=embed(f"{user.mention} balance set to {money(amount)}", color=OK))

    @commands.command(name="setlevel")
    @commands.guild_only()
    async def setlevel(self, ctx, member: discord.Member, level: int):
        """Set a member's level in this server."""
        level = max(0, level)
        row = await self.bot.db.level_row(ctx.guild.id, member.id)
        await self.bot.db.save_level(ctx.guild.id, member.id, xp_for(level), level, row["messages"], row["last_xp_at"])
        await ctx.send(embed=embed(f"{member.mention} is now level {level}", color=OK))

    @commands.command(name="resetuser")
    async def resetuser(self, ctx, user: discord.User):
        """Wipe a user's economy, items and levels."""
        await self.bot.db.reset_user(user.id)
        await ctx.send(embed=embed(f"Data for {user.mention} wiped.", color=OK))

    @commands.command(name="botstats", aliases=["botstat"])
    async def botstats(self, ctx):
        """Internal statistics."""
        sec = await self.bot.db.security_stats()
        eco = await self.bot.db.economy_stats()
        e = embed(title=f"Rez {config.VERSION}")
        e.add_field(name="Servers", value=str(len(self.bot.guilds)))
        e.add_field(name="Members", value=f"{sum(g.member_count or 0 for g in self.bot.guilds):,}")
        e.add_field(name="Latency", value=f"{round(self.bot.latency * 1000)} ms")
        e.add_field(name="Uptime", value=fmt_duration(discord.utils.utcnow().timestamp() - self.bot.started_at))
        e.add_field(name="Commands used", value=f"{self.bot.commands_used:,}")
        e.add_field(name="Threats blocked", value=f"{sec['total']:,} ({sec['last24h']} today)")
        e.add_field(name="Economy", value=f"{eco['total_users']:,} wallets · {money(eco['total_coins'])}")
        await ctx.send(embed=e)

    @commands.command(name="sync")
    async def sync(self, ctx, scope: str = "global"):
        """Sync slash commands (global, or 'here' for this server)."""
        if scope == "here" and ctx.guild:
            self.bot.tree.copy_global_to(guild=ctx.guild)
            synced = await self.bot.tree.sync(guild=ctx.guild)
        else:
            synced = await self.bot.tree.sync()
        await ctx.send(embed=embed(f"Synced {len(synced)} commands ({scope}).", color=OK))

    @commands.command(name="reload")
    async def reload(self, ctx, extension: str):
        """Reload a cog, e.g. reload moderation."""
        await self.bot.reload_extension(f"cogs.{extension}")
        await ctx.send(embed=embed(f"Reloaded `{extension}`.", color=OK))


async def setup(bot):
    await bot.add_cog(Owner(bot))
