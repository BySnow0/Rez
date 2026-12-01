"""Moderation with a per-server case history: warn, timeout, kick, ban, tempban, softban, purge, lock."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import lockdown
from core.utils import DANGER, OK, WARN, embed, ensure_can_act, fmt_duration, parse_duration

ACTION_COLORS = {"warn": WARN, "timeout": WARN, "kick": DANGER, "ban": DANGER, "tempban": DANGER,
                 "softban": DANGER, "unban": OK, "untimeout": OK}
MAX_TIMEOUT = 28 * 86400


class Moderation(commands.Cog):
    CATEGORY = "Moderation"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot
        self.tempban_loop.start()

    def cog_unload(self) -> None:
        self.tempban_loop.cancel()

    # ── shared helpers ─────────────────────────────────────
    async def _record(self, guild: discord.Guild, user: discord.abc.User, moderator: discord.abc.User,
                      action: str, reason: str, expires_at: float | None = None) -> int:
        case_id = await self.bot.db.add_case(guild.id, user.id, moderator.id, action, reason, expires_at)
        e = embed(title=f"Case #{case_id} · {action}", color=ACTION_COLORS.get(action, WARN))
        e.add_field(name="User", value=f"<@{user.id}> (`{user.id}`)")
        e.add_field(name="Moderator", value=f"<@{moderator.id}>")
        if expires_at:
            e.add_field(name="Expires", value=discord.utils.format_dt(
                discord.utils.utcnow() + timedelta(seconds=expires_at - time.time()), "R"))
        e.add_field(name="Reason", value=reason, inline=False)
        e.timestamp = discord.utils.utcnow()
        await self.bot.send_log(guild, e)
        return case_id

    @staticmethod
    async def _dm(user: discord.abc.User, guild: discord.Guild, action: str, reason: str) -> None:
        try:
            await user.send(embed=embed(f"You were **{action}** in **{guild.name}**.\nReason: {reason}", color=DANGER))
        except discord.HTTPException:
            pass

    async def _reply(self, ctx, text: str, color: int = OK) -> None:
        await ctx.send(embed=embed(text, color=color))

    async def auto_warn(self, member: discord.Member, reason: str) -> None:
        """Used by AutoMod: warn as the bot and apply the server's warn threshold."""
        await self._record(member.guild, member, member.guild.me, "warn", reason)
        await self._check_threshold(member)

    async def _check_threshold(self, member: discord.Member) -> str | None:
        guild = member.guild
        rules = (await self.bot.get_config(guild.id))["warnings"]
        count = await self.bot.db.active_warnings(guild.id, member.id)
        if count < rules["threshold"]:
            return None
        reason = f"Reached {count} warnings"
        action = rules["action"]
        try:
            if action == "kick":
                await self._dm(member, guild, "kicked", reason)
                await member.kick(reason=reason)
            elif action == "ban":
                await self._dm(member, guild, "banned", reason)
                await guild.ban(member, reason=reason, delete_message_seconds=0)
            else:
                action = "timeout"
                await member.timeout(timedelta(minutes=rules["timeout_minutes"]), reason=reason)
        except discord.HTTPException:
            return None
        await self.bot.db.clear_warnings(guild.id, member.id)
        await self._record(guild, member, guild.me, action, reason)
        return action

    # ── warnings & cases ───────────────────────────────────
    @commands.hybrid_command(name="warn")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(member="Who to warn", reason="Why")
    async def warn(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason given"):
        """Warn a member (too many warnings = automatic punishment)."""
        ensure_can_act(ctx, member)
        case_id = await self._record(ctx.guild, member, ctx.author, "warn", reason)
        await self._dm(member, ctx.guild, "warned", reason)
        count = await self.bot.db.active_warnings(ctx.guild.id, member.id)
        rules = (await self.bot.get_config(ctx.guild.id))["warnings"]
        text = f"{member.mention} warned — **{count}/{rules['threshold']}** · case #{case_id}"
        punished = await self._check_threshold(member)
        if punished:
            text += f"\nThreshold reached → **{punished}**."
        await self._reply(ctx, text, WARN)

    @commands.hybrid_command(name="warnings", aliases=["cases", "history"])
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @app_commands.default_permissions(moderate_members=True)
    async def warnings(self, ctx: commands.Context, member: discord.Member):
        """Show a member's moderation history."""
        rows = await self.bot.db.user_cases(ctx.guild.id, member.id)
        active = await self.bot.db.active_warnings(ctx.guild.id, member.id)
        e = embed(title=f"History · {member.display_name}")
        e.set_thumbnail(url=member.display_avatar.url)
        if not rows:
            e.description = "Clean record."
        else:
            e.description = f"Active warnings: **{active}**\n\n" + "\n".join(
                f"`#{r['case_id']}` **{r['action']}** {'' if r['active'] else '~~(cleared)~~'} — "
                f"{discord.utils.escape_markdown(r['reason'][:80])} · <t:{int(r['created_at'])}:R>"
                for r in rows)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="case")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @app_commands.default_permissions(moderate_members=True)
    async def case(self, ctx: commands.Context, case_id: int):
        """Look up a single case by number."""
        r = await self.bot.db.get_case(ctx.guild.id, case_id)
        if not r:
            await self._reply(ctx, f"Case #{case_id} not found.", DANGER)
            return
        e = embed(title=f"Case #{case_id} · {r['action']}", color=ACTION_COLORS.get(r["action"], WARN))
        e.add_field(name="User", value=f"<@{r['user_id']}> (`{r['user_id']}`)")
        e.add_field(name="Moderator", value=f"<@{r['moderator_id']}>")
        e.add_field(name="When", value=f"<t:{int(r['created_at'])}:f>")
        e.add_field(name="Status", value="active" if r["active"] else "inactive")
        e.add_field(name="Reason", value=r["reason"], inline=False)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="delwarn", aliases=["pardon"])
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @app_commands.default_permissions(moderate_members=True)
    async def delwarn(self, ctx: commands.Context, case_id: int):
        """Clear one warning by case number."""
        ok = await self.bot.db.deactivate_case(ctx.guild.id, case_id)
        await self._reply(ctx, f"Case #{case_id} cleared." if ok else f"Case #{case_id} isn't an active case.",
                          OK if ok else DANGER)

    @commands.hybrid_command(name="clearwarns")
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @app_commands.default_permissions(moderate_members=True)
    async def clearwarns(self, ctx: commands.Context, member: discord.Member):
        """Clear all active warnings for a member."""
        n = await self.bot.db.clear_warnings(ctx.guild.id, member.id)
        await self._reply(ctx, f"Cleared **{n}** warning(s) for {member.mention}.")

    # ── punishments ────────────────────────────────────────
    @commands.hybrid_command(name="timeout", aliases=["mute"])
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(member="Who to time out", duration="e.g. 10m, 2h, 1d (max 28d)", reason="Why")
    async def timeout(self, ctx: commands.Context, member: discord.Member, duration: str = "10m",
                      *, reason: str = "No reason given"):
        """Time a member out (mute)."""
        ensure_can_act(ctx, member)
        seconds = parse_duration(duration)
        if not seconds or seconds > MAX_TIMEOUT:
            await self._reply(ctx, "Use a duration like `10m`, `2h` or `1d` (max 28d).", DANGER)
            return
        await member.timeout(timedelta(seconds=seconds), reason=f"{ctx.author}: {reason}")
        case_id = await self._record(ctx.guild, member, ctx.author, "timeout", f"{reason} ({fmt_duration(seconds)})")
        await self._dm(member, ctx.guild, f"timed out for {fmt_duration(seconds)}", reason)
        await self._reply(ctx, f"{member.mention} timed out for **{fmt_duration(seconds)}** · case #{case_id}", WARN)

    @commands.hybrid_command(name="untimeout", aliases=["unmute"])
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @app_commands.default_permissions(moderate_members=True)
    async def untimeout(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason given"):
        """Remove a member's timeout."""
        await member.timeout(None, reason=f"{ctx.author}: {reason}")
        await self._record(ctx.guild, member, ctx.author, "untimeout", reason)
        await self._reply(ctx, f"{member.mention} can talk again.")

    @commands.hybrid_command(name="kick")
    @commands.guild_only()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @app_commands.default_permissions(kick_members=True)
    async def kick(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason given"):
        """Kick a member."""
        ensure_can_act(ctx, member)
        await self._dm(member, ctx.guild, "kicked", reason)
        await member.kick(reason=f"{ctx.author}: {reason}")
        case_id = await self._record(ctx.guild, member, ctx.author, "kick", reason)
        await self._reply(ctx, f"**{member}** kicked · case #{case_id}", DANGER)

    @commands.hybrid_command(name="ban")
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(user="Member or user ID", duration="Optional: 1h, 7d… for a temporary ban",
                           reason="Why")
    async def ban(self, ctx: commands.Context, user: discord.User, duration: Optional[str] = None,
                  *, reason: str = "No reason given"):
        """Ban a user, optionally for a limited time."""
        seconds = parse_duration(duration) if duration else None
        if duration and not seconds:  # not a duration: it was the start of the reason
            reason = f"{duration} {reason}" if reason != "No reason given" else duration
        member = ctx.guild.get_member(user.id)
        if member:
            ensure_can_act(ctx, member)
            await self._dm(member, ctx.guild, f"banned{' for ' + fmt_duration(seconds) if seconds else ''}", reason)
        await ctx.guild.ban(user, reason=f"{ctx.author}: {reason}", delete_message_seconds=86400)
        if seconds:
            case_id = await self._record(ctx.guild, user, ctx.author, "tempban", reason, time.time() + seconds)
            await self._reply(ctx, f"**{user}** banned for **{fmt_duration(seconds)}** · case #{case_id}", DANGER)
        else:
            case_id = await self._record(ctx.guild, user, ctx.author, "ban", reason)
            await self._reply(ctx, f"**{user}** banned · case #{case_id}", DANGER)

    @commands.hybrid_command(name="softban")
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.default_permissions(ban_members=True)
    async def softban(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason given"):
        """Ban and immediately unban to wipe a member's recent messages."""
        ensure_can_act(ctx, member)
        await self._dm(member, ctx.guild, "kicked (softban)", reason)
        await ctx.guild.ban(member, reason=f"{ctx.author}: softban — {reason}", delete_message_seconds=7 * 86400)
        await ctx.guild.unban(member, reason="softban")
        case_id = await self._record(ctx.guild, member, ctx.author, "softban", reason)
        await self._reply(ctx, f"**{member}** softbanned · case #{case_id}", DANGER)

    @commands.hybrid_command(name="unban")
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.default_permissions(ban_members=True)
    async def unban(self, ctx: commands.Context, user: discord.User, *, reason: str = "No reason given"):
        """Unban a user by ID."""
        try:
            await ctx.guild.unban(user, reason=f"{ctx.author}: {reason}")
        except discord.NotFound:
            await self._reply(ctx, "That user isn't banned.", DANGER)
            return
        await self.bot.db.execute(
            "UPDATE cases SET active = 0 WHERE guild_id = ? AND user_id = ? AND action = 'tempban'",
            ctx.guild.id, user.id)
        case_id = await self._record(ctx.guild, user, ctx.author, "unban", reason)
        await self._reply(ctx, f"**{user}** unbanned · case #{case_id}")

    @tasks.loop(minutes=1)
    async def tempban_loop(self) -> None:
        for row in await self.bot.db.expired_tempbans():
            guild = self.bot.get_guild(row["guild_id"])
            await self.bot.db.deactivate_case(row["guild_id"], row["case_id"])
            if not guild:
                continue
            try:
                await guild.unban(discord.Object(row["user_id"]), reason=f"Tempban expired (case #{row['case_id']})")
            except discord.HTTPException:
                continue
            await self._record(guild, discord.Object(row["user_id"]), guild.me, "unban",
                               f"Tempban expired (case #{row['case_id']})")

    @tempban_loop.before_loop
    async def _before(self) -> None:
        await self.bot.wait_until_ready()

    # ── channel tools ──────────────────────────────────────
    @commands.hybrid_command(name="purge", aliases=["clear", "clean"])
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True, read_message_history=True)
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(amount="How many messages to scan (1-500)", member="Only this member's messages",
                           bots="Only messages from bots")
    async def purge(self, ctx: commands.Context, amount: commands.Range[int, 1, 500],
                    member: Optional[discord.Member] = None, bots: bool = False):
        """Bulk delete messages, optionally filtered."""
        await ctx.defer(ephemeral=True)

        def check(m: discord.Message) -> bool:
            if ctx.message and m.id == ctx.message.id:
                return False
            if member and m.author.id != member.id:
                return False
            if bots and not m.author.bot:
                return False
            return True

        if ctx.interaction is None:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass
        deleted = await ctx.channel.purge(limit=amount, check=check)
        await ctx.send(embed=embed(f"Deleted **{len(deleted)}** messages.", color=OK), ephemeral=True,
                       delete_after=5 if ctx.interaction is None else None)

    @commands.hybrid_command(name="slowmode")
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(duration="e.g. 5s, 1m, 0 to turn off (max 6h)")
    async def slowmode(self, ctx: commands.Context, duration: str = "0"):
        """Set the channel slowmode."""
        seconds = 0 if duration.strip() in ("0", "off") else parse_duration(duration if not duration.isdigit() else duration + "s")
        if seconds is None or seconds > 21600:
            await self._reply(ctx, "Use something like `5s`, `1m` or `0` (max 6h).", DANGER)
            return
        await ctx.channel.edit(slowmode_delay=seconds)
        await self._reply(ctx, f"Slowmode {'off' if not seconds else 'set to **' + fmt_duration(seconds) + '**'}.")

    @commands.hybrid_command(name="lock")
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_roles=True)
    @app_commands.default_permissions(manage_channels=True)
    async def lock(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None):
        """Stop @everyone from talking in a channel."""
        channel = channel or ctx.channel
        done = await lockdown.lock_channel(self.bot.db, channel, f"Locked by {ctx.author}")
        await self._reply(ctx, f"🔒 {channel.mention} locked." if done else f"{channel.mention} is already locked.",
                          WARN if done else DANGER)

    @commands.hybrid_command(name="unlock")
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_roles=True)
    @app_commands.default_permissions(manage_channels=True)
    async def unlock(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None):
        """Unlock a channel locked by Rez."""
        channel = channel or ctx.channel
        done = await lockdown.unlock_channel(self.bot.db, channel, f"Unlocked by {ctx.author}")
        await self._reply(ctx, f"🔓 {channel.mention} unlocked." if done else "Rez didn't lock that channel.",
                          OK if done else DANGER)

    @commands.hybrid_command(name="lockdown")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_roles=True)
    @app_commands.default_permissions(manage_guild=True)
    async def lockdown_cmd(self, ctx: commands.Context, *, reason: str = "Emergency lockdown"):
        """Lock every text channel in the server."""
        await ctx.defer()
        n = await lockdown.lock_guild(self.bot.db, ctx.guild, f"{ctx.author}: {reason}")
        await self.bot.security_event(ctx.guild, "manual_lockdown", ctx.author, f"Locked {n} channels — {reason}")
        await self._reply(ctx, f"🚨 Server locked down — **{n}** channels closed. Use `/unlockdown` to reopen.", DANGER)

    @commands.hybrid_command(name="unlockdown")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_roles=True)
    @app_commands.default_permissions(manage_guild=True)
    async def unlockdown(self, ctx: commands.Context):
        """Reopen every channel Rez locked."""
        await ctx.defer()
        n = await lockdown.unlock_guild(self.bot.db, ctx.guild, f"Unlocked by {ctx.author}")
        await self._reply(ctx, f"Lockdown lifted — **{n}** channels reopened.")

    # ── roles & nicknames ──────────────────────────────────
    @commands.hybrid_command(name="role")
    @commands.guild_only()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.describe(member="Member", role="Role to toggle")
    async def role(self, ctx: commands.Context, member: discord.Member, *, role: discord.Role):
        """Give or take a role (toggles)."""
        if role >= ctx.guild.me.top_role or role.managed:
            await self._reply(ctx, "I can't manage that role.", DANGER)
            return
        if ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
            await self._reply(ctx, "That role is above your top role.", DANGER)
            return
        if role in member.roles:
            await member.remove_roles(role, reason=f"By {ctx.author}")
            await self._reply(ctx, f"Removed {role.mention} from {member.mention}.")
        else:
            await member.add_roles(role, reason=f"By {ctx.author}")
            await self._reply(ctx, f"Gave {role.mention} to {member.mention}.")

    @commands.hybrid_command(name="nick")
    @commands.guild_only()
    @commands.has_permissions(manage_nicknames=True)
    @commands.bot_has_permissions(manage_nicknames=True)
    @app_commands.default_permissions(manage_nicknames=True)
    async def nick(self, ctx: commands.Context, member: discord.Member, *, nickname: Optional[str] = None):
        """Change or reset a member's nickname."""
        if member.id != ctx.author.id:
            ensure_can_act(ctx, member)
        await member.edit(nick=nickname[:32] if nickname else None, reason=f"By {ctx.author}")
        await self._reply(ctx, f"Nickname {'set to **' + nickname[:32] + '**' if nickname else 'reset'} for {member.mention}.")


async def setup(bot):
    await bot.add_cog(Moderation(bot))
