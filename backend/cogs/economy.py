"""Global economy: balance, work, daily, pay, rob, shop with real item effects, fish & mine."""

from __future__ import annotations

import random
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.utils import DANGER, OK, WARN, WHITE, embed, fmt_duration, money

# key: (name, price, description, stackable max)
SHOP = {
    "fishing_rod": ("Fishing Rod", 500, "Unlocks /fish", 1),
    "pickaxe": ("Pickaxe", 750, "Unlocks /mine", 1),
    "lucky_coin": ("Lucky Coin", 1000, "+10% on every casino win", 1),
    "briefcase": ("Briefcase", 2000, "+25% pay from /work", 1),
    "shield": ("Shield", 1500, "Blocks one robbery (used up)", 3),
}

JOBS = ["Finished a shift at the office", "Helped at a construction site", "Delivered orders across the city",
        "Shipped a client's feature", "Sold a digital commission", "Sorted packages at the warehouse",
        "Fixed a server's permissions", "Moderated a busy chat"]
FISH = [("an old boot", 0, 20), ("a sardine", 40, 30), ("a trout", 90, 25), ("a salmon", 180, 15),
        ("a golden koi", 600, 2)]
ORES = [("stone", 10, 35), ("copper", 60, 30), ("iron", 120, 20), ("gold", 300, 10), ("a diamond", 900, 2)]


def _item_key(text: str) -> str | None:
    t = text.lower().strip().replace(" ", "_")
    if t in SHOP:
        return t
    for key, (name, *_rest) in SHOP.items():
        if name.lower() == text.lower().strip():
            return key
    return None


class ShopView(discord.ui.View):
    def __init__(self, cog: "Economy", buyer_id: int):
        super().__init__(timeout=90)
        self.cog = cog
        self.buyer_id = buyer_id
        select = discord.ui.Select(placeholder="Buy an item…", options=[
            discord.SelectOption(label=f"{name} — {money(price)}", value=key, description=desc)
            for key, (name, price, desc, _) in SHOP.items()])
        select.callback = self.on_buy
        self.select = select
        self.add_item(select)

    async def on_buy(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.buyer_id:
            await interaction.response.send_message("Open your own shop with `/shop`.", ephemeral=True)
            return
        text, color = await self.cog.buy(interaction.user.id, self.select.values[0])
        await interaction.response.send_message(embed=embed(text, color=color), ephemeral=True)


class Economy(commands.Cog):
    CATEGORY = "Economy"
    ROLE = "user"

    def __init__(self, bot):
        self.bot = bot

    @property
    def db(self):
        return self.bot.db

    async def _cooldown(self, ctx, key: str, seconds: int) -> bool:
        left = await self.db.cooldown_left(ctx.author.id, key)
        if left > 0:
            await ctx.send(embed=embed(f"Come back in **{fmt_duration(left)}**.", color=WARN), ephemeral=True)
            return False
        await self.db.set_cooldown(ctx.author.id, key, seconds)
        return True

    async def buy(self, user_id: int, key: str) -> tuple[str, int]:
        name, price, desc, max_qty = SHOP[key]
        owned = (await self.db.inventory(user_id)).get(key, 0)
        if owned >= max_qty:
            return f"You already have the max of **{name}**.", WARN
        if not await self.db.take_money(user_id, price):
            return f"You need **{money(price)}** — you have {money(await self.db.balance(user_id))}.", DANGER
        await self.db.give_item(user_id, key)
        return f"Bought **{name}** for {money(price)}. {desc}.", OK

    # ── commands ───────────────────────────────────────────
    @commands.hybrid_command(name="balance", aliases=["bal", "money"])
    async def balance(self, ctx: commands.Context, member: Optional[discord.User] = None):
        """Check a wallet."""
        user = member or ctx.author
        row = await self.db.ensure_user(user.id)
        e = embed(color=WHITE)
        e.set_author(name=user.display_name, icon_url=user.display_avatar.url)
        e.add_field(name="Balance", value=money(row["balance"]))
        e.add_field(name="Earned", value=money(row["total_earned"]))
        e.add_field(name="Spent", value=money(row["total_spent"]))
        await ctx.send(embed=e)

    @commands.hybrid_command(name="work")
    async def work(self, ctx: commands.Context):
        """Earn $50–200 (every 30 min)."""
        if not await self._cooldown(ctx, "work", 1800):
            return
        pay = random.randint(50, 200)
        bonus = ""
        if await self.db.has_item(ctx.author.id, "briefcase"):
            extra = pay // 4
            pay += extra
            bonus = f" (+{money(extra)} briefcase)"
        balance = await self.db.add_money(ctx.author.id, pay)
        e = embed(f"{random.choice(JOBS)} and earned **{money(pay)}**{bonus}.", color=OK)
        e.set_footer(text=f"Balance {money(balance)} · next shift in 30 min")
        await ctx.send(embed=e)

    @commands.hybrid_command(name="daily")
    async def daily(self, ctx: commands.Context):
        """Claim $300–600 every 24h."""
        if not await self._cooldown(ctx, "daily", 86400):
            return
        reward = random.randint(300, 600)
        balance = await self.db.add_money(ctx.author.id, reward)
        await ctx.send(embed=embed(f"Daily reward: **{money(reward)}**. Balance {money(balance)}.", color=OK))

    @commands.hybrid_command(name="fish")
    async def fish(self, ctx: commands.Context):
        """Go fishing (needs a Fishing Rod, every 10 min)."""
        if not await self.db.has_item(ctx.author.id, "fishing_rod"):
            await ctx.send(embed=embed("You need a **Fishing Rod** — get one in `/shop`.", color=DANGER), ephemeral=True)
            return
        if not await self._cooldown(ctx, "fish", 600):
            return
        name, value, _ = random.choices(FISH, weights=[f[2] for f in FISH])[0]
        if value:
            await self.db.add_money(ctx.author.id, value)
        await ctx.send(embed=embed(f"🎣 You caught **{name}**" + (f" worth **{money(value)}**." if value else "."), color=OK))

    @commands.hybrid_command(name="mine")
    async def mine(self, ctx: commands.Context):
        """Go mining (needs a Pickaxe, every 10 min)."""
        if not await self.db.has_item(ctx.author.id, "pickaxe"):
            await ctx.send(embed=embed("You need a **Pickaxe** — get one in `/shop`.", color=DANGER), ephemeral=True)
            return
        if not await self._cooldown(ctx, "mine", 600):
            return
        name, value, _ = random.choices(ORES, weights=[o[2] for o in ORES])[0]
        await self.db.add_money(ctx.author.id, value)
        await ctx.send(embed=embed(f"⛏ You mined **{name}** worth **{money(value)}**.", color=OK))

    @commands.hybrid_command(name="pay", aliases=["transfer", "give"])
    @app_commands.describe(member="Who gets the money", amount="How much")
    async def pay(self, ctx: commands.Context, member: discord.User, amount: commands.Range[int, 1, 10_000_000]):
        """Send money to someone."""
        if member.id == ctx.author.id or member.bot:
            await ctx.send(embed=embed("Pick another (human) user.", color=DANGER), ephemeral=True)
            return
        if not await self.db.take_money(ctx.author.id, amount, spent=False):
            await ctx.send(embed=embed(f"You only have {money(await self.db.balance(ctx.author.id))}.", color=DANGER),
                           ephemeral=True)
            return
        await self.db.add_money(member.id, amount, earned=False)
        await ctx.send(embed=embed(f"{ctx.author.mention} sent **{money(amount)}** to {member.mention}.", color=OK))

    @commands.hybrid_command(name="rob", aliases=["steal"])
    @commands.guild_only()
    async def rob(self, ctx: commands.Context, member: discord.Member):
        """Try to rob someone (45% chance, every 10 min)."""
        if member.id == ctx.author.id or member.bot:
            await ctx.send(embed=embed("Invalid target.", color=DANGER), ephemeral=True)
            return
        if await self.db.balance(member.id) < 200:
            await ctx.send(embed=embed(f"{member.display_name} isn't worth robbing.", color=WARN), ephemeral=True)
            return
        if not await self._cooldown(ctx, "rob", 600):
            return
        if await self.db.use_item(member.id, "shield"):
            fine = await self.db.take_up_to(ctx.author.id, random.randint(100, 300))
            await ctx.send(embed=embed(f"🛡 {member.mention}'s **Shield** blocked you. You paid **{money(fine)}**.",
                                       color=DANGER))
            return
        if random.random() < 0.45:
            target = int((await self.db.balance(member.id)) * random.uniform(0.10, 0.25))
            stolen = await self.db.take_up_to(member.id, min(target, 2000))
            await self.db.add_money(ctx.author.id, stolen)
            await ctx.send(embed=embed(f"You stole **{money(stolen)}** from {member.mention}.", color=OK))
        else:
            fine = await self.db.take_up_to(ctx.author.id, random.randint(100, 300))
            await ctx.send(embed=embed(f"Caught! You paid a **{money(fine)}** fine.", color=DANGER))

    @commands.hybrid_command(name="richest", aliases=["ranking", "rich"])
    async def richest(self, ctx: commands.Context):
        """Top 10 wealthiest users."""
        rows = await self.db.top_balances(10)
        lines = []
        for i, r in enumerate(rows, 1):
            user = self.bot.get_user(r["user_id"])
            name = user.display_name if user else f"User {str(r['user_id'])[:6]}"
            lines.append(f"`{i:>2}.` **{name}** — {money(r['balance'])}")
        await ctx.send(embed=embed("\n".join(lines) or "Nobody has money yet.", title="Richest users"))

    @commands.hybrid_command(name="shop", aliases=["store"])
    async def shop(self, ctx: commands.Context):
        """Browse and buy items."""
        e = embed("Pick an item below, or use `/buy <item>`.", title="Shop")
        for key, (name, price, desc, _) in SHOP.items():
            e.add_field(name=f"{name} · {money(price)}", value=desc, inline=False)
        await ctx.send(embed=e, view=ShopView(self, ctx.author.id))

    @commands.hybrid_command(name="buy")
    @app_commands.describe(item="Item name")
    @app_commands.choices(item=[app_commands.Choice(name=v[0], value=k) for k, v in SHOP.items()])
    async def buy_cmd(self, ctx: commands.Context, *, item: str):
        """Buy an item from the shop."""
        key = _item_key(item)
        if not key:
            await ctx.send(embed=embed("Unknown item. See `/shop`.", color=DANGER), ephemeral=True)
            return
        text, color = await self.buy(ctx.author.id, key)
        await ctx.send(embed=embed(text, color=color))

    @commands.hybrid_command(name="inventory", aliases=["inv", "items"])
    async def inventory(self, ctx: commands.Context, member: Optional[discord.User] = None):
        """See owned items."""
        user = member or ctx.author
        inv = await self.db.inventory(user.id)
        text = "\n".join(f"**{SHOP[k][0]}** ×{q} — {SHOP[k][2]}" for k, q in inv.items() if k in SHOP)
        await ctx.send(embed=embed(text or "Empty. Visit `/shop`.", title=f"{user.display_name}'s items"))

    @commands.hybrid_command(name="profile")
    async def profile(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        """Wallet, level and items at a glance."""
        user = member or ctx.author
        row = await self.db.ensure_user(user.id)
        e = embed(color=WHITE)
        e.set_author(name=user.display_name, icon_url=user.display_avatar.url)
        e.set_thumbnail(url=user.display_avatar.url)
        e.add_field(name="Balance", value=money(row["balance"]))
        e.add_field(name="Earned", value=money(row["total_earned"]))
        if ctx.guild:
            lv = await self.db.level_row(ctx.guild.id, user.id)
            e.add_field(name="Level", value=f"{lv['level']} · {lv['xp']:,} XP")
        inv = await self.db.inventory(user.id)
        if inv:
            e.add_field(name="Items", value=", ".join(SHOP[k][0] for k in inv if k in SHOP), inline=False)
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(Economy(bot))
