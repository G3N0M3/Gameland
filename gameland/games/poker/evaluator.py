"""Exact 5-to-7-card Texas Hold'em poker hand evaluator."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import IntEnum
from itertools import combinations
from typing import Sequence

from gameland.core.cards import Card, Rank


class HandCategory(IntEnum):
    """Standard poker hand categories ordered weakest to strongest."""

    HIGH_CARD = 0
    ONE_PAIR = 1
    TWO_PAIR = 2
    THREE_OF_A_KIND = 3
    STRAIGHT = 4
    FLUSH = 5
    FULL_HOUSE = 6
    FOUR_OF_A_KIND = 7
    STRAIGHT_FLUSH = 8
    ROYAL_FLUSH = 9


@dataclass(frozen=True, order=True)
class HandRank:
    """Comparable poker hand rank with human-readable description."""

    category: HandCategory
    tiebreakers: tuple[int, ...]
    description: str = field(compare=False)


def _rank_word(value: int, plural: bool = False) -> str:
    word = Rank(value).word
    if not plural:
        return word
    return "Sixes" if word == "Six" else f"{word}s"


def _straight_high(ranks_desc: list[int]) -> int | None:
    unique = sorted(set(ranks_desc), reverse=True)
    if len(unique) != 5:
        return None
    if unique[0] - unique[4] == 4:
        return unique[0]
    # Wheel straight: A-5-4-3-2
    if unique == [14, 5, 4, 3, 2]:
        return 5
    return None


def _evaluate_five(cards: Sequence[Card]) -> HandRank:
    ranks = sorted((int(c.rank) for c in cards), reverse=True)
    suits = [c.suit for c in cards]
    is_flush = len(set(suits)) == 1
    straight_top = _straight_high(ranks)

    if is_flush and straight_top is not None:
        if straight_top == 14:
            return HandRank(HandCategory.ROYAL_FLUSH, (14,), "Royal Flush")
        return HandRank(
            HandCategory.STRAIGHT_FLUSH,
            (straight_top,),
            f"Straight Flush ({_rank_word(straight_top)}-high)",
        )

    counts = Counter(ranks)
    # Sort groups by (count desc, rank desc)
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    freq_pattern = tuple(g[1] for g in groups)
    group_ranks = tuple(g[0] for g in groups)

    if freq_pattern == (4, 1):
        quad, kicker = group_ranks
        return HandRank(
            HandCategory.FOUR_OF_A_KIND,
            (quad, kicker),
            f"Four of a Kind, {_rank_word(quad, plural=True)}",
        )

    if freq_pattern == (3, 2):
        trips, pair = group_ranks
        return HandRank(
            HandCategory.FULL_HOUSE,
            (trips, pair),
            f"Full House, {_rank_word(trips, plural=True)} full of {_rank_word(pair, plural=True)}",
        )

    if is_flush:
        return HandRank(
            HandCategory.FLUSH,
            tuple(ranks),
            f"Flush ({_rank_word(ranks[0])}-high)",
        )

    if straight_top is not None:
        return HandRank(
            HandCategory.STRAIGHT,
            (straight_top,),
            f"Straight ({_rank_word(straight_top)}-high)",
        )

    if freq_pattern == (3, 1, 1):
        trips, k1, k2 = group_ranks
        return HandRank(
            HandCategory.THREE_OF_A_KIND,
            (trips, k1, k2),
            f"Three of a Kind, {_rank_word(trips, plural=True)}",
        )

    if freq_pattern == (2, 2, 1):
        hi_pair, lo_pair, kicker = group_ranks
        return HandRank(
            HandCategory.TWO_PAIR,
            (hi_pair, lo_pair, kicker),
            f"Two Pair, {_rank_word(hi_pair, plural=True)} & {_rank_word(lo_pair, plural=True)}",
        )

    if freq_pattern == (2, 1, 1, 1):
        pair, k1, k2, k3 = group_ranks
        return HandRank(
            HandCategory.ONE_PAIR,
            (pair, k1, k2, k3),
            f"Pair of {_rank_word(pair, plural=True)}",
        )

    return HandRank(
        HandCategory.HIGH_CARD,
        tuple(ranks),
        f"High Card, {_rank_word(ranks[0])}",
    )


def evaluate_hand(cards: Sequence[Card]) -> HandRank:
    """Evaluate the best 5-card poker hand out of 5 to 7 cards."""
    if not (5 <= len(cards) <= 7):
        raise ValueError(f"Expected 5 to 7 cards, got {len(cards)}.")
    if len(cards) == 5:
        return _evaluate_five(cards)
    return max(_evaluate_five(combo) for combo in combinations(cards, 5))
