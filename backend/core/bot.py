"""The RezBot class: storage, logging, message pipeline, error handling, API snapshot."""

from __future__ import annotations

import logging
import time
import traceback

import discord
from discord import app_commands
from discord.ext import commands, tasks

from . import config
from .db import Database
from .utils import DANGER, HierarchyError, embed, fmt_duration

log = logging.getLogger("rez")

EXTENSIONS = (
    "security.antinuke",
    "security.antiraid",
    "security.automod",
    "security.verification",
    "logging_cog",
    "moderation",
    "settings",
    "utility",
    "tickets",
    "giveaways",
    "economy",
    "casino",
    "levels",
    "owner",
)


async def _get_prefix(bot: "RezBot", message: discord.Message):
    prefix = config.DEFAULT_PREFIX
    if message.guild:
        prefix = (await bot.db.guild_config(message.guild.id)).get("prefix") or prefix
    return commands.when_mentioned_or(prefix)(bot, message)


class RezBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(
            command_prefix=_get_prefix,
            intents=intents,
            help_command=None,
            owner_ids=config.OWNER_IDS,
            case_insensitive=True,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
        )
        self.db = Database(config.DB_PATH)
        self.started_at = time.time()
        self.commands_used = 0
        self.snapshot: dict = {"status": "starting", "updatedAt": 0}

    # ── startup / shutdown ─────────────────────────────────
    async def setup_hook(self) -> None:
        await self.db.connect()
        await self.db.preload_configs()
        self.commands_used = int(await self.db.get_meta("commands_used") or 0)

        for ext in EXTENSIONS:
            await self.load_extension(f"cogs.{ext}")
            log.info("Loaded cogs.%s", ext)

        if config.SYNC_COMMANDS:
            if config.DEV_GUILD_ID:
                guild = discord.Object(config.DEV_GUILD_ID)
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
            else:
                synced = await self.tree.sync()
            log.info("Synced %d slash commands", len(synced))

        self.tree.on_error = self._on_app_command_error
        self.snapshot_loop.start()

    async def close(self) -> None:
        if self.snapshot_loop.is_running():
            self.snapshot_loop.cancel()
        try:
            await self.db.set_meta("commands_used", str(self.commands_used))
        except Exception:
            pass
        await self.db.close()
        await super().close()

    async def on_ready(self) -> None:
        log.info("Logged in as %s — %d servers", self.user, len(self.guilds))
        await self.change_presence(activity=discord.Activity(
            type=discord.ActivityType.watching, name=f"{len(self.guilds)} servers | /help"))

    # ── config helpers ─────────────────────────────────────
    async def get_config(self, guild_id: int) -> dict:
        return await self.db.guild_config(guild_id)

    async def save_config(self, guild_id: int, data: dict) -> None:
        await self.db.save_guild_config(guild_id, data)

    # ── logging ────────────────────────────────────────────
    async def send_log(self, guild: discord.Guild, payload: discord.Embed,
                       file: discord.File | None = None) -> None:
        cfg = await self.get_config(guild.id)
        channel = guild.get_channel(cfg.get("log_channel") or 0)
        if not isinstance(channel, discord.TextChannel):
            return
        if not channel.permissions_for(guild.me).send_messages:
            return
        try:
            await channel.send(embed=payload, file=file)
        except discord.HTTPException:
            pass

    async def security_event(self, guild: discord.Guild, kind: str, user: discord.abc.User | None,
                             detail: str, *, alert: bool = True) -> None:
        await self.db.add_event(guild.id, kind, user.id if user else None, detail)
        if alert:
            e = embed(detail, title=f"Security · {kind.replace('_', ' ').title()}", color=DANGER)
            if user:
                e.set_author(name=f"{user} ({user.id})", icon_url=user.display_avatar.url)
            e.timestamp = discord.utils.utcnow()
            await self.send_log(guild, e)

    # ── message pipeline ───────────────────────────────────
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return
        if message.guild:
            automod = self.get_cog("AutoMod")
            if automod and await automod.inspect(message):
                return  # removed by automod: no commands, no XP
            levels = self.get_cog("Levels")
            if levels:
                await levels.on_chat(message)
        await self.process_commands(message)

    async def on_command_completion(self, ctx: commands.Context) -> None:
        self.commands_used += 1

    # ── errors ─────────────────────────────────────────────
    async def on_command_error(self, ctx: commands.Context, error: Exception) -> None:
        if isinstance(error, commands.HybridCommandError):
            error = error.original
        if isinstance(error, (commands.CommandInvokeError, app_commands.CommandInvokeError)):
            error = error.original
        if isinstance(error, commands.CommandNotFound):
            return

        message = None
        if isinstance(error, HierarchyError):
            message = str(error)
        elif isinstance(error, (commands.MissingPermissions, app_commands.MissingPermissions)):
            perms = ", ".join(p.replace("_", " ") for p in error.missing_permissions)
            message = f"You need the **{perms}** permission."
        elif isinstance(error, (commands.BotMissingPermissions, app_commands.BotMissingPermissions)):
            perms = ", ".join(p.replace("_", " ") for p in error.missing_permissions)
            message = f"I need the **{perms}** permission for that."
        elif isinstance(error, commands.NotOwner):
            message = "Only the bot owner can use this."
        elif isinstance(error, commands.NoPrivateMessage):
            message = "This only works inside a server."
        elif isinstance(error, (commands.CommandOnCooldown, app_commands.CommandOnCooldown)):
            message = f"Slow down — try again in **{fmt_duration(error.retry_after + 1)}**."
        elif isinstance(error, commands.MissingRequiredArgument):
            message = f"Missing `{error.param.name}`. Usage: `{ctx.clean_prefix}{ctx.command.qualified_name} {ctx.command.signature}`"
        elif isinstance(error, (commands.BadArgument, commands.BadLiteralArgument,
                                app_commands.TransformerError)):
            message = f"Invalid argument. {error}"
        elif isinstance(error, (commands.CheckFailure, app_commands.CheckFailure)):
            message = str(error) or "You can't use this command."
        elif isinstance(error, discord.Forbidden):
            message = "Discord refused that action — check my permissions and role position."

        if message is None:
            log.error("Error in %s:\n%s", ctx.command,
                      "".join(traceback.format_exception(type(error), error, error.__traceback__)))
            message = "Something went wrong running that command."
        try:
            await ctx.send(embed=embed(message, color=DANGER), ephemeral=True)
        except discord.HTTPException:
            pass

    async def _on_app_command_error(self, interaction: discord.Interaction,
                                    error: app_commands.AppCommandError) -> None:
        # Hybrid commands route through on_command_error; this covers pure app commands.
        log.error("App command error: %s", error)
        msg = embed("Something went wrong running that command.", color=DANGER)
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=msg, ephemeral=True)
            else:
                await interaction.response.send_message(embed=msg, ephemeral=True)
        except discord.HTTPException:
            pass

    # ── API snapshot ───────────────────────────────────────
    def command_catalog(self) -> list[dict]:
        out = []
        for cmd in self.walk_commands():
            if cmd.hidden or isinstance(cmd, commands.Group) and not getattr(cmd, "fallback", None) and cmd.commands:
                continue
            cog = cmd.cog
            role = cmd.extras.get("role") or (cmd.parent.extras.get("role") if cmd.parent else None) \
                or getattr(cog, "ROLE", "user")
            fallback = getattr(cmd, "fallback", None)
            if not isinstance(cmd, (commands.HybridCommand, commands.HybridGroup)):
                slash = f"{config.DEFAULT_PREFIX}{cmd.qualified_name}"  # prefix-only command
            elif fallback:
                slash = f"/{cmd.qualified_name} {fallback}"
            else:
                slash = f"/{cmd.qualified_name}"
            out.append({
                "name": slash,
                "usage": f"{config.DEFAULT_PREFIX}{cmd.qualified_name} "
                         f"{cmd.signature.replace(chr(34), '').replace('|', '/')}".strip(),
                "description": cmd.short_doc or "",
                "category": getattr(cog, "CATEGORY", "Other"),
                "role": role,
            })
        return sorted(out, key=lambda c: (c["category"], c["name"]))

    @tasks.loop(seconds=20)
    async def snapshot_loop(self) -> None:
        try:
            eco = await self.db.economy_stats()
            top = []
            for row in await self.db.top_balances(5):
                user = self.get_user(row["user_id"])
                top.append({
                    "id": str(row["user_id"]),
                    "name": user.display_name if user else f"User {str(row['user_id'])[:6]}",
                    "avatar": user.display_avatar.url if user else None,
                    "balance": row["balance"],
                })
            security = await self.db.security_stats()
            protected = 0
            for guild in self.guilds:
                cfg = self.db.cached_config(guild.id)
                if cfg and (cfg["antinuke"]["enabled"] or cfg["antiraid"]["enabled"] or cfg["automod"]["enabled"]):
                    protected += 1
            security["protectedServers"] = protected
            await self.db.set_meta("commands_used", str(self.commands_used))
            self.snapshot = {
                "status": "online" if self.is_ready() else "starting",
                "version": config.VERSION,
                "servers": len(self.guilds),
                "users": sum(g.member_count or 0 for g in self.guilds),
                "latency": round(self.latency * 1000) if self.is_ready() else None,
                "commandsUsed": self.commands_used,
                "startedAt": self.started_at,
                "commands": self.command_catalog(),
                "economy": {
                    "totalUsers": eco["total_users"],
                    "totalCoins": eco["total_coins"],
                    "averageBalance": round(eco["avg_balance"], 2),
                    "topUsers": top,
                },
                "security": security,
                "updatedAt": time.time(),
            }
        except Exception:
            log.exception("Snapshot refresh failed")

    @snapshot_loop.before_loop
    async def _before_snapshot(self) -> None:
        await self.wait_until_ready()
