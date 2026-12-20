"""Rich terminal UI for Gameland Texas Hold'em Poker (bounded to 75x35)."""

from __future__ import annotations

import textwrap

from rich.align import Align
from rich.box import ROUNDED
from rich.console import Console, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from gameland.core.bankroll import BankrollManager
from gameland.core.cards import render_cards
from gameland.core.game import BaseGame, GameMetadata, registry
from gameland.core.ui import (
    VIEWPORT_WIDTH,
    press_enter,
    prompt_choice,
    prompt_int,
    render_header,
    render_screen,
)
from gameland.games.poker.engine import PokerTable, Street, compute_side_pots
from gameland.games.poker.evaluator import evaluate_hand

STAKES_OPTIONS: dict[str, tuple[int, int]] = {
    "1": (5, 10),
    "2": (10, 20),
    "3": (25, 50),
}


def _seat_role_badge(table: PokerTable, idx: int) -> str:
    tags: list[str] = []
    if idx == table.dealer_idx:
        tags.append("BTN")
    if idx == table.sb_idx:
        tags.append("SB")
    if idx == table.bb_idx:
        tags.append("BB")
    return "/".join(tags)


def _seat_status(table: PokerTable, idx: int) -> str:
    p = table.players[idx]
    if p.stack <= 0 and not p.all_in and p.total_committed == 0:
        return "OUT"
    if p.folded:
        return "FOLD"
    if p.all_in:
        return "ALL-IN"
    if table.actor_idx == idx:
        return "ACTING"
    if table.street == Street.SHOWDOWN and table.last_summary and p.seat in table.last_summary.revealed_hands:
        return " ".join(c.label for c in p.hole_cards)
    return "IN"


def build_table_view(
    table: PokerTable,
    bankroll_balance: int,
    message: str,
    message_style: str = "white",
    controls_hint: str = "",
) -> list[RenderableType]:
    """Build all Texas Hold'em renderables strictly within 75x35."""
    human = table.players[0]
    pots = compute_side_pots(table.players)
    pot_desc = f"Pot: ${table.total_pot:,}"
    if len(pots) > 1:
        pot_desc += f" ({len(pots)} pots)"

    items: list[RenderableType] = [
        render_header(
            f"Hold'em ${table.small_blind}/{table.big_blind}",
            bankroll_balance,
            subtitle=f"{table.street.value} | {pot_desc}",
        )
    ]

    # Compact seats panel (Panel around borderless table -> <= 9 lines for 6 players)
    seat_tbl = Table(box=None, show_header=True, header_style="bold cyan", expand=True, padding=(0, 1))
    seat_tbl.add_column("Seat", width=18, no_wrap=True)
    seat_tbl.add_column("Role", width=6, no_wrap=True)
    seat_tbl.add_column("Stack", justify="right", width=9, no_wrap=True)
    seat_tbl.add_column("Bet", justify="right", width=7, no_wrap=True)
    seat_tbl.add_column("Status", no_wrap=True)

    for idx, p in enumerate(table.players):
        role = _seat_role_badge(table, idx)
        status = _seat_status(table, idx)
        label = p.name if p.is_human else f"{p.name} ({p.personality.style if p.personality else 'AI'})"
        if table.actor_idx == idx:
            label = f"> {label}"
        row_style = (
            "dim"
            if p.folded
            else ("bold bright_green" if p.is_human else ("bold yellow" if table.actor_idx == idx else ""))
        )
        seat_tbl.add_row(
            label[:18],
            role,
            f"${p.stack:,}",
            f"${p.current_bet:,}" if p.current_bet > 0 else "-",
            status[:21],
            style=row_style,
        )

    items.append(
        Panel(
            seat_tbl,
            title=f"[bold cyan]Table (Hand #{table.hand_number})[/bold cyan]",
            box=ROUNDED,
            border_style="cyan",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        )
    )

    # Community cards (compact 3-line cards to keep total screen well <= 35 lines)
    board_slots = list(table.community_cards) + [None] * (5 - len(table.community_cards))
    board_text = render_cards(board_slots, compact=True) if table.community_cards else Text(
        "No community cards dealt yet.", style="dim"
    )
    items.append(
        Panel(
            Align.center(board_text),
            title="[bold yellow]Board[/bold yellow]",
            box=ROUNDED,
            border_style="yellow",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        )
    )

    # Player hole cards + best hand hint
    if human.hole_cards:
        hint = ""
        if len(table.community_cards) >= 3:
            rank = evaluate_hand(human.hole_cards + table.community_cards)
            hint = f"  {rank.description}"
        hole_render = render_cards(human.hole_cards, compact=True)
        hole_title = f"[bold green]Your Hand{hint}[/bold green]"
    else:
        hole_render = Text("No cards dealt.", style="dim")
        hole_title = "[bold green]Your Hand[/bold green]"

    items.append(
        Panel(
            Align.center(hole_render),
            title=hole_title,
            box=ROUNDED,
            border_style="green",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        )
    )

    # Word-wrap status and action log cleanly inside the 71-char panel inner width
    inner_width = VIEWPORT_WIDTH - 4
    status_lines: list[str] = []
    for para in message.splitlines() or [""]:
        wrapped = textwrap.wrap(para, width=inner_width)
        status_lines.extend(wrapped or [""])

    raw_recent = table.action_log[-4:] if table.action_log else ["Hand ready."]
    wrapped_log: list[str] = []
    for entry in raw_recent:
        wrapped_log.extend(textwrap.wrap(entry, width=inner_width) or [""])

    max_total_lines = 6
    max_log_lines = max(1, max_total_lines - len(status_lines))
    shown_log = wrapped_log[-max_log_lines:]

    combined = Table.grid(expand=True)
    if shown_log:
        combined.add_row(Text("\n".join(shown_log), style="dim"))
    combined.add_row(Text("\n".join(status_lines), style=message_style))
    items.append(
        Panel(
            combined,
            border_style="blue",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        )
    )

    if controls_hint:
        items.append(Align.center(Text(controls_hint[:VIEWPORT_WIDTH], style="dim")))

    return items


@registry.register
class PokerGame(BaseGame):
    """Interactive No-Limit Texas Hold'em Poker vs. 1-5 AI bots."""

    metadata = GameMetadata(
        id="poker",
        name="Texas Hold'em Poker",
        tagline="No-Limit Hold'em cash table vs. 1-5 AI bots",
        description="Battle up to 5 distinct AI personalities with full side pots.",
        min_bet=10,
    )

    def play(self, console: Console, bankroll: BankrollManager) -> None:
        if bankroll.balance < 50:
            render_screen(
                console,
                [
                    render_header("Texas Hold'em Poker", bankroll.balance),
                    Panel(
                        Text(
                            "You need at least $50 to sit at a Poker table.\n"
                            + (
                                "You are out of chips! Press [R] for a free $1,000 refill or [Q] to exit."
                                if bankroll.can_refill
                                else "Withdraw from Bank, try Slots/Blackjack, or return to Lobby."
                            ),
                            justify="center",
                            style="bold yellow",
                        ),
                        border_style="yellow",
                        width=VIEWPORT_WIDTH,
                    ),
                ],
                reserve_prompt_lines=2,
            )
            if bankroll.can_refill:
                if prompt_choice(console, "Action [R/Q]>", ["r", "q"]) == "r":
                    bankroll.refill_if_broke()
                else:
                    return
            else:
                press_enter(console)
                return

        allowed_stakes = bankroll.allowed_poker_stakes()
        if bankroll.is_high_stakes_restricted:
            stakes_line = (
                "Stakes:  [1] $5/$10   (LOCKED: $10/$20 & $25/$50 — clear arrears in Bank)\n"
            )
        else:
            stakes_line = "Stakes:  [1] $5/$10   [2] $10/$20   [3] $25/$50\n"

        # Table configuration
        render_screen(
            console,
            [
                render_header("Texas Hold'em Setup", bankroll.balance),
                Panel(
                    Text(
                        stakes_line
                        + "Bots:    1 to 5 AI opponents (Viper, Maverick, Boulder, Echo, Nova)\n"
                        "Cash-in: Choose buy-in from your shared bankroll; cash out on leave.",
                        style="white",
                    ),
                    title="[bold cyan]Cash Table Setup[/bold cyan]",
                    border_style="cyan",
                    width=VIEWPORT_WIDTH,
                    padding=(1, 2),
                ),
            ],
            reserve_prompt_lines=4,
        )

        num_bots = prompt_int(console, "Number of AI bots (1-5) [4]:", 1, 5, default=4)
        stake_prompt = (
            "Stakes [1 only - locked] [1]:"
            if bankroll.is_high_stakes_restricted
            else "Stakes [1/2/3] [1]:"
        )
        stake_key = prompt_choice(console, stake_prompt, allowed_stakes, default="1")
        sb, bb = STAKES_OPTIONS[stake_key]
        min_buyin = min(bankroll.balance, bb * 10)
        default_buyin = min(bankroll.balance, max(min_buyin, bb * 50))
        buy_in = prompt_int(
            console,
            f"Buy-in (${min_buyin}-${bankroll.balance:,}) [{default_buyin}]:",
            min_val=min_buyin,
            max_val=bankroll.balance,
            default=default_buyin,
        )

        bankroll.debit(buy_in)
        table = PokerTable.create_vs_bots(
            human_stack=buy_in,
            num_bots=num_bots,
            small_blind=sb,
            big_blind=bb,
            bot_stack=max(buy_in, bb * 50),
        )

        try:
            self._run_cash_session(console, bankroll, table, buy_in)
        finally:
            remaining_stack = table.players[0].stack
            if remaining_stack > 0:
                bankroll.credit(remaining_stack)
            bankroll.record_round(
                self.metadata.id,
                wagered=buy_in,
                returned=remaining_stack,
            )

    def _run_cash_session(
        self,
        console: Console,
        bankroll: BankrollManager,
        table: PokerTable,
        initial_buyin: int,
    ) -> None:
        human = table.players[0]
        while True:
            if human.stack <= 0:
                render_screen(
                    console,
                    build_table_view(
                        table,
                        bankroll.balance,
                        "You busted your table stack! Return to lobby to rebuy/refill.",
                        "bold red",
                        "[Enter] Return to Lobby",
                    ),
                    reserve_prompt_lines=2,
                )
                press_enter(console)
                return

            if not table.can_start_hand:
                render_screen(
                    console,
                    build_table_view(
                        table,
                        bankroll.balance,
                        "All bots are busted! You cleared the table!",
                        "bold bright_green",
                        "[Enter] Cash Out & Return to Lobby",
                    ),
                    reserve_prompt_lines=2,
                )
                press_enter(console)
                return

            table.start_hand()

            while not table.is_hand_over:
                actor = table.current_actor
                assert actor is not None
                if not actor.is_human:
                    table.step_bot()
                    continue

                opts = table.legal_options(human)
                hints: list[str] = []
                valid: list[str] = []
                if opts.can_fold:
                    hints.append("[F] Fold")
                    valid.append("f")
                if opts.can_check:
                    hints.append("[C] Check")
                    valid.append("c")
                elif opts.call_amount > 0:
                    hints.append(f"[C] Call ${opts.call_amount}")
                    valid.append("c")
                if opts.can_raise:
                    verb = "Bet" if table.current_bet == 0 else "Raise"
                    hints.append(f"[R] {verb}")
                    valid.append("r")
                hints.append("[A] All-In")
                valid.append("a")

                msg = (
                    f"Your turn! To call: ${opts.call_amount:,}"
                    if opts.call_amount > 0
                    else "Your turn! Check or open betting."
                )
                render_screen(
                    console,
                    build_table_view(
                        table,
                        bankroll.balance,
                        msg,
                        "bold bright_white",
                        "  ".join(hints),
                    ),
                    reserve_prompt_lines=2,
                )

                act = prompt_choice(console, "Poker Move>", valid)
                if act == "f":
                    table.apply_action("fold")
                elif act == "c":
                    table.apply_action("check" if opts.can_check else "call")
                elif act == "a":
                    table.apply_action("all_in")
                elif act == "r":
                    target = self._prompt_raise_amount(console, table, opts.min_raise_to, opts.max_raise_to)
                    verb = "bet" if table.current_bet == 0 else "raise"
                    table.apply_action(verb, target)

            # Hand finished -> show result
            summary = table.last_summary
            assert summary is not None
            net_hand = summary.net_by_seat[human.seat]
            winner_parts = [f"{', '.join(names)} won ${amt:,} ({reason})" for amt, names, reason in summary.winners_by_pot]
            headline = " | ".join(winner_parts)
            style = "bold bright_green" if net_hand > 0 else ("cyan" if net_hand == 0 else "red")

            if not table.can_start_hand and human.stack > 0:
                render_screen(
                    console,
                    build_table_view(
                        table,
                        bankroll.balance,
                        f"{headline} | All bots busted — table cleared!",
                        "bold bright_green",
                        "[Enter] Cash Out & Leave",
                    ),
                    reserve_prompt_lines=2,
                )
                press_enter(console)
                return

            render_screen(
                console,
                build_table_view(
                    table,
                    bankroll.balance,
                    headline,
                    style,
                    "[Enter] Next Hand  [Q] Cash Out & Leave",
                ),
                reserve_prompt_lines=2,
            )
            nxt = prompt_choice(console, "Next>", ["", "q"], default="")
            if nxt == "q":
                return

    def _prompt_raise_amount(
        self,
        console: Console,
        table: PokerTable,
        min_to: int,
        max_to: int,
    ) -> int:
        if min_to >= max_to:
            return max_to
        pot = max(table.big_blind * 2, table.total_pot)
        half_pot = max(min_to, min(max_to, table.current_bet + pot // 2))
        full_pot = max(min_to, min(max_to, table.current_bet + pot))
        while True:
            raw = console.input(
                f"[bold cyan]Total bet ({min_to}-{max_to} or min/half/pot/all) [{min_to}]:[/bold cyan] "
            ).strip().lower()
            if not raw or raw == "min":
                return min_to
            if raw == "half":
                return half_pot
            if raw == "pot":
                return full_pot
            if raw == "all":
                return max_to
            try:
                val = int(raw)
            except ValueError:
                console.print("[red]Enter a number or min/half/pot/all.[/red]")
                continue
            if min_to <= val <= max_to:
                return val
            console.print(f"[red]Amount must be between {min_to} and {max_to}.[/red]")
