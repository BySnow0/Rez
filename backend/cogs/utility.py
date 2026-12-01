"""Help (generated from the real commands), ping, server/user info, avatar, invite."""

from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from core import config
from core.utils import INFO, embed

CATEGORY_ORDER = ["Security", "Setup", "Moderation", "Tickets", "Giveaways", "Economy", "Casino", "Levels", "Utility"]
CATEGORY_INFO = {
    "Security": "Anti-nuke, anti-raid, AutoMod, verification",
    "Setup": "One-command setup, security score, settings",
    "Moderation": "Warnings, cases, bans, timeouts, lockdown",
    "Tickets": "Private support channels",
    "Giveaways": "Button giveaways that survive restarts",
    "Economy": "Coins, work, daily, shop",
    "Casino": "Coinflip, slots, blackjack, roulette",
    "Levels": "XP and leaderboards",
    "Utility": "Info and tools",
}

# Discord permission bits Rez needs (no Administrator).
INVITE_PERMISSIONS = discord.Permissions(
    view_audit_log=True, manage_guild=True, manage_roles=True, manage_channels=True, kick_members=True,
    ban_members=True, manage_nicknames=True, manage_webhooks=True, view_channel=True, moderate_members=True,
    send_messages=True, send_messages_in_threads=True, manage_messages=True, manage_threads=True,
    embed_links=True, attach_files=True, read_message_history=True, add_reactions=True, use_external_emojis=True,
)


def _commands_by_category(bot) -> dict[str, list[commands.Command]]:
    out: dict[str, list[commands.Command]] = {}
    for cmd in bot.walk_commands():
        if cmd.hidden or cmd.cog is None:
            continue
        category = getattr(cmd.cog, "CATEGORY", None)
        if category not in CATEGORY_INFO:
            continue
        if isinstance(cmd, commands.Group) and not getattr(cmd, "fallback", None):
            continue
        out.setdefault(category, []).append(cmd)
    return out


class HelpView(discord.ui.View):
    def __init__(self, bot, author_id: int):
        super().__init__(timeout=180)
        self.bot = bot
        self.author_id = author_id
        self.groups = _commands_by_category(bot)
        options = [discord.SelectOption(label=c, value=c, description=CATEGORY_INFO[c][:100])
                   for c in CATEGORY_ORDER if c in self.groups]
        self.select = discord.ui.Select(placeholder="Pick a category…", options=options)
        self.select.callback = self.on_select
        self.add_item(self.select)

    def home(self) -> discord.Embed:
        e = embed("Security-first bot: stops nukes, raids, spam and scams — plus moderation, tickets, "
                  "giveaways and an economy.\n\nNew here? Run **`/setup`**, then **`/security`**.",
                  title="Rez · Help", color=INFO)
        for c in CATEGORY_ORDER:
            if c in self.groups:
                e.add_field(name=f"{c} · {len(self.groups[c])}", value=CATEGORY_INFO[c])
        e.set_footer(text="All commands work as /slash or with the prefix.")
        return e

    def page(self, category: str) -> discord.Embed:
        e = embed(title=f"{category}", color=INFO)
        lines = []
        for cmd in sorted(self.groups[category], key=lambda c: c.qualified_name):
            lines.append(f"`/{cmd.qualified_name}` — {cmd.short_doc or ''}")
        e.description = "\n".join(lines)[:4000]
        return e

    async def on_select(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Run `/help` yourself to browse.", ephemeral=True)
            return
        await interaction.response.edit_message(embed=self.page(self.select.values[0]), view=self)


class Utility(commands.Cog):
    CATEGORY = "Utility"
    ROLE = "user"

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="help", aliases=["h", "commands"])
    async def help(self, ctx: commands.Context):
        """Browse every command."""
        view = HelpView(self.bot, ctx.author.id)
        await ctx.send(embed=view.home(), view=view)

    @commands.hybrid_command(name="ping")
    async def ping(self, ctx: commands.Context):
        """Bot latency."""
        await ctx.send(embed=embed(f"**{round(self.bot.latency * 1000)} ms**", title="Pong"))

    @commands.hybrid_command(name="invite")
    async def invite(self, ctx: commands.Context):
        """Add Rez to another server."""
        url = discord.utils.oauth_url(self.bot.user.id, permissions=INVITE_PERMISSIONS,
                                      scopes=("bot", "applications.commands"))
        await ctx.send(embed=embed(f"[Add Rez to your server]({url})", color=INFO))

    @commands.hybrid_command(name="serverinfo", aliases=["si", "server"])
    @commands.guild_only()
    async def serverinfo(self, ctx: commands.Context):
        """Information about this server."""
        g = ctx.guild
        e = embed(title=g.name)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        e.add_field(name="Owner", value=f"<@{g.owner_id}>")
        e.add_field(name="Members", value=f"{g.member_count:,}")
        e.add_field(name="Created", value=discord.utils.format_dt(g.created_at, "R"))
        e.add_field(name="Channels", value=f"{len(g.text_channels)} text · {len(g.voice_channels)} voice")
        e.add_field(name="Roles", value=str(len(g.roles)))
        e.add_field(name="Verification", value=str(g.verification_level).replace("_", " "))
        e.add_field(name="Boosts", value=f"{g.premium_subscription_count} (tier {g.premium_tier})")
        e.set_footer(text=f"ID {g.id}")
        await ctx.send(embed=e)

    @commands.hybrid_command(name="userinfo", aliases=["ui", "whois"])
    @commands.guild_only()
    async def userinfo(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        """Information about a member."""
        m = member or ctx.author
        e = embed(title=str(m))
        e.set_thumbnail(url=m.display_avatar.url)
        e.add_field(name="Account created", value=discord.utils.format_dt(m.created_at, "R"))
        if m.joined_at:
            e.add_field(name="Joined", value=discord.utils.format_dt(m.joined_at, "R"))
        e.add_field(name="Top role", value=m.top_role.mention)
        roles = [r.mention for r in reversed(m.roles[1:])]
        e.add_field(name=f"Roles ({len(roles)})", value=" ".join(roles[:20]) or "none", inline=False)
        if ctx.author.guild_permissions.moderate_members:
            warns = await self.bot.db.active_warnings(ctx.guild.id, m.id)
            e.add_field(name="Active warnings", value=str(warns))
        e.set_footer(text=f"ID {m.id}")
        await ctx.send(embed=e)

    @commands.hybrid_command(name="avatar", aliases=["av"])
    async def avatar(self, ctx: commands.Context, user: Optional[discord.User] = None):
        """Show someone's avatar."""
        u = user or ctx.author
        e = embed(title=f"{u.display_name}'s avatar")
        e.set_image(url=u.display_avatar.with_size(1024).url)
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(Utility(bot))
