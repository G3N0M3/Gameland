"""Tests for Blackjack engine rules, scoring, splits, doubles, and insurance."""

from __future__ import annotations

import random

from gameland.core.cards import Card, Rank, Suit
from gameland.games.blackjack.engine import BlackjackEngine, BlackjackHand, RoundPhase


def _c(rank: Rank, suit: Suit = Suit.SPADES) -> Card:
    return Card(rank, suit)


def _stack_shoe(eng: BlackjackEngine, top_cards_in_draw_order: list[Card]) -> None:
    """Place specific cards at the top of the 6-deck shoe without triggering reshuffle."""
    filler = [_c(Rank.TWO)] * 100
    eng.shoe._cards = filler + list(reversed(top_cards_in_draw_order))


def test_soft_and_hard_ace_scoring():
    soft_18 = BlackjackHand(cards=[_c(Rank.ACE), _c(Rank.SEVEN)], bet=10)
    assert soft_18.best_total == 18
    assert soft_18.is_soft

    hard_15 = BlackjackHand(cards=[_c(Rank.ACE), _c(Rank.SEVEN), _c(Rank.SEVEN)], bet=10)
    assert hard_15.best_total == 15
    assert not hard_15.is_soft

    multi_ace = BlackjackHand(cards=[_c(Rank.ACE), _c(Rank.ACE), _c(Rank.NINE)], bet=10)
    assert multi_ace.best_total == 21
    assert multi_ace.is_soft


def test_natural_blackjack_pays_3_to_2_and_push():
    eng = BlackjackEngine(rng=random.Random(1))
    _stack_shoe(eng, [_c(Rank.ACE), _c(Rank.KING), _c(Rank.TEN), _c(Rank.NINE)])
    eng.start_round(20)
    assert eng.phase == RoundPhase.SETTLED
    assert eng.settlement is not None
    assert eng.settlement.hands[0].outcome == "blackjack"
    assert eng.settlement.total_returned == 50  # 20 + 30 (3:2)

    # Both have natural Blackjack -> Push (dealer up TEN, hole ACE = 21)
    _stack_shoe(eng, [_c(Rank.ACE), _c(Rank.KING), _c(Rank.TEN), _c(Rank.ACE)])
    eng.start_round(20)
    assert eng.phase == RoundPhase.SETTLED
    assert eng.settlement is not None
    assert eng.settlement.hands[0].outcome == "push"
    assert eng.settlement.total_returned == 20


def test_insurance_win_and_loss():
    eng = BlackjackEngine(rng=random.Random(2))
    # Dealer upcard Ace, hole Ten -> Dealer BJ!
    _stack_shoe(eng, [_c(Rank.TEN), _c(Rank.NINE), _c(Rank.ACE), _c(Rank.TEN)])
    eng.start_round(20)
    assert eng.phase == RoundPhase.INSURANCE
    eng.take_insurance(10)
    assert eng.phase == RoundPhase.SETTLED
    assert eng.settlement is not None
    assert eng.settlement.insurance_returned == 30  # 2:1 + stake
    assert eng.settlement.hands[0].outcome == "loss"
    assert eng.settlement.total_returned == 30


def test_double_down_and_s17_dealer():
    eng = BlackjackEngine(rng=random.Random(3))
    _stack_shoe(
        eng,
        [
            _c(Rank.FIVE),   # player 1
            _c(Rank.SIX),    # player 2 -> 11
            _c(Rank.TEN),    # dealer up
            _c(Rank.SEVEN),  # dealer hole -> 17 (must stand on S17)
            _c(Rank.TEN),    # player double draw -> 21
        ],
    )
    eng.start_round(25)
    assert eng.phase == RoundPhase.PLAYER_TURN
    eng.double_down()
    assert eng.phase == RoundPhase.SETTLED
    assert eng.dealer_hand.best_total == 17
    assert eng.settlement is not None
    assert eng.settlement.total_wagered == 50
    assert eng.settlement.total_returned == 100


def test_split_21_pays_even_money_not_3_to_2():
    eng = BlackjackEngine(rng=random.Random(4))
    _stack_shoe(
        eng,
        [
            _c(Rank.TEN, Suit.SPADES),  # player 1
            _c(Rank.TEN, Suit.HEARTS),  # player 2
            _c(Rank.FIVE),              # dealer up
            _c(Rank.SEVEN),             # dealer hole -> 12
            _c(Rank.ACE),               # hand 1 draw -> 21 (split 21, auto-done)
            _c(Rank.FIVE),              # hand 2 draw -> 15
            _c(Rank.SEVEN),             # dealer draw -> 19
        ],
    )
    eng.start_round(20)
    assert eng.can_split_active
    eng.split()
    assert len(eng.player_hands) == 2
    assert eng.active_hand_idx == 1  # hand 1 auto-advanced at 21
    eng.stand()
    assert eng.phase == RoundPhase.SETTLED
    assert eng.settlement is not None
    # Hand 1 (21 vs 19) wins 1:1 (40), Hand 2 (15 vs 19) loses (0)
    assert eng.settlement.hands[0].outcome == "win"
    assert eng.settlement.hands[0].returned == 40
    assert eng.settlement.hands[1].outcome == "loss"
    assert eng.settlement.total_returned == 40
