"""Giveaways with an Enter button. Stored in the database: they finish even after a restart."""

from __future__ import annotations

import random
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.utils import DANGER, OK, embed, fmt_duration, parse_duration

MAX_SECONDS = 30 * 86400


def _giveaway_embed(prize: str, host_id: int, end_at: float, winners: int, entries: int,
                    ended: bool = False, winner_ids: list[int] | None = None) -> discord.Embed:
    if ended:
        won = ", ".join(f"<@{w}>" for w in winner_ids or []) or "nobody entered"
        e = embed(f"**{prize}**\n\nWinner{'s' if winners > 1 else ''}: {won}", title="Giveaway ended", color=0x2B2D31)
    else:
        e = embed(f"**{prize}**\n\nPress **Enter** to join.", title="Giveaway", color=OK)
        e.add_field(name="Ends", value=f"<t:{int(end_at)}:R>")
    e.add_field(name="Host", value=f"<@{host_id}>")
    e.add_field(name="Entries", value=str(entries))
    e.add_field(name="Winners", value=str(winners))
    return e


class GiveawayView(discord.ui.View):
    def __init__(self, cog: "Giveaways"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Enter", emoji="🎉", style=discord.ButtonStyle.success, custom_id="rez:giveaway:enter")
    async def enter(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        db = self.cog.bot.db
        g = await db.fetchone("SELECT * FROM giveaways WHERE message_id = ?", interaction.message.id)
        if not g or g["ended"]:
            await interaction.response.send_message("This giveaway is over.", ephemeral=True)
            return
        exists = await db.fetchone("SELECT 1 FROM giveaway_entries WHERE message_id = ? AND user_id = ?",
                                   g["message_id"], interaction.user.id)
        if exists:
            await db.execute("DELETE FROM giveaway_entries WHERE message_id = ? AND user_id = ?",
                             g["message_id"], interaction.user.id)
            msg = "You left the giveaway."
        else:
            await db.execute("INSERT INTO giveaway_entries (message_id, user_id) VALUES (?, ?)",
                             g["message_id"], interaction.user.id)
            msg = "You're in! Good luck."
        count = await self.cog.entry_count(g["message_id"])
        await interaction.response.edit_message(
            embed=_giveaway_embed(g["prize"], g["host_id"], g["end_at"], g["winners"], count))
        await interaction.followup.send(msg, ephemeral=True)


class Giveaways(commands.Cog):
    CATEGORY = "Giveaways"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot
        bot.add_view(GiveawayView(self))
        self.finisher.start()

    def cog_unload(self) -> None:
        self.finisher.cancel()

    async def entry_count(self, message_id: int) -> int:
        row = await self.bot.db.fetchone("SELECT COUNT(*) AS n FROM giveaway_entries WHERE message_id = ?", message_id)
        return row["n"]

    async def _draw(self, message_id: int, winners: int) -> list[int]:
        rows = await self.bot.db.fetchall("SELECT user_id FROM giveaway_entries WHERE message_id = ?", message_id)
        ids = [r["user_id"] for r in rows]
        return random.sample(ids, min(winners, len(ids)))

    async def finish(self, g) -> None:
        await self.bot.db.execute("UPDATE giveaways SET ended = 1 WHERE message_id = ?", g["message_id"])
        channel = self.bot.get_channel(g["channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return
        winners = await self._draw(g["message_id"], g["winners"])
        count = await self.entry_count(g["message_id"])
        try:
            message = await channel.fetch_message(g["message_id"])
            await message.edit(embed=_giveaway_embed(g["prize"], g["host_id"], g["end_at"], g["winners"], count,
                                                     ended=True, winner_ids=winners), view=None)
        except discord.HTTPException:
            message = None
        if winners:
            text = f"🎉 Congratulations {', '.join(f'<@{w}>' for w in winners)} — you won **{g['prize']}**!"
        else:
            text = f"Nobody entered the giveaway for **{g['prize']}**."
        try:
            await channel.send(text, reference=message, mention_author=False)
        except discord.HTTPException:
            pass

    @tasks.loop(seconds=15)
    async def finisher(self) -> None:
        due = await self.bot.db.fetchall("SELECT * FROM giveaways WHERE ended = 0 AND end_at <= ?", time.time())
        for g in due:
            await self.finish(g)

    @finisher.before_loop
    async def _before(self) -> None:
        await self.bot.wait_until_ready()

    # ── commands ───────────────────────────────────────────
    @commands.hybrid_group(name="giveaway", aliases=["gw"], fallback="start", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(duration="e.g. 30m, 2h, 3d", winners="Number of winners", prize="What they win")
    async def giveaway(self, ctx: commands.Context, duration: str, winners: Optional[commands.Range[int, 1, 20]] = 1,
                       *, prize: str):
        """Start a giveaway."""
        seconds = parse_duration(duration)
        if not seconds or seconds < 10 or seconds > MAX_SECONDS:
            await ctx.send(embed=embed("Duration must be between 10s and 30d (e.g. `1h`, `2d`).", color=DANGER))
            return
        winners = winners or 1
        end_at = time.time() + seconds
        if ctx.interaction:
            await ctx.send(embed=embed(f"Giveaway started for **{fmt_duration(seconds)}**.", color=OK), ephemeral=True)
        message = await ctx.channel.send(embed=_giveaway_embed(prize, ctx.author.id, end_at, winners, 0),
                                         view=GiveawayView(self))
        await self.bot.db.execute(
            "INSERT INTO giveaways (message_id, guild_id, channel_id, host_id, prize, winners, end_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            message.id, ctx.guild.id, ctx.channel.id, ctx.author.id, prize[:200], winners, end_at)
        if ctx.interaction is None:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

    @giveaway.command(name="end")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(message_id="Giveaway message ID (latest one if empty)")
    async def gw_end(self, ctx: commands.Context, message_id: Optional[str] = None):
        """End a giveaway now."""
        if message_id and message_id.isdigit():
            g = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE message_id = ? AND guild_id = ? AND ended = 0",
                                           int(message_id), ctx.guild.id)
        else:
            g = await self.bot.db.fetchone(
                "SELECT * FROM giveaways WHERE guild_id = ? AND ended = 0 ORDER BY end_at DESC LIMIT 1", ctx.guild.id)
        if not g:
            await ctx.send(embed=embed("No running giveaway found.", color=DANGER), ephemeral=True)
            return
        await self.finish(g)
        await ctx.send(embed=embed("Giveaway ended.", color=OK), ephemeral=True)

    @giveaway.command(name="reroll")
    @commands.has_permissions(manage_guild=True)
    async def gw_reroll(self, ctx: commands.Context, message_id: str):
        """Pick a new winner for a finished giveaway."""
        if not message_id.isdigit():
            await ctx.send(embed=embed("Give the giveaway message ID.", color=DANGER), ephemeral=True)
            return
        g = await self.bot.db.fetchone("SELECT * FROM giveaways WHERE message_id = ? AND guild_id = ?",
                                       int(message_id), ctx.guild.id)
        if not g or not g["ended"]:
            await ctx.send(embed=embed("That giveaway doesn't exist or hasn't ended.", color=DANGER), ephemeral=True)
            return
        winner = await self._draw(g["message_id"], 1)
        if not winner:
            await ctx.send(embed=embed("Nobody entered that giveaway.", color=DANGER))
            return
        await ctx.send(f"🎉 New winner: <@{winner[0]}> — **{g['prize']}**!")

    @giveaway.command(name="list")
    @commands.has_permissions(manage_guild=True)
    async def gw_list(self, ctx: commands.Context):
        """Running giveaways in this server."""
        rows = await self.bot.db.fetchall(
            "SELECT * FROM giveaways WHERE guild_id = ? AND ended = 0 ORDER BY end_at", ctx.guild.id)
        if not rows:
            await ctx.send(embed=embed("No giveaways running."))
            return
        text = "\n".join(f"**{r['prize']}** · <#{r['channel_id']}> · ends <t:{int(r['end_at'])}:R> · `{r['message_id']}`"
                         for r in rows)
        await ctx.send(embed=embed(text, title="Running giveaways"))


async def setup(bot):
    await bot.add_cog(Giveaways(bot))
