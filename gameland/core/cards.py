"""Playing card primitives, decks, shoes, and compact ASCII card rendering."""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Sequence

from rich.text import Text


class Suit(Enum):
    """Standard four card suits using single-width Unicode symbols."""

    SPADES = "♠"
    HEARTS = "♥"
    DIAMONDS = "♦"
    CLUBS = "♣"

    @property
    def is_red(self) -> bool:
        return self in (Suit.HEARTS, Suit.DIAMONDS)


class Rank(IntEnum):
    """Standard playing card ranks from Two (2) through Ace (14)."""

    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5
    SIX = 6
    SEVEN = 7
    EIGHT = 8
    NINE = 9
    TEN = 10
    JACK = 11
    QUEEN = 12
    KING = 13
    ACE = 14

    @property
    def short(self) -> str:
        if self <= Rank.TEN:
            return str(int(self))
        return {
            Rank.JACK: "J",
            Rank.QUEEN: "Q",
            Rank.KING: "K",
            Rank.ACE: "A",
        }[self]

    @property
    def word(self) -> str:
        names = {
            Rank.TWO: "Two",
            Rank.THREE: "Three",
            Rank.FOUR: "Four",
            Rank.FIVE: "Five",
            Rank.SIX: "Six",
            Rank.SEVEN: "Seven",
            Rank.EIGHT: "Eight",
            Rank.NINE: "Nine",
            Rank.TEN: "Ten",
            Rank.JACK: "Jack",
            Rank.QUEEN: "Queen",
            Rank.KING: "King",
            Rank.ACE: "Ace",
        }
        return names[self]


@dataclass(frozen=True, order=True)
class Card:
    """Immutable playing card."""

    rank: Rank
    suit: Suit

    @property
    def label(self) -> str:
        return f"{self.rank.short}{self.suit.value}"

    @property
    def is_red(self) -> bool:
        return self.suit.is_red

    def __str__(self) -> str:
        return self.label


class Deck:
    """Standard 52-card deck."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._cards: list[Card] = []
        self.reset()

    def reset(self) -> None:
        self._cards = [Card(rank=r, suit=s) for s in Suit for r in Rank]
        self._rng.shuffle(self._cards)

    @property
    def remaining(self) -> int:
        return len(self._cards)

    def draw(self) -> Card:
        if not self._cards:
            raise IndexError("Cannot draw from an empty deck.")
        return self._cards.pop()


class Shoe:
    """Multi-deck shoe with automatic penetration-based reshuffle."""

    def __init__(
        self,
        num_decks: int = 6,
        reshuffle_threshold: float = 0.25,
        rng: random.Random | None = None,
    ) -> None:
        if num_decks < 1:
            raise ValueError("num_decks must be at least 1.")
        if not (0.0 < reshuffle_threshold < 1.0):
            raise ValueError("reshuffle_threshold must be between 0 and 1.")
        self.num_decks = num_decks
        self.reshuffle_threshold = reshuffle_threshold
        self._rng = rng or random.Random()
        self._cards: list[Card] = []
        self.reshuffle()

    @property
    def total_cards(self) -> int:
        return self.num_decks * 52

    @property
    def remaining(self) -> int:
        return len(self._cards)

    @property
    def needs_reshuffle(self) -> bool:
        return self.remaining <= int(self.total_cards * self.reshuffle_threshold)

    def reshuffle(self) -> None:
        self._cards = [
            Card(rank=r, suit=s)
            for _ in range(self.num_decks)
            for s in Suit
            for r in Rank
        ]
        self._rng.shuffle(self._cards)

    def draw(self) -> Card:
        if not self._cards:
            self.reshuffle()
        return self._cards.pop()


def render_cards(cards: Sequence[Card | None], compact: bool = False) -> Text:
    """Render cards side-by-side in Rich Text guaranteed to stay within <= 71 columns.

    Standard mode uses 5-line x 7-char ASCII cards (fits up to 9 cards in 71 cols).
    Compact mode uses 3-line x 6-char mini cards (fits up to 10 cards in 69 cols),
    falling back to single-line chips when > 10 cards are passed.
    """
    if not cards:
        return Text("(none)", style="dim")

    if len(cards) > 10:
        out = Text()
        for idx, card in enumerate(cards):
            if idx:
                out.append(" ")
            if card is None:
                out.append("[??]", style="bold cyan")
            else:
                style = "bold red" if card.is_red else "bold white"
                out.append(f"[{card.label}]", style=style)
        return out

    use_compact = compact or len(cards) > 8
    if use_compact:
        rows: list[list[tuple[str, str]]] = [[], [], []]
        for card in cards:
            if card is None:
                st = "bold cyan"
                rows[0].append(("┌────┐", st))
                rows[1].append(("│####│", st))
                rows[2].append(("└────┘", st))
            else:
                st = "bold red" if card.is_red else "bold white"
                label = card.label.center(4)
                rows[0].append(("┌────┐", st))
                rows[1].append((f"│{label}│", st))
                rows[2].append(("└────┘", st))
        return _join_card_rows(rows)

    rows = [[], [], [], [], []]
    for card in cards:
        if card is None:
            st = "bold cyan"
            rows[0].append(("┌─────┐", st))
            rows[1].append(("│░░░░░│", st))
            rows[2].append(("│░G░L░│", st))
            rows[3].append(("│░░░░░│", st))
            rows[4].append(("└─────┘", st))
        else:
            st = "bold red" if card.is_red else "bold white"
            rk = card.rank.short
            top = f"{rk:<2}"
            bot = f"{rk:>2}"
            rows[0].append(("┌─────┐", st))
            rows[1].append((f"│{top}   │", st))
            rows[2].append((f"│  {card.suit.value}  │", st))
            rows[3].append((f"│   {bot}│", st))
            rows[4].append(("└─────┘", st))
    return _join_card_rows(rows)


def _join_card_rows(rows: list[list[tuple[str, str]]]) -> Text:
    text = Text()
    for r_idx, segments in enumerate(rows):
        if r_idx > 0:
            text.append("\n")
        for c_idx, (chunk, style) in enumerate(segments):
            if c_idx > 0:
                text.append(" ")
            text.append(chunk, style=style)
    return text
