"""Support tickets with a button panel. Stored in the database, so they survive restarts.
Closing a ticket saves a transcript to the log channel."""

from __future__ import annotations

import asyncio
import io
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.utils import DANGER, INFO, OK, embed


class TicketReasonModal(discord.ui.Modal, title="Open a ticket"):
    reason = discord.ui.TextInput(label="What do you need help with?", style=discord.TextStyle.paragraph,
                                  max_length=500)

    def __init__(self, cog: "Tickets"):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        text = await self.cog.open_ticket(interaction.guild, interaction.user, self.reason.value)
        await interaction.followup.send(embed=embed(text, color=INFO), ephemeral=True)


class PanelView(discord.ui.View):
    def __init__(self, cog: "Tickets"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Open ticket", style=discord.ButtonStyle.primary, custom_id="rez:ticket:open")
    async def open(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_modal(TicketReasonModal(self.cog))


class TicketControls(discord.ui.View):
    def __init__(self, cog: "Tickets"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Close ticket", style=discord.ButtonStyle.danger, custom_id="rez:ticket:close")
    async def close(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer()
        result = await self.cog.close_ticket(interaction.channel, interaction.user)
        if result:
            await interaction.followup.send(embed=embed(result, color=DANGER), ephemeral=True)


class Tickets(commands.Cog):
    CATEGORY = "Tickets"
    ROLE = "user"

    def __init__(self, bot):
        self.bot = bot
        bot.add_view(PanelView(self))
        bot.add_view(TicketControls(self))

    async def _ticket_for_channel(self, channel_id: int):
        return await self.bot.db.fetchone(
            "SELECT * FROM tickets WHERE channel_id = ? AND closed = 0", channel_id)

    async def open_ticket(self, guild: discord.Guild, user: discord.Member, reason: str) -> str:
        db = self.bot.db
        existing = await db.fetchone(
            "SELECT channel_id FROM tickets WHERE guild_id = ? AND owner_id = ? AND closed = 0", guild.id, user.id)
        if existing and guild.get_channel(existing["channel_id"]):
            return f"You already have an open ticket: <#{existing['channel_id']}>"
        if existing:
            await db.execute("UPDATE tickets SET closed = 1 WHERE channel_id = ?", existing["channel_id"])
        if not guild.me.guild_permissions.manage_channels:
            return "I need the **Manage Channels** permission to open tickets."

        cfg = (await self.bot.get_config(guild.id))["tickets"]
        row = await db.fetchone(
            "SELECT COALESCE(MAX(ticket_id), 0) + 1 AS n FROM tickets WHERE guild_id = ?", guild.id)
        number = row["n"]

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True,
                                              read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True,
                                                  read_message_history=True),
        }
        staff = guild.get_role(cfg["staff_role"] or 0)
        if staff:
            overwrites[staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True,
                                                            read_message_history=True)
        category = guild.get_channel(cfg["category"] or 0)
        channel = await guild.create_text_channel(
            f"ticket-{number:04d}", overwrites=overwrites,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            reason=f"Ticket opened by {user}")
        await db.execute(
            "INSERT INTO tickets (guild_id, ticket_id, channel_id, owner_id, reason, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            guild.id, number, channel.id, user.id, reason, time.time())

        e = embed(f"{user.mention}, thanks — staff will be with you shortly.", title=f"Ticket #{number:04d}", color=INFO)
        e.add_field(name="Reason", value=reason[:1000], inline=False)
        ping = f"{user.mention} {staff.mention}" if staff else user.mention
        await channel.send(ping, embed=e, view=TicketControls(self),
                           allowed_mentions=discord.AllowedMentions(users=True, roles=True))
        await self.bot.send_log(guild, embed(f"{user.mention} opened {channel.mention}\n> {reason[:300]}",
                                             title="Ticket opened", color=INFO))
        return f"Ticket created: {channel.mention}"

    async def close_ticket(self, channel: discord.TextChannel, closer: discord.Member) -> str | None:
        ticket = await self._ticket_for_channel(channel.id)
        if not ticket:
            return "This isn't an open ticket channel."
        if closer.id != ticket["owner_id"] and not closer.guild_permissions.manage_messages:
            return "Only the ticket owner or staff can close it."

        lines = []
        async for m in channel.history(limit=1000, oldest_first=True):
            stamp = m.created_at.strftime("%Y-%m-%d %H:%M")
            lines.append(f"[{stamp}] {m.author}: {m.content}" + "".join(f" [file: {a.url}]" for a in m.attachments))
        transcript = discord.File(io.BytesIO("\n".join(lines).encode("utf-8")),
                                  filename=f"ticket-{ticket['ticket_id']:04d}.txt")

        await self.bot.db.execute("UPDATE tickets SET closed = 1 WHERE channel_id = ?", channel.id)
        e = embed(f"Ticket #{ticket['ticket_id']:04d} by <@{ticket['owner_id']}> closed by {closer.mention}.\n"
                  f"Reason: {ticket['reason'][:300]}", title="Ticket closed", color=DANGER)
        await self.bot.send_log(channel.guild, e, file=transcript)
        try:
            await channel.send(embed=embed("Closing in 5 seconds…", color=DANGER))
            await asyncio.sleep(5)
        except discord.HTTPException:
            pass
        try:
            await channel.delete(reason=f"Ticket closed by {closer}")
        except discord.HTTPException:
            return "I couldn't delete this channel — check my permissions."
        return None

    # ── commands ───────────────────────────────────────────
    @commands.hybrid_group(name="ticket", fallback="open", invoke_without_command=True)
    @commands.guild_only()
    @app_commands.describe(reason="What do you need help with?")
    async def ticket(self, ctx: commands.Context, *, reason: str = "No reason given"):
        """Open a private support ticket."""
        await ctx.defer(ephemeral=True)
        text = await self.open_ticket(ctx.guild, ctx.author, reason)
        await ctx.send(embed=embed(text, color=INFO), ephemeral=True)

    @ticket.command(name="close")
    async def t_close(self, ctx: commands.Context):
        """Close the current ticket."""
        await ctx.defer()
        result = await self.close_ticket(ctx.channel, ctx.author)
        if result:
            await ctx.send(embed=embed(result, color=DANGER), ephemeral=True)

    @ticket.command(name="panel", extras={"role": "admin"})
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(channel="Where to post the panel", staff_role="Role that can see tickets",
                           category="Category for ticket channels")
    async def t_panel(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None,
                      staff_role: Optional[discord.Role] = None,
                      category: Optional[discord.CategoryChannel] = None):
        """Post a ticket panel with an Open button."""
        channel = channel or ctx.channel
        cfg = await self.bot.get_config(ctx.guild.id)
        if staff_role:
            cfg["tickets"]["staff_role"] = staff_role.id
        if category:
            cfg["tickets"]["category"] = category.id
        await self.bot.save_config(ctx.guild.id, cfg)
        await channel.send(embed=embed("Need help? Press the button to open a private ticket with the staff.",
                                       title="Support"), view=PanelView(self))
        await ctx.send(embed=embed(f"Ticket panel posted in {channel.mention}.", color=OK), ephemeral=True)

    @ticket.command(name="add", extras={"role": "admin"})
    @commands.has_permissions(manage_messages=True)
    async def t_add(self, ctx: commands.Context, member: discord.Member):
        """Add someone to this ticket."""
        if not await self._ticket_for_channel(ctx.channel.id):
            await ctx.send(embed=embed("This isn't a ticket channel.", color=DANGER), ephemeral=True)
            return
        await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
        await ctx.send(embed=embed(f"{member.mention} added to the ticket.", color=OK))

    @ticket.command(name="remove", extras={"role": "admin"})
    @commands.has_permissions(manage_messages=True)
    async def t_remove(self, ctx: commands.Context, member: discord.Member):
        """Remove someone from this ticket."""
        if not await self._ticket_for_channel(ctx.channel.id):
            await ctx.send(embed=embed("This isn't a ticket channel.", color=DANGER), ephemeral=True)
            return
        await ctx.channel.set_permissions(member, overwrite=None)
        await ctx.send(embed=embed(f"{member.mention} removed from the ticket.", color=OK))


async def setup(bot):
    await bot.add_cog(Tickets(bot))
