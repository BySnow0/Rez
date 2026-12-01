"""Server log: deleted/edited messages, joins/leaves, bans, role & nickname changes, channels and roles."""

from __future__ import annotations

import discord
from discord.ext import commands

from core.utils import DANGER, INFO, OK, WARN, embed, fmt_duration


def _clip(text: str | None, limit: int = 1000) -> str:
    text = text or "*no text*"
    return text if len(text) <= limit else text[: limit - 1] + "…"


class ServerLog(commands.Cog, name="Logging"):
    CATEGORY = "Security"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot

    async def _log(self, guild: discord.Guild | None, e: discord.Embed) -> None:
        if guild is None:
            return
        e.timestamp = discord.utils.utcnow()
        await self.bot.send_log(guild, e)

    # ── messages ───────────────────────────────────────────
    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if not message.guild or message.author.bot:
            return
        e = embed(_clip(message.content), title="Message deleted", color=DANGER)
        e.set_author(name=str(message.author), icon_url=message.author.display_avatar.url)
        e.add_field(name="Channel", value=message.channel.mention)
        if message.attachments:
            e.add_field(name="Attachments", value="\n".join(a.filename for a in message.attachments)[:1000])
        e.set_footer(text=f"User {message.author.id}")
        await self._log(message.guild, e)

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]) -> None:
        if not messages or not messages[0].guild:
            return
        first = messages[0]
        await self._log(first.guild, embed(f"**{len(messages)}** messages deleted in {first.channel.mention}.",
                                           title="Bulk delete", color=DANGER))

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if not after.guild or after.author.bot or before.content == after.content:
            return
        e = embed(title="Message edited", color=WARN)
        e.set_author(name=str(after.author), icon_url=after.author.display_avatar.url)
        e.add_field(name="Before", value=_clip(before.content), inline=False)
        e.add_field(name="After", value=_clip(after.content), inline=False)
        e.add_field(name="Channel", value=f"{after.channel.mention} · [jump]({after.jump_url})")
        await self._log(after.guild, e)

    # ── members ────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        age = discord.utils.utcnow() - member.created_at
        e = embed(f"{member.mention} joined · member #{member.guild.member_count}", title="Member joined", color=OK)
        e.set_author(name=str(member), icon_url=member.display_avatar.url)
        e.add_field(name="Account age", value=fmt_duration(age.total_seconds()) + (" ⚠ new" if age.days < 7 else ""))
        e.set_footer(text=f"User {member.id}")
        await self._log(member.guild, e)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        roles = ", ".join(r.mention for r in member.roles[1:][:15]) or "none"
        e = embed(f"{member.mention} left", title="Member left", color=DANGER)
        e.set_author(name=str(member), icon_url=member.display_avatar.url)
        e.add_field(name="Roles", value=roles)
        e.set_footer(text=f"User {member.id}")
        await self._log(member.guild, e)

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        await self._log(guild, embed(f"{user.mention} (`{user.id}`) was banned.", title="Member banned", color=DANGER))

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        await self._log(guild, embed(f"{user.mention} (`{user.id}`) was unbanned.", title="Member unbanned", color=OK))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.nick != after.nick:
            e = embed(f"{after.mention}\n**{before.nick or before.name}** → **{after.nick or after.name}**",
                      title="Nickname changed", color=INFO)
            await self._log(after.guild, e)
        added = [r for r in after.roles if r not in before.roles]
        removed = [r for r in before.roles if r not in after.roles]
        if added or removed:
            lines = [f"+ {r.mention}" for r in added] + [f"− {r.mention}" for r in removed]
            await self._log(after.guild, embed(f"{after.mention}\n" + "\n".join(lines),
                                               title="Roles updated", color=INFO))
        if before.timed_out_until != after.timed_out_until:
            if after.timed_out_until:
                text = f"{after.mention} timed out until {discord.utils.format_dt(after.timed_out_until, 'f')}"
            else:
                text = f"{after.mention} timeout removed"
            await self._log(after.guild, embed(text, title="Timeout", color=WARN))

    # ── structure ──────────────────────────────────────────
    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await self._log(channel.guild, embed(f"{channel.mention} (`{channel.name}`)", title="Channel created", color=OK))

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._log(channel.guild, embed(f"`#{channel.name}`", title="Channel deleted", color=DANGER))

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        await self._log(role.guild, embed(f"{role.mention} (`{role.name}`)", title="Role created", color=OK))

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await self._log(role.guild, embed(f"`@{role.name}`", title="Role deleted", color=DANGER))

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        if before.permissions == after.permissions and before.name == after.name:
            return
        gained = [p for p, v in after.permissions if v and not getattr(before.permissions, p)]
        lost = [p for p, v in before.permissions if v and not getattr(after.permissions, p)]
        lines = []
        if before.name != after.name:
            lines.append(f"Name: `{before.name}` → `{after.name}`")
        if gained:
            lines.append("Gained: " + ", ".join(f"`{p}`" for p in gained))
        if lost:
            lines.append("Lost: " + ", ".join(f"`{p}`" for p in lost))
        color = DANGER if "administrator" in gained else INFO
        await self._log(after.guild, embed(f"{after.mention}\n" + "\n".join(lines), title="Role updated", color=color))


async def setup(bot):
    await bot.add_cog(ServerLog(bot))
