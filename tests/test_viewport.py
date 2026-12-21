"""Viewport bounds verification: every Gameland screen fits in <= 75 cols x <= 35 lines."""

from __future__ import annotations

import io
import random

from rich.cells import cell_len
from rich.console import Console

from gameland.app import build_lobby_screen, build_stats_screen
from gameland.bank import build_bank_screen
from gameland.core.bankroll import BankrollManager
from gameland.core.cards import Card, Rank, Suit
from gameland.core.game import registry
from gameland.core.ui import VIEWPORT_HEIGHT, VIEWPORT_WIDTH, measure_renderables, render_screen
from gameland.games.blackjack.engine import BlackjackEngine, BlackjackHand, RoundPhase
from gameland.games.blackjack.game import build_table_view as build_bj_view
from gameland.games.poker.engine import PokerTable
from gameland.games.poker.game import build_table_view as build_poker_view
from gameland.games.slots.engine import SYMBOLS
from gameland.games.slots.game import build_screen as build_slots_view


def _assert_fits_viewport(renderables, label: str, max_lines: int = VIEWPORT_HEIGHT - 2) -> None:
    line_count, max_width, lines = measure_renderables(renderables, width=VIEWPORT_WIDTH)
    assert max_width <= VIEWPORT_WIDTH, (
        f"{label} exceeded width {VIEWPORT_WIDTH}: got {max_width}\n" + "\n".join(lines)
    )
    assert line_count <= max_lines, (
        f"{label} exceeded height {max_lines}: got {line_count}\n" + "\n".join(lines)
    )
    assert all(cell_len(line) <= VIEWPORT_WIDTH for line in lines)


def test_lobby_and_stats_viewport(tmp_path):
    bm = BankrollManager(tmp_path / "profile.json")
    games = registry.list_games()
    _assert_fits_viewport(build_lobby_screen(bm, games, notice="Welcome!"), "Lobby")
    _assert_fits_viewport(build_stats_screen(bm, games), "Stats")
    _assert_fits_viewport(build_bank_screen(bm), "Bank clean")

    bm.deposit_to_bank(300)
    bm.take_loan(500)
    _assert_fits_viewport(build_bank_screen(bm, "Loan active", "bold yellow"), "Bank with loan")

    bm.profile.arrears_balance = 450
    _assert_fits_viewport(build_lobby_screen(bm, games), "Lobby restricted")
    _assert_fits_viewport(build_bank_screen(bm, "Arrears locked", "bold red"), "Bank restricted")


def test_slots_viewport():
    reels = (SYMBOLS[0], SYMBOLS[2], SYMBOLS[6])
    _assert_fits_viewport(
        build_slots_view(reels, bet=25, balance=975, message="JACKPOT! Triple Lucky 7s!", show_paytable=False),
        "Slots default",
    )
    _assert_fits_viewport(
        build_slots_view(reels, bet=25, balance=975, message="Paytable open", show_paytable=True),
        "Slots with paytable",
    )


def test_blackjack_viewport():
    eng = BlackjackEngine(rng=random.Random(10))
    eng.start_round(25)
    _assert_fits_viewport(
        build_bj_view(eng, 975, "Choose your action.", "white", "[H] Hit  [S] Stand  [D] Double"),
        "Blackjack normal",
    )

    # Split into 2 hands with many cards
    eng.phase = RoundPhase.PLAYER_TURN
    eng.player_hands = [
        BlackjackHand(
            cards=[Card(Rank.EIGHT, Suit.SPADES), Card(Rank.THREE, Suit.HEARTS), Card(Rank.NINE, Suit.CLUBS)],
            bet=25,
            is_split=True,
        ),
        BlackjackHand(
            cards=[Card(Rank.EIGHT, Suit.DIAMONDS), Card(Rank.TEN, Suit.CLUBS)],
            bet=25,
            is_split=True,
        ),
    ]
    eng.active_hand_idx = 0
    _assert_fits_viewport(
        build_bj_view(eng, 950, "Playing split hand 1", "white", "[H] Hit  [S] Stand"),
        "Blackjack split",
    )


def test_poker_6max_showdown_viewport():
    table = PokerTable.create_vs_bots(
        human_stack=500,
        num_bots=5,
        small_blind=10,
        big_blind=20,
        rng=random.Random(55),
    )
    table.start_hand()
    # Advance to showdown by calling/checking
    while not table.is_hand_over:
        actor = table.current_actor
        assert actor is not None
        if actor.is_human:
            opts = table.legal_options(actor)
            table.apply_action("check" if opts.can_check else "call")
        else:
            table.step_bot()

    _assert_fits_viewport(
        build_poker_view(
            table,
            bankroll_balance=500,
            message="You won $120 (Two Pair, Aces & Kings)",
            message_style="bold bright_green",
            controls_hint="[Enter] Next Hand  [Q] Cash Out & Leave",
        ),
        "Poker 6-max showdown",
    )

    multi_pot_msg = (
        "You won $270 (Two Pair, Kings & Eights) | "
        "Maverick won $135 (Two Pair, Eights & Twos)"
    )
    multi_view = build_poker_view(
        table,
        bankroll_balance=500,
        message=multi_pot_msg,
        message_style="bold bright_green",
        controls_hint="[Enter] Next Hand  [Q] Cash Out & Leave",
    )
    _assert_fits_viewport(multi_view, "Poker 6-max multi-pot showdown")
    _, _, rendered_lines = measure_renderables(multi_view, width=VIEWPORT_WIDTH)
    rendered_text = " ".join(line.strip() for line in rendered_lines)
    assert "Eights & Twos)" in rendered_text
    assert "Maverick" in rendered_text
    assert "(LAG)" not in rendered_text
    assert "(TAG)" not in rendered_text


def test_lobby_no_truncated_descriptions_or_notices(tmp_path):
    bm = BankrollManager(tmp_path / "profile.json")
    games = registry.list_games()
    long_notice = (
        "+$50 bank interest | +$150 loan interest | "
        "OVERDUE LOAN: seized $300 ($700 arrears; high-stakes locked)"
    )
    lobby = build_lobby_screen(bm, games, notice=long_notice)
    _assert_fits_viewport(lobby, "Lobby long notice")
    _, _, lines = measure_renderables(lobby, width=VIEWPORT_WIDTH)
    joined = " ".join(line.strip() for line in lines)
    assert "…" not in joined
    assert "high-stakes locked)" in joined


def test_render_screen_prints_only_once_and_not_to_stdout(capsys, tmp_path):
    bm = BankrollManager(tmp_path / "profile.json")
    games = registry.list_games()
    lobby = build_lobby_screen(bm, games)

    # measure_renderables must not emit anything to stdout
    measure_renderables(lobby, width=VIEWPORT_WIDTH)
    captured = capsys.readouterr()
    assert captured.out == ""

    # render_screen must render the banner only once to the target console
    out_buf = io.StringIO()
    con = Console(file=out_buf, width=VIEWPORT_WIDTH, height=VIEWPORT_HEIGHT, soft_wrap=False)
    render_screen(con, lobby, reserve_prompt_lines=2)
    captured = capsys.readouterr()
    assert captured.out == ""
    rendered = out_buf.getvalue()
    assert rendered.count("Select a Game") == 1

