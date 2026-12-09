"""Tests for the Slot Machines engine."""

from __future__ import annotations

import random

import pytest

from gameland.games.slots.engine import SYMBOL_BY_CODE, SlotMachine


def test_slot_paytable_outcomes():
    machine = SlotMachine(rng=random.Random(1))

    jackpot = machine.evaluate_reels(
        (SYMBOL_BY_CODE["777"], SYMBOL_BY_CODE["777"], SYMBOL_BY_CODE["777"]), bet=10
    )
    assert jackpot.is_jackpot
    assert jackpot.payout == 1000
    assert jackpot.multiplier == 100

    triple_bar = machine.evaluate_reels(
        (SYMBOL_BY_CODE["BAR"], SYMBOL_BY_CODE["BAR"], SYMBOL_BY_CODE["BAR"]), bet=10
    )
    assert not triple_bar.is_jackpot
    assert triple_bar.payout == 400

    two_cherries = machine.evaluate_reels(
        (SYMBOL_BY_CODE["CHR"], SYMBOL_BY_CODE["LMN"], SYMBOL_BY_CODE["CHR"]), bet=25
    )
    assert two_cherries.payout == 50

    one_cherry = machine.evaluate_reels(
        (SYMBOL_BY_CODE["CHR"], SYMBOL_BY_CODE["LMN"], SYMBOL_BY_CODE["BEL"]), bet=25
    )
    assert one_cherry.payout == 25

    loss = machine.evaluate_reels(
        (SYMBOL_BY_CODE["LMN"], SYMBOL_BY_CODE["GRP"], SYMBOL_BY_CODE["BEL"]), bet=25
    )
    assert loss.payout == 0


def test_seeded_spins_deterministic_and_invalid_bet():
    m1 = SlotMachine(rng=random.Random(12345))
    m2 = SlotMachine(rng=random.Random(12345))
    assert [m1.spin(10) for _ in range(10)] == [m2.spin(10) for _ in range(10)]

    with pytest.raises(ValueError):
        m1.spin(0)
    with pytest.raises(ValueError):
        m1.spin(-5)
