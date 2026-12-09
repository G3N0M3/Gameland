"""Tests for Deck, Shoe, and ASCII card rendering."""

from __future__ import annotations

import random

from rich.cells import cell_len

from gameland.core.cards import Card, Deck, Rank, Shoe, Suit, render_cards


def test_deck_has_52_unique_cards():
    deck = Deck(rng=random.Random(42))
    drawn = [deck.draw() for _ in range(52)]
    assert deck.remaining == 0
    assert len(set(drawn)) == 52


def test_shoe_reshuffle_threshold():
    shoe = Shoe(num_decks=6, reshuffle_threshold=0.25, rng=random.Random(7))
    assert shoe.total_cards == 312
    assert not shoe.needs_reshuffle

    for _ in range(234):
        shoe.draw()
    assert shoe.remaining == 78
    assert shoe.needs_reshuffle

    shoe.reshuffle()
    assert shoe.remaining == 312
    assert not shoe.needs_reshuffle


def test_render_cards_standard_compact_and_facedown():
    hand = [
        Card(Rank.ACE, Suit.SPADES),
        Card(Rank.TEN, Suit.HEARTS),
        None,
        Card(Rank.KING, Suit.DIAMONDS),
        Card(Rank.TWO, Suit.CLUBS),
    ]
    std_lines = render_cards(hand, compact=False).plain.splitlines()
    assert len(std_lines) == 5
    assert all(cell_len(line) <= 75 for line in std_lines)

    cmp_lines = render_cards(hand, compact=True).plain.splitlines()
    assert len(cmp_lines) == 3
    assert all(cell_len(line) <= 75 for line in cmp_lines)

    many = [Card(Rank.TWO, Suit.SPADES)] * 12
    inline_lines = render_cards(many).plain.splitlines()
    assert len(inline_lines) == 1
    assert cell_len(inline_lines[0]) <= 75
