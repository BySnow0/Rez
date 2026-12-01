"""Verification gate: new members press a button and solve a tiny captcha to get the member role."""

from __future__ import annotations

import random
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.utils import DANGER, OK, embed


class CaptchaModal(discord.ui.Modal, title="Verification"):
    def __init__(self, bot, role_id: int):
        super().__init__(timeout=120)
        self.bot = bot
        self.role_id = role_id
        a, b = random.randint(2, 9), random.randint(2, 9)
        self.expected = str(a + b)
        self.answer = discord.ui.TextInput(label=f"What is {a} + {b}?", max_length=3, placeholder="Answer")
        self.add_item(self.answer)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if self.answer.value.strip() != self.expected:
            await self.bot.db.add_event(guild.id, "captcha_failed", interaction.user.id, "Wrong captcha answer")
            await interaction.response.send_message(
                embed=embed("Wrong answer — press **Verify** to try again.", color=DANGER), ephemeral=True)
            return
        role = guild.get_role(self.role_id)
        if role is None:
            await interaction.response.send_message(
                embed=embed("The verified role no longer exists. Ask an admin to run `/verification setup`.", color=DANGER),
                ephemeral=True)
            return
        try:
            await interaction.user.add_roles(role, reason="Rez verification passed")
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=embed("I can't give that role — my role must be above it.", color=DANGER), ephemeral=True)
            return
        await interaction.response.send_message(embed=embed(f"You're verified. Welcome to **{guild.name}**!", color=OK),
                                                ephemeral=True)
        await self.bot.send_log(guild, embed(f"{interaction.user.mention} passed verification.",
                                             title="Verification", color=OK))


class VerifyView(discord.ui.View):
    """Persistent: survives restarts because the custom_id is fixed."""

    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Verify", style=discord.ButtonStyle.success, custom_id="rez:verify")
    async def verify(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        s = (await self.bot.get_config(interaction.guild.id))["verification"]
        if not s["enabled"] or not s["role"]:
            await interaction.response.send_message(embed=embed("Verification is not set up here.", color=DANGER),
                                                    ephemeral=True)
            return
        if any(r.id == s["role"] for r in interaction.user.roles):
            await interaction.response.send_message(embed=embed("You're already verified.", color=OK), ephemeral=True)
            return
        await interaction.response.send_modal(CaptchaModal(self.bot, s["role"]))


class Verification(commands.Cog):
    CATEGORY = "Security"
    ROLE = "admin"

    def __init__(self, bot):
        self.bot = bot
        bot.add_view(VerifyView(bot))

    @commands.hybrid_group(name="verification", fallback="status", invoke_without_command=True)
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    async def verification(self, ctx: commands.Context):
        """Show verification settings."""
        s = (await self.bot.get_config(ctx.guild.id))["verification"]
        if not s["enabled"]:
            await ctx.send(embed=embed("Verification is **off**. Set it up with `/verification setup`.", color=DANGER))
            return
        await ctx.send(embed=embed(f"Verification is **on**.\nRole: <@&{s['role']}>\nPanel: <#{s['channel']}>",
                                   title="Verification", color=OK))

    @verification.command(name="setup")
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_roles=True)
    @app_commands.describe(role="Role given after verifying", channel="Where to post the Verify panel")
    async def v_setup(self, ctx: commands.Context, role: discord.Role,
                      channel: Optional[discord.TextChannel] = None):
        """Post the Verify panel and turn verification on."""
        channel = channel or ctx.channel
        if role >= ctx.guild.me.top_role or role.managed:
            await ctx.send(embed=embed("I can't assign that role — put my role above it.", color=DANGER))
            return
        if role.permissions.administrator or role.permissions.manage_guild:
            await ctx.send(embed=embed("Refusing: that role has admin-level permissions.", color=DANGER))
            return
        panel = embed(
            "This server is protected by **Rez**.\nPress **Verify** and answer a quick question to get access.",
            title=f"Welcome to {ctx.guild.name}")
        await channel.send(embed=panel, view=VerifyView(self.bot))
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["verification"].update(enabled=True, role=role.id, channel=channel.id)
        await self.bot.save_config(ctx.guild.id, cfg)
        await ctx.send(embed=embed(
            f"Verification is **on**. Panel posted in {channel.mention}.\n"
            f"Tip: hide your other channels from @everyone and allow {role.mention} to see them.", color=OK))

    @verification.command(name="disable")
    @commands.has_permissions(manage_guild=True)
    async def v_disable(self, ctx: commands.Context):
        """Turn verification off."""
        cfg = await self.bot.get_config(ctx.guild.id)
        cfg["verification"]["enabled"] = False
        await self.bot.save_config(ctx.guild.id, cfg)
        await ctx.send(embed=embed("Verification is **off**.", color=DANGER))


async def setup(bot):
    await bot.add_cog(Verification(bot))
