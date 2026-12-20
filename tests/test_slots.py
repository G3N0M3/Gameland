"""Tests for the Slot Machines engine, cheat code spin, and game loop."""

from __future__ import annotations

import io
import random

import pytest
from rich.console import Console

from gameland.core.bankroll import BankrollManager
from gameland.core.ui import prompt_choice
from gameland.games.slots.engine import SYMBOL_BY_CODE, SlotMachine
from gameland.games.slots.game import SlotsGame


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


def test_jackpot_spin_and_cheat_code(tmp_path):
    machine = SlotMachine(rng=random.Random(1))
    res = machine.jackpot_spin(25)
    assert res.is_jackpot is True
    assert res.multiplier == 100
    assert res.payout == 2500
    assert all(sym.code == "777" for sym in res.reels)

    with pytest.raises(ValueError):
        machine.jackpot_spin(0)

    # Hidden cheat code '777' works without leaking in prompt_choice error output;
    # other words like 'jackpot' are not accepted.
    out = io.StringIO()
    con = Console(file=out, width=75, height=35, soft_wrap=False)
    inputs = iter(["jackpot", "777"])
    con.input = lambda prompt="": next(inputs)  # type: ignore[method-assign]
    chosen = prompt_choice(con, "Action>", ["", "b", "q"], default="", hidden_choices=("777",))
    assert chosen == "777"
    assert "Invalid choice" in out.getvalue()
    assert "777" not in out.getvalue()

    # Full SlotsGame flow using cheat code '777' (default bet $10 -> +$1,000 payout, net +$990)
    bm = BankrollManager(tmp_path / "profile.json")
    game_out = io.StringIO()
    game_con = Console(file=game_out, width=75, height=35, soft_wrap=False)
    game_inputs = iter(["777", "q"])
    game_con.input = lambda prompt="": next(game_inputs)  # type: ignore[method-assign]
    SlotsGame().play(game_con, bm)
    assert bm.balance == 1990
    assert "JACKPOT! Triple Lucky 7s (100x)! Won $1,000!" in game_out.getvalue()
