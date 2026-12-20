"""Rich terminal UI for Gameland Slot Machines (bounded to 75x35)."""

from __future__ import annotations

import time
from typing import Sequence

from rich.align import Align
from rich.box import DOUBLE, ROUNDED
from rich.console import Console, RenderableType
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from gameland.core.bankroll import BankrollManager
from gameland.core.game import BaseGame, GameMetadata, registry
from gameland.core.ui import (
    VIEWPORT_WIDTH,
    clear_screen,
    prompt_choice,
    prompt_int,
    render_header,
    render_screen,
)
from gameland.games.slots.engine import SYMBOLS, SlotMachine, SpinResult, Symbol

BET_TIERS = (5, 10, 25, 50, 100)
JACKPOT_CHEAT_CODES = ("777", "jackpot")


def _render_cabinet(reels: Sequence[Symbol], bet: int, status_style: str = "yellow") -> Panel:
    """Render the 3-reel slot machine cabinet (<= 75 cols, 9 lines tall)."""
    reel_grid = Table.grid(padding=(0, 2))
    for _ in range(3):
        reel_grid.add_column(justify="center")

    panels = []
    for sym in reels:
        panels.append(
            Panel(
                Text(sym.display, style=sym.color),
                box=ROUNDED,
                border_style="bright_yellow",
                padding=(0, 1),
            )
        )
    reel_grid.add_row(*panels)

    inner = Table.grid(expand=True)
    inner.add_column(justify="center")
    inner.add_row(Align.center(reel_grid))
    inner.add_row(Text(f"Current Bet: ${bet:,}", style="bold cyan", justify="center"))

    return Panel(
        inner,
        title="[bold bright_yellow]LUCKY 7s SLOTS[/bold bright_yellow]",
        box=DOUBLE,
        border_style=status_style,
        width=VIEWPORT_WIDTH,
        padding=(0, 1),
    )


def _render_paytable() -> Panel:
    """Render a compact 2-column paytable fitting comfortably in 75x35."""
    rows = SlotMachine.paytable_rows()
    table = Table(box=None, show_header=False, expand=True, padding=(0, 2))
    table.add_column(style="bold white")
    table.add_column(justify="right", style="bold bright_green")
    table.add_column(style="bold white")
    table.add_column(justify="right", style="bold bright_green")

    half = (len(rows) + 1) // 2
    for i in range(half):
        left_combo, left_pay = rows[i]
        if i + half < len(rows):
            right_combo, right_pay = rows[i + half]
        else:
            right_combo, right_pay = "", ""
        table.add_row(left_combo, left_pay, right_combo, right_pay)

    return Panel(
        table,
        title="[bold cyan]Paytable[/bold cyan]",
        border_style="cyan",
        width=VIEWPORT_WIDTH,
        padding=(0, 1),
    )


def build_screen(
    reels: Sequence[Symbol],
    bet: int,
    balance: int,
    message: str,
    message_style: str = "white",
    show_paytable: bool = False,
) -> list[RenderableType]:
    """Build all renderables for the Slots screen within 75x35."""
    items: list[RenderableType] = [
        render_header("Slot Machines", balance),
        _render_cabinet(reels, bet),
        Panel(
            Text(message, style=message_style, justify="center"),
            border_style="blue",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        ),
    ]
    if show_paytable:
        items.append(_render_paytable())

    refill_hint = "  [R] Refill" if balance == 0 else ""
    controls = f"[Enter] Spin  [B] Change Bet  [P] Paytable{refill_hint}  [Q] Lobby"
    items.append(Align.center(Text(controls, style="dim")))
    return items


@registry.register
class SlotsGame(BaseGame):
    """Interactive 3-reel Slot Machines game."""

    metadata = GameMetadata(
        id="slots",
        name="Slot Machines",
        tagline="Classic 3-reel weighted slots with 100x jackpot",
        description="Spin the 3 reels, match symbols, and chase Triple 7s (100x).",
        min_bet=5,
    )

    def play(self, console: Console, bankroll: BankrollManager) -> None:
        machine = SlotMachine()
        bet = min(10, bankroll.balance) if bankroll.balance >= 5 else 5
        reels: tuple[Symbol, Symbol, Symbol] = (SYMBOLS[0], SYMBOLS[2], SYMBOLS[6])
        message = "Press [Enter] to spin the reels!"
        message_style = "bold white"
        show_paytable = False

        while True:
            max_cap = bankroll.max_slots_bet()
            max_bet = min(bankroll.balance, max_cap) if (max_cap is not None and bankroll.balance > 0) else bankroll.balance
            if bankroll.balance > 0 and bet > max_bet:
                bet = max_bet

            screen = build_screen(
                reels=reels,
                bet=bet,
                balance=bankroll.balance,
                message=message,
                message_style=message_style,
                show_paytable=show_paytable,
            )
            render_screen(console, screen, reserve_prompt_lines=2)

            valid = ["", "b", "p", "q"]
            if bankroll.can_refill:
                valid.append("r")
            choice = prompt_choice(
                console,
                "Action>",
                valid,
                default="",
                hidden_choices=JACKPOT_CHEAT_CODES,
            )

            if choice == "q":
                return

            if choice == "p":
                show_paytable = not show_paytable
                continue

            if choice == "r" and bankroll.can_refill:
                bankroll.refill_if_broke()
                bet = 10
                message = "Bankroll refilled to $1,000! Ready to spin."
                message_style = "bold bright_green"
                continue

            if choice == "b":
                if bankroll.balance < self.metadata.min_bet:
                    message = (
                        "You are out of chips! Press [R] for a free refill."
                        if bankroll.can_refill
                        else "Insufficient wallet chips! Withdraw from Bank in Lobby."
                    )
                    message_style = "bold red"
                    continue
                cap = min(bankroll.balance, max_cap) if max_cap is not None else bankroll.balance
                tiers = ", ".join(f"${t}" for t in BET_TIERS if t <= cap)
                lock_msg = f" (High-stakes locked: max ${max_cap})" if max_cap is not None else ""
                console.print(f"[dim]Quick tiers: {tiers or 'All-in'}{lock_msg}[/dim]")
                bet = prompt_int(
                    console,
                    f"Enter bet (${self.metadata.min_bet}-${cap}):",
                    min_val=min(self.metadata.min_bet, cap),
                    max_val=cap,
                    default=min(bet, cap),
                )
                message = f"Bet updated to ${bet:,}."
                message_style = "cyan"
                continue

            # Spin
            if bankroll.balance == 0:
                message = (
                    "Out of chips! Press [R] for a free $1,000 refill or [Q] to exit."
                    if bankroll.can_refill
                    else "Wallet is $0! Withdraw from Bank or press [Q] to exit."
                )
                message_style = "bold red"
                continue
            if bet > max_bet:
                bet = max_bet

            force_jackpot = choice in JACKPOT_CHEAT_CODES
            bankroll.debit(bet)
            result = self._animate_and_spin(
                console,
                machine,
                bet,
                bankroll.balance,
                force_jackpot=force_jackpot,
            )
            if result.payout > 0:
                bankroll.credit(result.payout)
            bankroll.record_round(self.metadata.id, wagered=bet, returned=result.payout)

            reels = result.reels
            net = result.payout - bet
            if result.is_jackpot:
                message = f"{result.label} Won ${result.payout:,}!"
                message_style = "bold bright_yellow"
            elif net > 0:
                message = f"{result.label} Won ${result.payout:,} (+${net:,})"
                message_style = "bold bright_green"
            elif net == 0:
                message = f"{result.label} Returned ${result.payout:,}"
                message_style = "bold cyan"
            else:
                message = f"{result.label} (-${bet:,})"
                message_style = "red"

    def _animate_and_spin(
        self,
        console: Console,
        machine: SlotMachine,
        bet: int,
        balance_after_bet: int,
        force_jackpot: bool = False,
    ) -> SpinResult:
        """Spin reels with sequential left-to-right Live lock animation on TTY."""
        result = machine.jackpot_spin(bet) if force_jackpot else machine.spin(bet)
        if not console.is_terminal:
            return result

        final = result.reels
        clear_screen(console)
        with Live(console=console, refresh_per_second=15, transient=True) as live:
            for tick in range(14):
                r0 = final[0] if tick >= 5 else machine.random_symbol()
                r1 = final[1] if tick >= 9 else machine.random_symbol()
                r2 = final[2] if tick >= 13 else machine.random_symbol()
                frame = Table.grid()
                for item in build_screen(
                    reels=(r0, r1, r2),
                    bet=bet,
                    balance=balance_after_bet,
                    message="Spinning...",
                    message_style="bold yellow",
                ):
                    frame.add_row(item)
                live.update(frame)
                time.sleep(0.06)
        return result
