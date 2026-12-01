"""Casino: coinflip, slots, roulette and button-based blackjack. Bets are taken atomically up front."""

from __future__ import annotations

import random
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.utils import DANGER, OK, WARN, embed, money

MIN_BET = 10
MAX_BET = 250_000
RED = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
SLOT_SYMBOLS = ["🍒", "🍋", "🍊", "🍇", "💎", "7️⃣", "⭐"]
SLOT_WEIGHTS = [30, 25, 20, 15, 6, 3, 1]
SLOT_TRIPLE = {"⭐": 100, "7️⃣": 50, "💎": 25}

Bet = commands.Range[int, MIN_BET, MAX_BET]


def hand_value(hand: list[str]) -> int:
    value, aces = 0, 0
    for card in hand:
        if card in ("J", "Q", "K"):
            value += 10
        elif card == "A":
            value, aces = value + 11, aces + 1
        else:
            value += int(card)
    while value > 21 and aces:
        value, aces = value - 10, aces - 1
    return value


class Casino(commands.Cog):
    CATEGORY = "Casino"
    ROLE = "user"

    def __init__(self, bot):
        self.bot = bot
        self.active_blackjack: set[int] = set()

    async def _stake(self, ctx, amount: int) -> bool:
        if not await self.bot.db.take_money(ctx.author.id, amount):
            bal = await self.bot.db.balance(ctx.author.id)
            await ctx.send(embed=embed(f"Not enough money — you have {money(bal)}.", color=DANGER), ephemeral=True)
            return False
        return True

    async def payout(self, user_id: int, bet: int, gross: int) -> tuple[int, str]:
        """Pay `gross` (stake included). Lucky Coin adds 10% of the profit."""
        bonus = ""
        profit = gross - bet
        if profit > 0 and await self.bot.db.has_item(user_id, "lucky_coin"):
            extra = max(1, profit // 10)
            gross += extra
            bonus = f" (+{money(extra)} lucky coin)"
        await self.bot.db.add_money(user_id, gross, earned=False)
        if profit > 0:
            await self.bot.db.execute("UPDATE users SET total_earned = total_earned + ? WHERE user_id = ?",
                                      gross - bet, user_id)
        return gross, bonus

    @commands.hybrid_command(name="coinflip", aliases=["cf", "flip"])
    @app_commands.describe(bet="Amount to bet", side="heads or tails")
    async def coinflip(self, ctx: commands.Context, bet: Bet, side: Literal["heads", "tails"] = "heads"):
        """Double or nothing on a coin flip."""
        if not await self._stake(ctx, bet):
            return
        result = random.choice(["heads", "tails"])
        if result == side:
            gross, bonus = await self.payout(ctx.author.id, bet, bet * 2)
            e = embed(f"🪙 **{result}** — you won **{money(gross - bet)}**{bonus}.", color=OK)
        else:
            e = embed(f"🪙 **{result}** — you lost **{money(bet)}**.", color=DANGER)
        await ctx.send(embed=e)

    @commands.hybrid_command(name="slots", aliases=["slot"])
    async def slots(self, ctx: commands.Context, bet: Bet):
        """Spin the slot machine."""
        if not await self._stake(ctx, bet):
            return
        reel = random.choices(SLOT_SYMBOLS, weights=SLOT_WEIGHTS, k=3)
        line = " │ ".join(reel)
        if reel[0] == reel[1] == reel[2]:
            mult = SLOT_TRIPLE.get(reel[0], 10)
            gross, bonus = await self.payout(ctx.author.id, bet, bet * mult)
            e = embed(f"{line}\n\n**JACKPOT ×{mult}** — +{money(gross - bet)}{bonus}", color=OK)
        elif reel[0] == reel[1] or reel[1] == reel[2]:
            gross, bonus = await self.payout(ctx.author.id, bet, bet * 2)
            e = embed(f"{line}\n\n**Pair ×2** — +{money(gross - bet)}{bonus}", color=WARN)
        else:
            e = embed(f"{line}\n\nNo luck — -{money(bet)}", color=DANGER)
        e.title = "Slots"
        await ctx.send(embed=e)

    @commands.hybrid_command(name="roulette", aliases=["roul"])
    @app_commands.describe(bet="Amount", choice="red, black, green, odd, even or a number 0-36")
    async def roulette(self, ctx: commands.Context, bet: Bet, choice: str):
        """Bet on a colour, odd/even or a number."""
        choice = choice.lower().strip()
        if choice in ("red", "black", "odd", "even"):
            mult = 2
        elif choice in ("green", "0") or (choice.isdigit() and 0 <= int(choice) <= 36):
            mult = 36
        else:
            await ctx.send(embed=embed("Pick red, black, green, odd, even or a number 0–36.", color=DANGER),
                           ephemeral=True)
            return
        if not await self._stake(ctx, bet):
            return
        n = random.randint(0, 36)
        color = "green" if n == 0 else "red" if n in RED else "black"
        won = (choice == color or (choice == "green" and n == 0) or (choice.isdigit() and int(choice) == n)
               or (choice == "odd" and n and n % 2) or (choice == "even" and n and not n % 2))
        dot = {"green": "🟢", "red": "🔴", "black": "⚫"}[color]
        if won:
            gross, bonus = await self.payout(ctx.author.id, bet, bet * mult)
            e = embed(f"{dot} **{n}** — you won **{money(gross - bet)}**{bonus}.", color=OK)
        else:
            e = embed(f"{dot} **{n}** — you lost **{money(bet)}**.", color=DANGER)
        e.title = "Roulette"
        await ctx.send(embed=e)

    @commands.hybrid_command(name="blackjack", aliases=["bj", "21"])
    async def blackjack(self, ctx: commands.Context, bet: Bet):
        """Play blackjack against the dealer."""
        if ctx.author.id in self.active_blackjack:
            await ctx.send(embed=embed("Finish your current hand first.", color=WARN), ephemeral=True)
            return
        if not await self._stake(ctx, bet):
            return
        self.active_blackjack.add(ctx.author.id)
        view = BlackjackView(self, ctx.author.id, bet)
        if hand_value(view.player) == 21:
            await view.finish(None, ctx=ctx)
            return
        view.message = await ctx.send(embed=view.render(), view=view)


class BlackjackView(discord.ui.View):
    def __init__(self, cog: Casino, user_id: int, bet: int):
        super().__init__(timeout=90)
        self.cog, self.user_id, self.bet = cog, user_id, bet
        self.deck = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"] * 4
        random.shuffle(self.deck)
        self.player = [self.deck.pop(), self.deck.pop()]
        self.dealer = [self.deck.pop(), self.deck.pop()]
        self.message: discord.Message | None = None
        self.done = False

    def render(self, reveal: bool = False, result: str | None = None, color: int = 0x2B2D31) -> discord.Embed:
        e = embed(title="Blackjack", color=color)
        e.add_field(name="You", value=f"{' '.join(self.player)} = **{hand_value(self.player)}**", inline=False)
        dealer = f"{' '.join(self.dealer)} = **{hand_value(self.dealer)}**" if reveal else f"{self.dealer[0]} ??"
        e.add_field(name="Dealer", value=dealer, inline=False)
        if result:
            e.add_field(name="Result", value=result, inline=False)
        e.set_footer(text=f"Bet {money(self.bet)}")
        return e

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("This isn't your hand.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Hit", style=discord.ButtonStyle.primary)
    async def hit(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        self.player.append(self.deck.pop())
        if hand_value(self.player) >= 21:
            await self.finish(interaction)
        else:
            await interaction.response.edit_message(embed=self.render(), view=self)

    @discord.ui.button(label="Stand", style=discord.ButtonStyle.secondary)
    async def stand(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.finish(interaction)

    @discord.ui.button(label="Double", style=discord.ButtonStyle.success)
    async def double(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if len(self.player) != 2 or not await self.cog.bot.db.take_money(self.user_id, self.bet):
            await interaction.response.send_message("You can only double on your first two cards, with enough money.",
                                                    ephemeral=True)
            return
        self.bet *= 2
        self.player.append(self.deck.pop())
        await self.finish(interaction)

    async def finish(self, interaction: discord.Interaction | None, ctx: commands.Context | None = None) -> None:
        if self.done:
            return
        self.done = True
        self.stop()
        self.cog.active_blackjack.discard(self.user_id)
        p = hand_value(self.player)
        natural = p == 21 and len(self.player) == 2
        if p <= 21:
            while hand_value(self.dealer) < 17:
                self.dealer.append(self.deck.pop())
        d = hand_value(self.dealer)

        if p > 21:
            result, gross, color = f"Bust — -{money(self.bet)}", 0, DANGER
        elif natural and not (d == 21 and len(self.dealer) == 2):
            result, gross, color = "Blackjack! ×2.5", int(self.bet * 2.5), OK
        elif d > 21 or p > d:
            result, gross, color = "You win ×2", self.bet * 2, OK
        elif p == d:
            result, gross, color = "Push — bet returned", self.bet, WARN
        else:
            result, gross, color = f"Dealer wins — -{money(self.bet)}", 0, DANGER

        if gross:
            paid, bonus = await self.cog.payout(self.user_id, self.bet, gross)
            if paid > self.bet:
                result += f" · +{money(paid - self.bet)}{bonus}"
        e = self.render(reveal=True, result=result, color=color)
        if interaction:
            await interaction.response.edit_message(embed=e, view=None)
        elif ctx:
            await ctx.send(embed=e)

    async def on_timeout(self) -> None:
        if self.done:
            return
        # Idle hand: stand automatically so the bet is never lost to a timeout.
        self.done = True
        self.cog.active_blackjack.discard(self.user_id)
        p, d = hand_value(self.player), hand_value(self.dealer)
        while d < 17:
            self.dealer.append(self.deck.pop())
            d = hand_value(self.dealer)
        gross = self.bet * 2 if (d > 21 or p > d) else self.bet if p == d else 0
        if gross:
            await self.cog.payout(self.user_id, self.bet, gross)
        if self.message:
            try:
                await self.message.edit(embed=self.render(reveal=True, result="Timed out — auto stand"), view=None)
            except discord.HTTPException:
                pass


async def setup(bot):
    await bot.add_cog(Casino(bot))
