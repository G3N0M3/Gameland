"""AI bot personalities and decision logic for Texas Hold'em."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from gameland.core.cards import Card
from gameland.games.poker.evaluator import HandCategory, evaluate_hand

if TYPE_CHECKING:
    from gameland.games.poker.engine import PokerPlayer, PokerTable, Street


@dataclass(frozen=True)
class BotPersonality:
    """Behavioral parameters for a poker AI opponent."""

    name: str
    style: str
    vpip: float        # Loosely how wide they enter pots (0.20..0.65)
    aggression: float  # Tendency to bet/raise vs call (0.20..0.85)
    bluff_freq: float  # Frequency of semi-bluffs/bluffs (0.03..0.28)


BOT_PERSONALITIES: tuple[BotPersonality, ...] = (
    BotPersonality(name="Viper", style="TAG", vpip=0.30, aggression=0.72, bluff_freq=0.14),
    BotPersonality(name="Maverick", style="LAG", vpip=0.52, aggression=0.82, bluff_freq=0.25),
    BotPersonality(name="Boulder", style="Rock", vpip=0.22, aggression=0.35, bluff_freq=0.04),
    BotPersonality(name="Echo", style="Caller", vpip=0.58, aggression=0.24, bluff_freq=0.05),
    BotPersonality(name="Nova", style="Balanced", vpip=0.38, aggression=0.58, bluff_freq=0.12),
)


def preflop_strength(hole: tuple[Card, Card] | list[Card]) -> float:
    """Normalized [0.0, 1.0] pre-flop Chen-style hand strength."""
    c1, c2 = hole[0], hole[1]
    r1, r2 = sorted((int(c1.rank), int(c2.rank)), reverse=True)
    suited = c1.suit == c2.suit
    gap = r1 - r2

    def base_score(rank_val: int) -> float:
        if rank_val == 14:
            return 10.0
        if rank_val == 13:
            return 8.0
        if rank_val == 12:
            return 7.0
        if rank_val == 11:
            return 6.0
        return rank_val / 2.0

    score = base_score(r1)
    if r1 == r2:
        score = max(5.0, score * 2.0)
    else:
        if suited:
            score += 2.0
        if gap == 1:
            score += 1.0
        elif gap == 2:
            score -= 1.0
        elif gap == 3:
            score -= 2.0
        elif gap == 4:
            score -= 4.0
        elif gap >= 5:
            score -= 5.0
        if r1 < 12 and gap <= 1:
            score += 1.0

    # Clamp roughly from [-1..20] -> [0.05..1.0]
    return max(0.05, min(1.0, (score + 1.0) / 21.0))


def _draw_bonus(hole: list[Card], board: list[Card]) -> float:
    """Estimate draw equity bonus on flop/turn."""
    if len(board) not in (3, 4):
        return 0.0
    cards = hole + board
    suit_counts = Counter(c.suit for c in cards)
    bonus = 0.0
    if max(suit_counts.values()) == 4:
        bonus += 0.16

    ranks = sorted({int(c.rank) for c in cards})
    if 14 in ranks:
        ranks = [1] + ranks
    # Check 4 cards within a 5-rank window (OESD or gutshot)
    for i in range(len(ranks)):
        window = [r for r in ranks if ranks[i] <= r <= ranks[i] + 4]
        if len(window) >= 4:
            is_oesd = (window[-1] - window[0] == 3) and window[0] > 1 and window[-1] < 14
            bonus += 0.14 if is_oesd else 0.07
            break
    return bonus


def postflop_strength(hole: list[Card], board: list[Card]) -> float:
    """Normalized [0.0, 1.0] post-flop made-hand + draw strength."""
    rank = evaluate_hand(hole + board)
    cat_base = {
        HandCategory.HIGH_CARD: 0.16,
        HandCategory.ONE_PAIR: 0.42,
        HandCategory.TWO_PAIR: 0.65,
        HandCategory.THREE_OF_A_KIND: 0.76,
        HandCategory.STRAIGHT: 0.83,
        HandCategory.FLUSH: 0.88,
        HandCategory.FULL_HOUSE: 0.94,
        HandCategory.FOUR_OF_A_KIND: 0.98,
        HandCategory.STRAIGHT_FLUSH: 0.995,
        HandCategory.ROYAL_FLUSH: 1.0,
    }[rank.category]
    # Nudge within category using top tiebreaker
    kicker_nudge = (rank.tiebreakers[0] - 2) / 12.0 * 0.08 if rank.tiebreakers else 0.0
    draw = _draw_bonus(hole, board)
    return max(0.05, min(1.0, cat_base + kicker_nudge + draw))


def choose_bot_action(
    player: PokerPlayer,
    table: PokerTable,
    rng: random.Random | None = None,
) -> tuple[str, int]:
    """Return a strictly legal (action, amount) decision for an AI bot.

    Actions returned are one of: 'fold', 'check', 'call', 'bet', 'raise', 'all_in'.
    For 'bet' and 'raise', amount is the total bet size for the current street
    (or increment depending on PokerTable.apply_action — here we pass total street bet).
    """
    r = rng or random.Random()
    personality = player.personality or BOT_PERSONALITIES[4]
    to_call = max(0, table.current_bet - player.current_bet)
    pot = max(1, table.total_pot)
    pot_odds = to_call / (pot + to_call) if to_call > 0 else 0.0

    if len(table.community_cards) < 3:
        strength = preflop_strength(player.hole_cards)
        # Adjust threshold by VPIP
        play_bias = (personality.vpip - 0.35) * 0.35
    else:
        strength = postflop_strength(player.hole_cards, table.community_cards)
        play_bias = (personality.vpip - 0.35) * 0.15

    effective_strength = strength + play_bias + r.uniform(-0.07, 0.07)
    can_raise = player.stack > to_call and table.can_player_raise(player)

    # Facing no bet: check or bet
    if to_call == 0:
        should_bet = (
            effective_strength >= (0.62 - personality.aggression * 0.18)
            or r.random() < personality.bluff_freq
        )
        if should_bet and can_raise:
            target = _choose_bet_size(player, table, effective_strength, r)
            if target >= player.current_bet + player.stack:
                return ("all_in", player.current_bet + player.stack)
            action = "bet" if table.current_bet == 0 else "raise"
            return (action, target)
        return ("check", 0)

    # Facing a bet
    # Short-stack / pot-committed check
    call_threshold = max(0.22, pot_odds + 0.14 - (personality.vpip - 0.35) * 0.25)

    # Strong hand -> raise or call
    if effective_strength >= (0.74 - personality.aggression * 0.14) and can_raise:
        if r.random() < (0.55 + personality.aggression * 0.35):
            target = _choose_bet_size(player, table, effective_strength, r)
            if target >= player.current_bet + player.stack:
                return ("all_in", player.current_bet + player.stack)
            return ("raise", target)
        if to_call >= player.stack:
            return ("all_in", player.current_bet + player.stack)
        return ("call", min(to_call, player.stack))

    # Semi-bluff raise occasionally
    if can_raise and r.random() < (personality.bluff_freq * 0.55) and to_call <= table.big_blind * 4:
        target = _choose_bet_size(player, table, 0.72, r)
        if target < player.current_bet + player.stack:
            return ("raise", target)

    # Call if price is reasonable
    if effective_strength >= call_threshold:
        if to_call >= player.stack:
            return ("all_in", player.current_bet + player.stack)
        return ("call", to_call)

    return ("fold", 0)


def _choose_bet_size(
    player: PokerPlayer,
    table: PokerTable,
    strength: float,
    rng: random.Random,
) -> int:
    """Compute a legal total street bet size for bet/raise."""
    min_total = table.min_total_bet_for(player)
    max_total = player.current_bet + player.stack
    if min_total >= max_total:
        return max_total

    pot = max(table.big_blind * 2, table.total_pot)
    frac = 0.5 if strength < 0.75 else rng.choice((0.66, 0.75, 1.0))
    desired = table.current_bet + max(table.big_blind, int(pot * frac))
    # Round to nearest 5 for cleaner terminal numbers when blinds >= 5
    if table.big_blind >= 5:
        desired = max(min_total, (desired // 5) * 5)
    return max(min_total, min(max_total, desired))
