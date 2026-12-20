"""Tests for Texas Hold'em hand evaluator, side pots, blinds, and AI legality."""

from __future__ import annotations

import random

from gameland.core.cards import Card, Rank, Suit
from gameland.games.poker.ai import BOT_PERSONALITIES, choose_bot_action
from gameland.games.poker.engine import PokerPlayer, PokerTable, Street, compute_side_pots
from gameland.games.poker.evaluator import HandCategory, evaluate_hand


def _c(rank: Rank, suit: Suit) -> Card:
    return Card(rank, suit)


def test_evaluator_all_categories_and_wheel():
    royal = evaluate_hand([
        _c(Rank.ACE, Suit.SPADES), _c(Rank.KING, Suit.SPADES), _c(Rank.QUEEN, Suit.SPADES),
        _c(Rank.JACK, Suit.SPADES), _c(Rank.TEN, Suit.SPADES),
        _c(Rank.TWO, Suit.CLUBS), _c(Rank.THREE, Suit.HEARTS),
    ])
    assert royal.category == HandCategory.ROYAL_FLUSH

    sf = evaluate_hand([
        _c(Rank.NINE, Suit.HEARTS), _c(Rank.EIGHT, Suit.HEARTS), _c(Rank.SEVEN, Suit.HEARTS),
        _c(Rank.SIX, Suit.HEARTS), _c(Rank.FIVE, Suit.HEARTS),
    ])
    assert sf.category == HandCategory.STRAIGHT_FLUSH

    quads = evaluate_hand([
        _c(Rank.ACE, Suit.SPADES), _c(Rank.ACE, Suit.HEARTS), _c(Rank.ACE, Suit.DIAMONDS),
        _c(Rank.ACE, Suit.CLUBS), _c(Rank.KING, Suit.SPADES),
    ])
    assert quads.category == HandCategory.FOUR_OF_A_KIND

    fh = evaluate_hand([
        _c(Rank.KING, Suit.SPADES), _c(Rank.KING, Suit.HEARTS), _c(Rank.KING, Suit.CLUBS),
        _c(Rank.TEN, Suit.SPADES), _c(Rank.TEN, Suit.DIAMONDS),
    ])
    assert fh.category == HandCategory.FULL_HOUSE

    flush = evaluate_hand([
        _c(Rank.ACE, Suit.CLUBS), _c(Rank.JACK, Suit.CLUBS), _c(Rank.NINE, Suit.CLUBS),
        _c(Rank.FIVE, Suit.CLUBS), _c(Rank.TWO, Suit.CLUBS),
    ])
    assert flush.category == HandCategory.FLUSH

    wheel = evaluate_hand([
        _c(Rank.ACE, Suit.SPADES), _c(Rank.TWO, Suit.HEARTS), _c(Rank.THREE, Suit.CLUBS),
        _c(Rank.FOUR, Suit.DIAMONDS), _c(Rank.FIVE, Suit.SPADES),
        _c(Rank.KING, Suit.HEARTS), _c(Rank.QUEEN, Suit.CLUBS),
    ])
    assert wheel.category == HandCategory.STRAIGHT
    assert wheel.tiebreakers == (5,)

    six_high = evaluate_hand([
        _c(Rank.SIX, Suit.SPADES), _c(Rank.TWO, Suit.HEARTS), _c(Rank.THREE, Suit.CLUBS),
        _c(Rank.FOUR, Suit.DIAMONDS), _c(Rank.FIVE, Suit.SPADES),
    ])
    assert six_high > wheel

    trips = evaluate_hand([
        _c(Rank.QUEEN, Suit.SPADES), _c(Rank.QUEEN, Suit.HEARTS), _c(Rank.QUEEN, Suit.CLUBS),
        _c(Rank.NINE, Suit.DIAMONDS), _c(Rank.FOUR, Suit.SPADES),
    ])
    assert trips.category == HandCategory.THREE_OF_A_KIND

    two_pair = evaluate_hand([
        _c(Rank.JACK, Suit.SPADES), _c(Rank.JACK, Suit.HEARTS), _c(Rank.FOUR, Suit.CLUBS),
        _c(Rank.FOUR, Suit.DIAMONDS), _c(Rank.ACE, Suit.SPADES),
    ])
    assert two_pair.category == HandCategory.TWO_PAIR

    pair = evaluate_hand([
        _c(Rank.TEN, Suit.SPADES), _c(Rank.TEN, Suit.HEARTS), _c(Rank.ACE, Suit.CLUBS),
        _c(Rank.EIGHT, Suit.DIAMONDS), _c(Rank.THREE, Suit.SPADES),
    ])
    assert pair.category == HandCategory.ONE_PAIR

    hi = evaluate_hand([
        _c(Rank.ACE, Suit.SPADES), _c(Rank.JACK, Suit.HEARTS), _c(Rank.EIGHT, Suit.CLUBS),
        _c(Rank.FIVE, Suit.DIAMONDS), _c(Rank.TWO, Suit.SPADES),
    ])
    assert hi.category == HandCategory.HIGH_CARD
    assert royal > sf > quads > fh > flush > six_high > wheel > trips > two_pair > pair > hi


def test_side_pots_calculation():
    players = [
        PokerPlayer(seat=0, name="Short", stack=0, total_committed=100, all_in=True),
        PokerPlayer(seat=1, name="Mid", stack=0, total_committed=300, all_in=True),
        PokerPlayer(seat=2, name="Deep", stack=200, total_committed=500),
        PokerPlayer(seat=3, name="Folder", stack=450, total_committed=50, folded=True),
    ]
    pots = compute_side_pots(players)
    # 0-50: 4*50=200 (eligible 0,1,2) + 50-100: 3*50=150 (eligible 0,1,2) -> merged 350
    # 100-300: 2*200=400 (eligible 1,2)
    # 300-500: 1*200=200 (eligible 2)
    assert len(pots) == 3
    assert pots[0].amount == 350 and pots[0].eligible_seats == (0, 1, 2)
    assert pots[1].amount == 400 and pots[1].eligible_seats == (1, 2)
    assert pots[2].amount == 200 and pots[2].eligible_seats == (2,)


def test_heads_up_blind_and_fold_win():
    table = PokerTable.create_vs_bots(human_stack=500, num_bots=1, small_blind=5, big_blind=10, rng=random.Random(10))
    table.start_hand()
    assert table.dealer_idx == table.sb_idx
    assert table.actor_idx == table.sb_idx  # SB/BTN acts first preflop in heads-up
    table.apply_action("fold")
    assert table.is_hand_over
    assert table.players[table.bb_idx].stack == 505


def test_split_pot_with_odd_chip_and_chip_conservation():
    p0 = PokerPlayer(seat=0, name="BTN", stack=100)
    p1 = PokerPlayer(seat=1, name="SB", stack=100)
    p2 = PokerPlayer(seat=2, name="BB", stack=100)
    table = PokerTable([p0, p1, p2], small_blind=5, big_blind=10, rng=random.Random(99))
    table.start_hand()
    # Force an odd pot and exact tie on the board
    for p in table.players:
        p.folded = False
        p.all_in = True
        p.stack = 90
        p.total_committed = 10
        p.hole_cards = [_c(Rank.TWO, Suit.SPADES), _c(Rank.THREE, Suit.HEARTS)]
    # Add 1 extra chip from BB to create 31 chip pot between p0 and p1 (p2 folded)
    p2.folded = True
    p2.total_committed = 11
    p2.stack = 89
    table.community_cards = [
        _c(Rank.ACE, Suit.SPADES),
        _c(Rank.KING, Suit.HEARTS),
        _c(Rank.QUEEN, Suit.DIAMONDS),
        _c(Rank.JACK, Suit.CLUBS),
        _c(Rank.TEN, Suit.SPADES),
    ]
    table._resolve_showdown()
    # Left of dealer (seat 0) is seat 1 -> gets odd chip (16 vs 15)
    assert p1.stack == 90 + 16
    assert p0.stack == 90 + 15
    assert p0.stack + p1.stack + p2.stack == 300


def test_ai_bots_always_legal_across_50_hands():
    rng = random.Random(2026)
    players = [
        PokerPlayer(seat=i, name=pers.name, stack=500, is_human=False, personality=pers)
        for i, pers in enumerate(BOT_PERSONALITIES)
    ]
    table = PokerTable(
        players,
        small_blind=5,
        big_blind=10,
        default_rebuy=500,
        auto_rebuy_bots=True,
        rng=rng,
    )

    for _ in range(50):
        table.start_hand()
        initial_total = sum(p.stack + p.total_committed for p in table.players)
        steps = 0
        while not table.is_hand_over:
            actor = table.current_actor
            assert actor is not None
            act, amt = choose_bot_action(actor, table, rng)
            assert act in {"fold", "check", "call", "bet", "raise", "all_in"}
            table.apply_action(act, amt)
            steps += 1
            assert steps < 200
        assert table.street == Street.SHOWDOWN
        assert sum(p.stack for p in table.players) == initial_total


def test_human_win_log_grammar():
    table = PokerTable.create_vs_bots(human_stack=500, num_bots=1, small_blind=5, big_blind=10, rng=random.Random(10))
    table.start_hand()
    # SB ("You") calls 10 -> BB checks -> run to showdown or force bot fold
    table.apply_action("call")
    # BB checks preflop, then checks/folds or we verify fold win grammar
    table2 = PokerTable.create_vs_bots(human_stack=500, num_bots=1, small_blind=5, big_blind=10, rng=random.Random(11))
    table2.start_hand()
    table2._resolve_fold_win(table2.players[0])
    assert any("You win $" in line for line in table2.action_log)
    assert not any("You wins $" in line for line in table2.action_log)


def test_busted_bot_stays_eliminated_until_new_game():
    from gameland.games.poker.game import _seat_status

    table = PokerTable.create_vs_bots(
        human_stack=500,
        num_bots=3,
        small_blind=5,
        big_blind=10,
        bot_stack=100,
        rng=random.Random(123),
    )
    table.start_hand()

    # Simulate bot 1 losing all chips on hand 1
    busted_bot = table.players[1]
    busted_bot.stack = 0
    busted_bot.folded = True
    table._resolve_fold_win(table.players[0])

    # Starting hand 2 must NOT rebuy busted_bot; only 2 bots + human play
    assert table.can_start_hand is True
    table.start_hand()
    assert busted_bot.stack == 0
    assert busted_bot.folded is True
    assert busted_bot.hole_cards == []
    assert _seat_status(table, 1) == "OUT"
    assert len(table.players[2].hole_cards) == 2
    assert len(table.players[3].hole_cards) == 2

    # If the remaining 2 bots also bust, no new hand can start
    table.players[2].stack = 0
    table.players[3].stack = 0
    assert table.can_start_hand is False
