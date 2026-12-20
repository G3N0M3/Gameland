"""Slot machine engine: weighted reels, payouts, and deterministic RNG support."""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Symbol:
    """Single slot reel symbol using fixed-width ASCII display."""

    code: str
    name: str
    display: str
    color: str
    weight: int
    payout_3x: int


SYMBOLS: tuple[Symbol, ...] = (
    Symbol(code="777", name="Lucky 7s", display=" 777 ", color="bold bright_red", weight=3, payout_3x=100),
    Symbol(code="BAR", name="Gold Bar", display=" BAR ", color="bold bright_yellow", weight=5, payout_3x=40),
    Symbol(code="GEM", name="Diamond", display=" GEM ", color="bold bright_cyan", weight=9, payout_3x=25),
    Symbol(code="BEL", name="Bell", display=" BEL ", color="bold yellow", weight=14, payout_3x=15),
    Symbol(code="GRP", name="Grape", display=" GRP ", color="bold magenta", weight=20, payout_3x=10),
    Symbol(code="LMN", name="Lemon", display=" LMN ", color="bright_yellow", weight=29, payout_3x=7),
    Symbol(code="CHR", name="Cherry", display=" CHR ", color="bold red", weight=20, payout_3x=6),
)

SYMBOL_BY_CODE: dict[str, Symbol] = {sym.code: sym for sym in SYMBOLS}


@dataclass(frozen=True)
class SpinResult:
    """Outcome of a single 3-reel spin."""

    reels: tuple[Symbol, Symbol, Symbol]
    bet: int
    payout: int
    multiplier: int
    label: str
    is_jackpot: bool


class SlotMachine:
    """Classic 3-reel weighted slot machine (~94.2% theoretical RTP)."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._weights = [sym.weight for sym in SYMBOLS]

    def random_symbol(self) -> Symbol:
        return self._rng.choices(SYMBOLS, weights=self._weights, k=1)[0]

    def evaluate_reels(
        self,
        reels: tuple[Symbol, Symbol, Symbol],
        bet: int,
    ) -> SpinResult:
        """Compute payout and label for a 3-symbol outcome."""
        if bet <= 0:
            raise ValueError("Bet must be positive.")

        s1, s2, s3 = reels
        if s1 == s2 == s3:
            mult = s1.payout_3x
            is_jackpot = s1.code == "777"
            label = (
                f"JACKPOT! Triple {s1.name} ({mult}x)!"
                if is_jackpot
                else f"Triple {s1.name}! ({mult}x)"
            )
            return SpinResult(
                reels=reels,
                bet=bet,
                payout=bet * mult,
                multiplier=mult,
                label=label,
                is_jackpot=is_jackpot,
            )

        cherries = sum(1 for s in reels if s.code == "CHR")
        if cherries == 2:
            return SpinResult(
                reels=reels,
                bet=bet,
                payout=bet * 2,
                multiplier=2,
                label="Double Cherries! (2x)",
                is_jackpot=False,
            )
        if cherries == 1:
            return SpinResult(
                reels=reels,
                bet=bet,
                payout=bet,
                multiplier=1,
                label="Single Cherry - Money Back (1x)",
                is_jackpot=False,
            )

        return SpinResult(
            reels=reels,
            bet=bet,
            payout=0,
            multiplier=0,
            label="No match - Better luck next spin!",
            is_jackpot=False,
        )

    def spin(self, bet: int) -> SpinResult:
        """Spin all 3 reels and evaluate the payout."""
        if bet <= 0:
            raise ValueError("Bet must be positive.")
        reels = (self.random_symbol(), self.random_symbol(), self.random_symbol())
        return self.evaluate_reels(reels, bet)

    def jackpot_spin(self, bet: int) -> SpinResult:
        """Force the best possible roll (Triple Lucky 7s, 100x jackpot)."""
        if bet <= 0:
            raise ValueError("Bet must be positive.")
        seven = SYMBOL_BY_CODE["777"]
        return self.evaluate_reels((seven, seven, seven), bet)

    @staticmethod
    def paytable_rows() -> list[tuple[str, str]]:
        """Return formatted paytable rows for display."""
        rows: list[tuple[str, str]] = []
        for sym in SYMBOLS:
            rows.append((f"{sym.code} {sym.code} {sym.code}", f"{sym.payout_3x}x"))
        rows.append(("Any 2 CHR", "2x"))
        rows.append(("Any 1 CHR", "1x"))
        return rows
