"""Anti-nuke: stops anyone (even admins) who mass-deletes channels/roles or mass-bans.

Watches the audit log in real time. When one actor performs too many destructive
actions inside the window, Rez strips their dangerous roles (or kicks/bans them),
alerts the log channel and DMs the server owner.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.utils import DANGER, OK, embed, guild_owner_only, is_dangerous

log = logging.getLogger("rez.antinuke")

A = discord.AuditLogAction
TRACKED = {
    A.channel_delete: "channel deletions",
    A.channel_create: "channel creations",
    A.role_delete: "role deletions",
    A.role_create: "role creations",
    A.ban: "bans",
    A.kick: "kicks",
    A.member_prune: "prunes",
    A.webhook_create: "webhook creations",
    A.emoji_delete: "emoji deletions",
}


class AntiNuke(commands.Cog):
    CATEGORY = "Security"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot
        self.hits: dict[tuple[int, int, A], deque[float]] = defaultdict(deque)
        self.recently_punished: dict[tuple[int, int], float] = {}

    # ── detection ──────────────────────────────────────────
    def _trusted(self, guild: discord.Guild, user_id: int, cfg: dict) -> bool:
        return (
            user_id in (guild.owner_id, self.bot.user.id)
            or user_id in self.bot.owner_ids
            or user_id in cfg["antinuke"]["whitelist"]
        )

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry: discord.AuditLogEntry) -> None:
        guild = entry.guild
        cfg = await self.bot.get_config(guild.id)
        settings = cfg["antinuke"]
        if not settings["enabled"] or entry.user_id is None:
            return
        if self._trusted(guild, entry.user_id, cfg):
            return

        if entry.action == A.bot_add and settings["block_bots"]:
            await self._remove_unapproved_bot(guild, entry)
            return
        if entry.action not in TRACKED:
            return

        key = (guild.id, entry.user_id, entry.action)
        now = time.monotonic()
        window = self.hits[key]
        window.append(now)
        while window and now - window[0] > settings["seconds"]:
            window.popleft()
        if len(window) < settings["threshold"]:
            return

        window.clear()
        if now - self.recently_punished.get((guild.id, entry.user_id), 0) < 30:
            return
        self.recently_punished[(guild.id, entry.user_id)] = now
        await self._punish(guild, entry.user_id, f"{settings['threshold']}+ {TRACKED[entry.action]} "
                                                 f"in {settings['seconds']}s", settings["punishment"])

    async def _punish(self, guild: discord.Guild, user_id: int, reason: str, mode: str) -> None:
        member = guild.get_member(user_id)
        if member is None:
            try:
                member = await guild.fetch_member(user_id)
            except discord.HTTPException:
                member = None
        result = "could not act (member not found)"
        audit_reason = f"Rez anti-nuke: {reason}"
        try:
            if member is None:
                pass
            elif mode == "ban" or (member.bot and mode != "kick"):
                await guild.ban(member, reason=audit_reason, delete_message_seconds=0)
                result = "banned"
            elif mode == "kick":
                await member.kick(reason=audit_reason)
                result = "kicked"
            else:
                removable = [r for r in member.roles if is_dangerous(r) and r.is_assignable()]
                stuck = [r for r in member.roles if is_dangerous(r) and not r.is_assignable()]
                if removable:
                    await member.remove_roles(*removable, reason=audit_reason)
                result = f"stripped {len(removable)} dangerous role(s)"
                if stuck:
                    result += f" — {len(stuck)} role(s) are above me, move Rez's role to the top"
        except discord.Forbidden:
            result = "missing permissions — move Rez's role to the top of the list"
        except discord.HTTPException as exc:
            result = f"failed ({exc.status})"

        user = member or discord.Object(user_id)
        detail = f"**Trigger:** {reason}\n**Action:** {result}"
        await self.bot.security_event(guild, "nuke_attempt", member, detail)
        log.warning("Anti-nuke in %s: %s — %s", guild.id, user.id, result)

        owner = guild.owner
        if owner:
            try:
                await owner.send(embed=embed(
                    f"Someone tried to nuke **{guild.name}**.\n**User:** <@{user_id}> (`{user_id}`)\n{detail}",
                    title="Rez anti-nuke alert", color=DANGER))
            except discord.HTTPException:
                pass

    async def _remove_unapproved_bot(self, guild: discord.Guild, entry: discord.AuditLogEntry) -> None:
        target = entry.target
        if target is None:
            return
        member = guild.get_member(target.id)
        try:
            if member:
                await member.kick(reason="Rez anti-nuke: bot added by a non-whitelisted user")
        except discord.HTTPException:
            return
        await self.bot.security_event(
            guild, "unauthorized_bot", entry.user,
            f"Removed bot <@{target.id}> added by <@{entry.user_id}>. Whitelist trusted admins with `/antinuke whitelist`.")

    # ── commands ───────────────────────────────────────────
    @commands.hybrid_group(name="antinuke", fallback="status", invoke_without_command=True)
    @commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    async def antinuke(self, ctx: commands.Context):
        """Show anti-nuke protection settings."""
        s = (await self.bot.get_config(ctx.guild.id))["antinuke"]
        e = embed(title="Anti-nuke", color=OK if s["enabled"] else DANGER)
        e.description = ("**Enabled** — destructive actions are watched in real time."
                         if s["enabled"] else "**Disabled** — turn it on with `/antinuke enable`.")
        e.add_field(name="Limit", value=f"{s['threshold']} actions / {s['seconds']}s")
        e.add_field(name="Punishment", value=s["punishment"])
        e.add_field(name="Block new bots", value="on" if s["block_bots"] else "off")
        wl = ", ".join(f"<@{u}>" for u in s["whitelist"]) or "nobody (only the owner)"
        e.add_field(name="Whitelist", value=wl, inline=False)
        me = ctx.guild.me
        if not me.guild_permissions.view_audit_log:
            e.add_field(name="⚠ Missing permission", value="I need **View Audit Log** to work.", inline=False)
        e.set_footer(text="Only the server owner can change these settings.")
        await ctx.send(embed=e)

    async def _update(self, ctx, **changes) -> dict:
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["antinuke"].update(changes)
        await self.bot.save_config(ctx.guild.id, cfg)
        return cfg["antinuke"]

    @antinuke.command(name="enable")
    @guild_owner_only()
    async def an_enable(self, ctx: commands.Context):
        """Turn anti-nuke on."""
        await self._update(ctx, enabled=True)
        await ctx.send(embed=embed("Anti-nuke is **on**. Make sure Rez's role is at the top of the role list.", color=OK))

    @antinuke.command(name="disable")
    @guild_owner_only()
    async def an_disable(self, ctx: commands.Context):
        """Turn anti-nuke off."""
        await self._update(ctx, enabled=False)
        await ctx.send(embed=embed("Anti-nuke is **off**.", color=DANGER))

    @antinuke.command(name="punishment")
    @guild_owner_only()
    @app_commands.describe(mode="strip = remove dangerous roles, kick, or ban")
    async def an_punishment(self, ctx: commands.Context, mode: Literal["strip", "kick", "ban"]):
        """Choose what happens to a nuker."""
        await self._update(ctx, punishment=mode)
        label = {"strip": "stripped of dangerous roles", "kick": "kicked", "ban": "banned"}[mode]
        await ctx.send(embed=embed(f"Nukers will be **{label}**.", color=OK))

    @antinuke.command(name="limit")
    @guild_owner_only()
    @app_commands.describe(actions="How many actions trigger it (2-20)", seconds="Time window (5-120)")
    async def an_limit(self, ctx: commands.Context, actions: commands.Range[int, 2, 20],
                       seconds: commands.Range[int, 5, 120]):
        """Set how many destructive actions are allowed per time window."""
        await self._update(ctx, threshold=actions, seconds=seconds)
        await ctx.send(embed=embed(f"Trigger set to **{actions} actions in {seconds}s**.", color=OK))

    @antinuke.command(name="bots")
    @guild_owner_only()
    @app_commands.describe(enabled="Kick bots added by anyone outside the whitelist")
    async def an_bots(self, ctx: commands.Context, enabled: bool):
        """Block bots added by non-whitelisted users."""
        await self._update(ctx, block_bots=enabled)
        await ctx.send(embed=embed(f"Unapproved bots will {'be kicked' if enabled else 'be allowed'}.", color=OK))

    @antinuke.command(name="whitelist")
    @guild_owner_only()
    @app_commands.describe(action="add, remove or list", user="Trusted user")
    async def an_whitelist(self, ctx: commands.Context, action: Literal["add", "remove", "list"],
                           user: Optional[discord.User] = None):
        """Manage users anti-nuke trusts."""
        cfg = await self.bot.get_config(ctx.guild.id)
        wl: list[int] = cfg["antinuke"]["whitelist"]
        if action == "list" or user is None:
            text = "\n".join(f"<@{u}>" for u in wl) or "Nobody is whitelisted."
            await ctx.send(embed=embed(text, title="Anti-nuke whitelist"))
            return
        if action == "add" and user.id not in wl:
            wl.append(user.id)
        elif action == "remove" and user.id in wl:
            wl.remove(user.id)
        await self.bot.save_config(ctx.guild.id, cfg)
        await ctx.send(embed=embed(f"{user.mention} {'added to' if action == 'add' else 'removed from'} the whitelist.", color=OK))


async def setup(bot):
    await bot.add_cog(AntiNuke(bot))
