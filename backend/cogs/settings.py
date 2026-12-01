"""Server setup: one-command protection (/setup), security score (/security) and /config."""

from __future__ import annotations

from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from core import config
from core.utils import DANGER, OK, WARN, embed

REQUIRED_PERMS = ("view_audit_log", "manage_roles", "manage_channels", "kick_members", "ban_members",
                  "moderate_members", "manage_messages", "manage_webhooks")


def _role_is_top(guild: discord.Guild) -> bool:
    me = guild.me.top_role
    return all(r <= me or r.managed for r in guild.roles if r.permissions.administrator or r.permissions.manage_roles)


class Settings(commands.Cog):
    CATEGORY = "Setup"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot

    # ── security score ─────────────────────────────────────
    async def _score(self, guild: discord.Guild) -> tuple[int, list[str], list[str]]:
        cfg = await self.bot.get_config(guild.id)
        good, todo = [], []
        score = 0

        def check(ok: bool, points: int, yes: str, no: str) -> None:
            nonlocal score
            if ok:
                score += points
                good.append(yes)
            else:
                todo.append(no)

        check(cfg["antinuke"]["enabled"], 25, "Anti-nuke on", "Owner: `/antinuke enable`")
        check(cfg["antiraid"]["enabled"], 15, "Anti-raid on", "`/antiraid enable`")
        check(cfg["automod"]["enabled"], 15, "AutoMod on", "`/automod enable`")
        check(bool(guild.get_channel(cfg["log_channel"] or 0)), 10, "Log channel set", "`/config logs #channel`")
        check(cfg["verification"]["enabled"], 10, "Verification on", "`/verification setup @role`")
        check(cfg["antiraid"]["min_account_age_days"] > 0, 5, "Account-age gate on",
              "`/antiraid accountage 3` blocks throwaway accounts")
        missing = [p for p in REQUIRED_PERMS if not getattr(guild.me.guild_permissions, p)]
        check(not missing, 10, "Rez has every permission it needs",
              "Missing permissions: " + ", ".join(f"`{p}`" for p in missing))
        check(_role_is_top(guild), 10, "Rez's role is above every admin role",
              "Move Rez's role to the top of the role list")
        return score, good, todo

    @commands.hybrid_command(name="security")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    async def security(self, ctx: commands.Context):
        """Security score and what to fix next."""
        score, good, todo = await self._score(ctx.guild)
        color = OK if score >= 80 else WARN if score >= 50 else DANGER
        bar = "█" * (score // 10) + "░" * (10 - score // 10)
        e = embed(f"`{bar}` **{score}/100**", title=f"Security · {ctx.guild.name}", color=color)
        if good:
            e.add_field(name="Protected", value="\n".join(f"✓ {g}" for g in good), inline=False)
        if todo:
            e.add_field(name="To do", value="\n".join(f"• {t}" for t in todo), inline=False)
        else:
            e.add_field(name="Nice", value="This server is fully protected.", inline=False)
        await ctx.send(embed=e)

    # ── one-command setup ──────────────────────────────────
    @commands.hybrid_command(name="setup")
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(log_channel="Existing channel for logs (a private #rez-logs is created otherwise)")
    async def setup_cmd(self, ctx: commands.Context, log_channel: Optional[discord.TextChannel] = None):
        """Turn on recommended protection in one step."""
        await ctx.defer()
        guild = ctx.guild
        cfg = await self.bot.get_config(guild.id)
        notes = []

        channel = log_channel or guild.get_channel(cfg["log_channel"] or 0)
        if channel is None and guild.me.guild_permissions.manage_channels:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True,
                                                      attach_files=True),
            }
            channel = await guild.create_text_channel("rez-logs", overwrites=overwrites,
                                                      reason="Rez setup: security log channel")
            notes.append(f"Created private log channel {channel.mention}")
        if channel:
            cfg["log_channel"] = channel.id

        cfg["automod"].update(enabled=True, spam=True, duplicates=True, mentions=True, invites=True, scam=True)
        cfg["antiraid"].update(enabled=True)
        notes.append("AutoMod on: spam, duplicates, mass mentions, invites, scam links")
        notes.append(f"Anti-raid on: {cfg['antiraid']['join_threshold']} joins/{cfg['antiraid']['join_seconds']}s → {cfg['antiraid']['action']}")
        if ctx.author.id == guild.owner_id:
            cfg["antinuke"]["enabled"] = True
            notes.append("Anti-nuke on (only you can change it)")
        else:
            notes.append("Anti-nuke: the server owner must run `/antinuke enable`")
        await self.bot.save_config(guild.id, cfg)

        score, _, todo = await self._score(guild)
        e = embed("\n".join(f"✓ {n}" for n in notes), title="Rez is protecting this server", color=OK)
        if todo:
            e.add_field(name=f"Score {score}/100 — next steps", value="\n".join(f"• {t}" for t in todo), inline=False)
        await ctx.send(embed=e)

    # ── /config ────────────────────────────────────────────
    @commands.hybrid_group(name="config", fallback="show", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    async def config_group(self, ctx: commands.Context):
        """Show this server's Rez settings."""
        cfg = await self.bot.get_config(ctx.guild.id)
        w = cfg["warnings"]
        e = embed(title="Server settings")
        e.add_field(name="Prefix", value=f"`{cfg['prefix'] or config.DEFAULT_PREFIX}` (slash commands always work)")
        e.add_field(name="Log channel", value=f"<#{cfg['log_channel']}>" if cfg["log_channel"] else "not set")
        e.add_field(name="Autorole", value=f"<@&{cfg['autorole']}>" if cfg["autorole"] else "off")
        e.add_field(name="Warnings", value=f"{w['threshold']} → {w['action']}"
                    + (f" ({w['timeout_minutes']} min)" if w["action"] == "timeout" else ""))
        e.add_field(name="Levels", value=("on" if cfg["levels"]["enabled"] else "off")
                    + (" · announce" if cfg["levels"]["announce"] else ""))
        e.add_field(name="Protection", value="`/automod` · `/antiraid` · `/antinuke` · `/verification`", inline=False)
        await ctx.send(embed=e)

    async def _save(self, ctx, cfg, text: str) -> None:
        await self.bot.save_config(ctx.guild.id, cfg)
        await ctx.send(embed=embed(text, color=OK))

    @config_group.command(name="logs")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(channel="Log channel (leave empty to turn logs off)")
    async def cfg_logs(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None):
        """Set the security & moderation log channel."""
        cfg = await self.bot.get_config(ctx.guild.id)
        if channel and not channel.permissions_for(ctx.guild.me).send_messages:
            await ctx.send(embed=embed(f"I can't send messages in {channel.mention}.", color=DANGER))
            return
        cfg["log_channel"] = channel.id if channel else None
        await self._save(ctx, cfg, f"Logs → {channel.mention}" if channel else "Logs turned off.")

    @config_group.command(name="prefix")
    @commands.has_permissions(manage_guild=True)
    async def cfg_prefix(self, ctx: commands.Context, prefix: commands.Range[str, 1, 5]):
        """Change the text-command prefix."""
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["prefix"] = prefix
        await self._save(ctx, cfg, f"Prefix set to `{prefix}`.")

    @config_group.command(name="warnings")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(threshold="Warnings before punishment", action="What happens", minutes="Timeout length")
    async def cfg_warnings(self, ctx: commands.Context, threshold: commands.Range[int, 1, 20],
                           action: Literal["timeout", "kick", "ban"], minutes: commands.Range[int, 1, 40320] = 60):
        """Set what happens after too many warnings."""
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["warnings"].update(threshold=threshold, action=action, timeout_minutes=minutes)
        await self._save(ctx, cfg, f"At **{threshold}** warnings → **{action}**.")

    @config_group.command(name="levels")
    @commands.has_permissions(manage_guild=True)
    async def cfg_levels(self, ctx: commands.Context, enabled: bool, announce: bool = True):
        """Turn XP levels and level-up messages on or off."""
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["levels"].update(enabled=enabled, announce=announce)
        await self._save(ctx, cfg, f"Levels {'on' if enabled else 'off'}, announcements {'on' if announce else 'off'}.")

    @config_group.command(name="autorole")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(role="Role for new members (leave empty to turn off)")
    async def cfg_autorole(self, ctx: commands.Context, role: Optional[discord.Role] = None):
        """Give a role to everyone who joins."""
        if role and (role >= ctx.guild.me.top_role or role.managed or role.permissions.administrator):
            await ctx.send(embed=embed("I can't (or shouldn't) give that role automatically.", color=DANGER))
            return
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["autorole"] = role.id if role else None
        await self._save(ctx, cfg, f"New members get {role.mention}." if role else "Autorole off.")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        cfg = await self.bot.get_config(member.guild.id)
        role = member.guild.get_role(cfg["autorole"] or 0)
        if role:
            try:
                await member.add_roles(role, reason="Rez autorole")
            except discord.HTTPException:
                pass


async def setup(bot):
    await bot.add_cog(Settings(bot))
