"""AutoMod: spam, duplicates, mass mentions, invites, links, caps, bad words and scam links."""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.utils import DANGER, OK, embed

INVITE_RE = re.compile(r"(?:discord(?:app)?\.com/invite|discord\.gg|dsc\.gg)/[\w-]+", re.I)
LINK_RE = re.compile(r"https?://([^\s/<>?#]+)", re.I)
SCAM_TEXT = re.compile(
    r"(free\s*nitro|nitro\s*(?:for\s*free|giveaway|gift)|steam\s*gift|claim\s*(?:your|now)|"
    r"airdrop|crypto\s*giveaway|i'?m\s*leaving\s*cs)", re.I)
OFFICIAL = {"discord.com", "discord.gg", "discordapp.com", "discordapp.net", "discord.gift",
            "discord.media", "discord.new", "discord.dev", "discordstatus.com",
            "steampowered.com", "steamcommunity.com", "steamstatic.com"}
# Domains that imitate Discord/Steam (dlscord, discorcl, steamcommunlty, nitro-gift...)
LOOKALIKE = re.compile(
    r"(d[il1|]s[ck]o?r[dcl]|st[e3]a?m-?c[o0]m+u|st[e3]a?m-?p[o0]w|n[il1]tro-?(?:gift|free|drop))", re.I)

FILTERS = ("spam", "duplicates", "mentions", "invites", "links", "caps", "scam")


def _root_domain(host: str) -> str:
    host = host.lower().split(":")[0]
    parts = host.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


class AutoMod(commands.Cog):
    CATEGORY = "Security"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot
        self.rate: dict[tuple[int, int], deque[float]] = defaultdict(deque)
        self.history: dict[tuple[int, int], deque[tuple[float, str]]] = defaultdict(deque)
        self.last_punish: dict[tuple[int, int], float] = {}
        self.last_notice: dict[tuple[int, int], float] = {}
        self._word_cache: dict[int, tuple[tuple, re.Pattern | None]] = {}

    # ── detection ──────────────────────────────────────────
    def _bad_words(self, guild_id: int, words: list[str]) -> re.Pattern | None:
        key = tuple(words)
        cached = self._word_cache.get(guild_id)
        if cached and cached[0] == key:
            return cached[1]
        pattern = re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b", re.I) if words else None
        self._word_cache[guild_id] = (key, pattern)
        return pattern

    def _check(self, message: discord.Message, s: dict) -> str | None:
        content = message.content or ""
        key = (message.guild.id, message.author.id)
        now = time.monotonic()

        if s["scam"]:
            for host in LINK_RE.findall(content):
                root = _root_domain(host)
                if root not in OFFICIAL and LOOKALIKE.search(root):
                    return "scam"
            if SCAM_TEXT.search(content) and LINK_RE.search(content):
                return "scam"

        if s["spam"]:
            stamps = self.rate[key]
            stamps.append(now)
            while stamps and now - stamps[0] > s["spam_seconds"]:
                stamps.popleft()
            if len(stamps) > s["spam_messages"]:
                return "spam"

        if s["duplicates"] and len(content) >= 4:
            hist = self.history[key]
            hist.append((now, content.lower()))
            while hist and now - hist[0][0] > 30:
                hist.popleft()
            if sum(1 for _, c in hist if c == content.lower()) >= 3:
                return "duplicates"

        if s["mentions"]:
            count = len(set(message.raw_mentions)) + len(set(message.raw_role_mentions))
            if count >= s["max_mentions"]:
                return "mentions"

        if s["invites"] and INVITE_RE.search(content):
            return "invites"

        if s["links"]:
            allowed = {d.lower() for d in s["allowed_domains"]}
            for host in LINK_RE.findall(content):
                if _root_domain(host) not in allowed:
                    return "links"

        if s["caps"]:
            letters = [c for c in content if c.isalpha()]
            if len(letters) >= 12 and sum(c.isupper() for c in letters) * 100 / len(letters) >= s["caps_percent"]:
                return "caps"

        pattern = self._bad_words(message.guild.id, s["bad_words"])
        if pattern and pattern.search(content):
            return "bad_words"
        return None

    async def inspect(self, message: discord.Message) -> bool:
        """Return True if the message was removed."""
        author = message.author
        if not isinstance(author, discord.Member):
            return False
        cfg = await self.bot.get_config(message.guild.id)
        s = cfg["automod"]
        if not s["enabled"]:
            return False
        if author.guild_permissions.manage_messages or author.id == message.guild.owner_id:
            return False
        if message.channel.id in s["exempt_channels"] or any(r.id in s["exempt_roles"] for r in author.roles):
            return False

        reason = self._check(message, s)
        if not reason:
            return False

        try:
            await message.delete()
        except discord.HTTPException:
            pass
        await self._punish(message, author, reason, s)
        return True

    async def _punish(self, message: discord.Message, member: discord.Member, reason: str, s: dict) -> None:
        key = (member.guild.id, member.id)
        now = time.monotonic()
        label = reason.replace("_", " ")
        if now - self.last_punish.get(key, 0) < 10:
            return  # already handled this burst
        self.last_punish[key] = now
        self.rate.pop(key, None)
        self.history.pop(key, None)

        mode = s["punishment"]
        minutes = s["timeout_minutes"]
        if reason == "scam":  # likely a hacked account — always contain it
            mode, minutes = "timeout", max(minutes, 60)

        action = "message deleted"
        if mode == "timeout" and member.guild.me.guild_permissions.moderate_members:
            try:
                await member.timeout(timedelta(minutes=minutes), reason=f"Rez AutoMod: {label}")
                action = f"timed out for {minutes} min"
            except discord.HTTPException:
                pass
        elif mode == "warn":
            moderation = self.bot.get_cog("Moderation")
            if moderation:
                await moderation.auto_warn(member, f"AutoMod: {label}")
                action = "warned"

        if now - self.last_notice.get(key, 0) > 10:
            self.last_notice[key] = now
            try:
                await message.channel.send(
                    embed=embed(f"{member.mention} — message removed (**{label}**), {action}.", color=DANGER),
                    delete_after=8)
            except discord.HTTPException:
                pass

        snippet = discord.utils.escape_markdown((message.content or "")[:300])
        await self.bot.security_event(
            member.guild, f"automod_{reason}", member,
            f"**Filter:** {label}\n**Action:** {action}\n**Channel:** {message.channel.mention}\n>>> {snippet or '*no text*'}")

    # ── commands ───────────────────────────────────────────
    async def _cfg(self, ctx) -> dict:
        return await self.bot.get_config(ctx.guild.id)

    @commands.hybrid_group(name="automod", fallback="status", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    async def automod(self, ctx: commands.Context):
        """Show AutoMod settings."""
        s = (await self._cfg(ctx))["automod"]
        e = embed(title="AutoMod", color=OK if s["enabled"] else DANGER)
        e.description = "**Enabled**" if s["enabled"] else "**Disabled** — turn it on with `/automod enable`."
        e.add_field(name="Filters", value="\n".join(
            f"{'🟢' if s[f] else '⚫'} {f}" for f in FILTERS), inline=True)
        e.add_field(name="Limits", value=(
            f"Spam: {s['spam_messages']} msgs / {s['spam_seconds']}s\n"
            f"Mentions: {s['max_mentions']} per message\nCaps: {s['caps_percent']}%"), inline=True)
        e.add_field(name="Punishment", value=(
            f"{s['punishment']}" + (f" ({s['timeout_minutes']} min)" if s["punishment"] == "timeout" else "")), inline=True)
        e.add_field(name="Bad words", value=str(len(s["bad_words"])), inline=True)
        e.add_field(name="Exempt", value=(
            " ".join(f"<@&{r}>" for r in s["exempt_roles"]) + " " +
            " ".join(f"<#{c}>" for c in s["exempt_channels"])).strip() or "none", inline=True)
        e.set_footer(text="Members with Manage Messages are never filtered.")
        await ctx.send(embed=e)

    async def _save(self, ctx, cfg) -> None:
        await self.bot.save_config(ctx.guild.id, cfg)

    @automod.command(name="enable")
    @commands.has_permissions(manage_guild=True)
    async def am_enable(self, ctx: commands.Context):
        """Turn AutoMod on."""
        cfg = await self._cfg(ctx)
        cfg["automod"]["enabled"] = True
        await self._save(ctx, cfg)
        await ctx.send(embed=embed("AutoMod is **on**.", color=OK))

    @automod.command(name="disable")
    @commands.has_permissions(manage_guild=True)
    async def am_disable(self, ctx: commands.Context):
        """Turn AutoMod off."""
        cfg = await self._cfg(ctx)
        cfg["automod"]["enabled"] = False
        await self._save(ctx, cfg)
        await ctx.send(embed=embed("AutoMod is **off**.", color=DANGER))

    @automod.command(name="filter")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(name="Which filter", enabled="On or off")
    async def am_filter(self, ctx: commands.Context,
                        name: Literal["spam", "duplicates", "mentions", "invites", "links", "caps", "scam"],
                        enabled: bool):
        """Turn a single filter on or off."""
        cfg = await self._cfg(ctx)
        cfg["automod"][name] = enabled
        await self._save(ctx, cfg)
        await ctx.send(embed=embed(f"Filter **{name}** is now **{'on' if enabled else 'off'}**.", color=OK))

    @automod.command(name="limits")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(spam_messages="Messages allowed in the window", spam_seconds="Spam window",
                           max_mentions="Mentions per message", caps_percent="Caps % that counts as shouting")
    async def am_limits(self, ctx: commands.Context,
                        spam_messages: Optional[commands.Range[int, 3, 30]] = None,
                        spam_seconds: Optional[commands.Range[int, 2, 60]] = None,
                        max_mentions: Optional[commands.Range[int, 2, 50]] = None,
                        caps_percent: Optional[commands.Range[int, 50, 100]] = None):
        """Tune AutoMod thresholds."""
        cfg = await self._cfg(ctx)
        s = cfg["automod"]
        for k, v in (("spam_messages", spam_messages), ("spam_seconds", spam_seconds),
                     ("max_mentions", max_mentions), ("caps_percent", caps_percent)):
            if v is not None:
                s[k] = v
        await self._save(ctx, cfg)
        await ctx.send(embed=embed(
            f"Spam {s['spam_messages']}/{s['spam_seconds']}s · mentions {s['max_mentions']} · caps {s['caps_percent']}%",
            title="Limits updated", color=OK))

    @automod.command(name="punishment")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(mode="What happens after a message is removed", minutes="Timeout length")
    async def am_punishment(self, ctx: commands.Context, mode: Literal["delete", "warn", "timeout"],
                            minutes: commands.Range[int, 1, 10080] = 10):
        """Choose the AutoMod punishment."""
        cfg = await self._cfg(ctx)
        cfg["automod"].update(punishment=mode, timeout_minutes=minutes)
        await self._save(ctx, cfg)
        await ctx.send(embed=embed(f"AutoMod punishment: **{mode}**.", color=OK))

    @automod.command(name="badwords")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(action="add, remove or list", word="Word or phrase")
    async def am_badwords(self, ctx: commands.Context, action: Literal["add", "remove", "list"],
                          *, word: Optional[str] = None):
        """Manage the banned words list."""
        cfg = await self._cfg(ctx)
        words: list[str] = cfg["automod"]["bad_words"]
        if action == "list" or not word:
            text = ", ".join(f"||{w}||" for w in words) or "The list is empty."
            await ctx.send(embed=embed(text, title="Banned words"), ephemeral=True)
            return
        word = word.strip().lower()
        if action == "add" and word not in words:
            words.append(word)
        elif action == "remove" and word in words:
            words.remove(word)
        await self._save(ctx, cfg)
        await ctx.send(embed=embed(f"Banned words: **{len(words)}**.", color=OK), ephemeral=True)

    @automod.command(name="domains")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(action="add, remove or list", domain="e.g. youtube.com")
    async def am_domains(self, ctx: commands.Context, action: Literal["add", "remove", "list"],
                         domain: Optional[str] = None):
        """Domains allowed when the links filter is on."""
        cfg = await self._cfg(ctx)
        domains: list[str] = cfg["automod"]["allowed_domains"]
        if action == "list" or not domain:
            await ctx.send(embed=embed(", ".join(domains) or "none", title="Allowed domains"))
            return
        domain = _root_domain(domain.replace("https://", "").replace("http://", "").split("/")[0])
        if action == "add" and domain not in domains:
            domains.append(domain)
        elif action == "remove" and domain in domains:
            domains.remove(domain)
        await self._save(ctx, cfg)
        await ctx.send(embed=embed(f"Allowed domains: {', '.join(domains) or 'none'}", color=OK))

    @automod.command(name="exemptrole")
    @commands.has_permissions(manage_guild=True)
    async def am_exempt_role(self, ctx: commands.Context, action: Literal["add", "remove"], role: discord.Role):
        """Roles AutoMod ignores."""
        cfg = await self._cfg(ctx)
        roles: list[int] = cfg["automod"]["exempt_roles"]
        if action == "add" and role.id not in roles:
            roles.append(role.id)
        elif action == "remove" and role.id in roles:
            roles.remove(role.id)
        await self._save(ctx, cfg)
        await ctx.send(embed=embed(f"{role.mention} {'is now' if action == 'add' else 'is no longer'} exempt.", color=OK))

    @automod.command(name="exemptchannel")
    @commands.has_permissions(manage_guild=True)
    async def am_exempt_channel(self, ctx: commands.Context, action: Literal["add", "remove"],
                                channel: discord.TextChannel):
        """Channels AutoMod ignores."""
        cfg = await self._cfg(ctx)
        chans: list[int] = cfg["automod"]["exempt_channels"]
        if action == "add" and channel.id not in chans:
            chans.append(channel.id)
        elif action == "remove" and channel.id in chans:
            chans.remove(channel.id)
        await self._save(ctx, cfg)
        await ctx.send(embed=embed(f"{channel.mention} {'is now' if action == 'add' else 'is no longer'} exempt.", color=OK))


async def setup(bot):
    await bot.add_cog(AutoMod(bot))
