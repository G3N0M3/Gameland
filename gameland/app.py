"""Main lobby, stats screen, and application loop for Gameland."""

from __future__ import annotations

from rich.align import Align
from rich.box import DOUBLE, ROUNDED
from rich.console import Console, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from gameland import __version__
from gameland.bank import run_bank_loop
from gameland.core.bankroll import (
    BankrollManager,
    DAILY_ALLOWANCE_AMOUNT,
    DEFAULT_STARTING_CHIPS,
)
from gameland.core.game import BaseGame, registry
from gameland.core.ui import (
    VIEWPORT_WIDTH,
    create_console,
    press_enter,
    prompt_choice,
    render_header,
    render_screen,
)

# Ensure built-in games are registered on import.
import gameland.games  # noqa: F401

LOBBY_BANNER = (
    "  ____    _    __  __ _____ _        _    _   _ ____  \n"
    " / ___|  / \\  |  \\/  | ____| |      / \\  | \\ | |  _ \\ \n"
    "| |  _  / _ \\ | |\\/| |  _| | |     / _ \\ |  \\| | | | |\n"
    "| |_| |/ ___ \\| |  | | |___| |___ / ___ \\| |\\  | |_| |\n"
    " \\____/_/   \\_\\_|  |_|_____|_____/_/   \\_\\_| \\_|____/ "
)


def build_lobby_screen(
    bankroll: BankrollManager,
    games: list[BaseGame],
    notice: str = "",
) -> list[RenderableType]:
    """Build the main Gameland lobby screen within 75x35."""
    banner_panel = Panel(
        Align.center(Text(LOBBY_BANNER, style="bold bright_cyan")),
        subtitle=f"[dim]v{__version__} | Chips: ${bankroll.balance:,}[/dim]",
        box=DOUBLE,
        border_style="cyan",
        width=VIEWPORT_WIDTH,
        padding=(0, 1),
    )

    menu_table = Table(box=None, show_header=True, header_style="bold yellow", expand=True, padding=(0, 1))
    menu_table.add_column("#", width=3, justify="center")
    menu_table.add_column("Game", width=22, style="bold white", no_wrap=True)
    menu_table.add_column("Min", width=6, justify="right", style="green")
    menu_table.add_column("Description", style="dim")

    for idx, game in enumerate(games, start=1):
        meta = game.metadata
        menu_table.add_row(
            str(idx),
            meta.name,
            f"${meta.min_bet}",
            meta.tagline,
        )

    allowance_desc = (
        f"Claim +${DAILY_ALLOWANCE_AMOUNT:,} today's allowance!"
        if bankroll.can_claim_daily_allowance()
        else "Already claimed today"
    )
    menu_table.add_row("", "", "", "")
    menu_table.add_row("A", "Daily Allowance", f"+${DAILY_ALLOWANCE_AMOUNT:,}", allowance_desc)
    menu_table.add_row("B", "Bank & Loans", "-", "Savings (+5%/d), Loans (+15%/d)")
    menu_table.add_row("S", "Stats & Bankroll", "-", "View P&L, refill chips, or reset")
    menu_table.add_row("Q", "Quit Gameland", "-", "Save profile and exit")

    items: list[RenderableType] = [
        banner_panel,
        Panel(
            menu_table,
            title="[bold white]Select a Game[/bold white]",
            box=ROUNDED,
            border_style="blue",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        ),
    ]
    if notice:
        items.append(Align.center(Text(notice, style="bold bright_green")))
    elif bankroll.is_high_stakes_restricted:
        items.append(
            Align.center(
                Text(
                    f"HIGH-STAKES LOCKED (${bankroll.arrears_balance:,} arrears) — Pay in [B] Bank & Loans.",
                    style="bold red",
                )
            )
        )
    elif bankroll.can_refill:
        items.append(
            Align.center(Text("Bankroll is $0! Open [S] Stats & Bankroll for a free refill.", style="bold yellow"))
        )
    elif bankroll.balance == 0 and bankroll.bank_balance > 0:
        items.append(
            Align.center(Text("Wallet is $0! Withdraw savings in [B] Bank & Loans.", style="bold yellow"))
        )
    else:
        items.append(Align.center(Text("Choose [1-3], [A] Allowance, [B] Bank, [S] Stats, or [Q] Quit.", style="dim")))

    return items


def build_stats_screen(bankroll: BankrollManager, games: list[BaseGame]) -> list[RenderableType]:
    """Build the Stats & Bankroll management screen within 75x35."""
    total = bankroll.total_stats()
    net_sign = "+" if total.net_profit >= 0 else "-"
    net_style = "bright_green" if total.net_profit >= 0 else "red"

    summary = Text()
    summary.append(f"Wallet: ${bankroll.balance:,}  ", style="bold bright_green")
    summary.append(f"Bank: ${bankroll.bank_balance:,}  ", style="bold cyan")
    debt_style = "bold red" if bankroll.total_debt > 0 else "dim"
    summary.append(f"Debt: ${bankroll.total_debt:,}\n", style=debt_style)
    summary.append(f"Net Profit: {net_sign}${abs(total.net_profit):,}   ", style=f"bold {net_style}")
    summary.append(f"Refills: {bankroll.profile.refills_used}", style="cyan")

    tbl = Table(box=None, show_header=True, header_style="bold cyan", expand=True, padding=(0, 1))
    tbl.add_column("Game", width=21, no_wrap=True)
    tbl.add_column("Rounds", justify="right", width=7)
    tbl.add_column("W/L/P", justify="right", width=11)
    tbl.add_column("Wagered", justify="right", width=10)
    tbl.add_column("Net P&L", justify="right", width=11)

    for game in games:
        st = bankroll.get_stats(game.metadata.id)
        ns = "+" if st.net_profit >= 0 else "-"
        tbl.add_row(
            game.metadata.name[:21],
            str(st.rounds_played),
            f"{st.wins}/{st.losses}/{st.pushes}",
            f"${st.total_wagered:,}",
            f"{ns}${abs(st.net_profit):,}",
        )

    tbl.add_row("TOTAL", str(total.rounds_played), f"{total.wins}/{total.losses}/{total.pushes}", f"${total.total_wagered:,}", f"{net_sign}${abs(total.net_profit):,}", style="bold")

    refill_opt = "[F] Free $1,000 Refill  " if bankroll.can_refill else "[F] Refill ($0 only)  "
    controls = f"{refill_opt}[R] Reset Profile  [B] Back to Lobby"

    return [
        render_header("Stats & Bankroll", bankroll.balance),
        Panel(Align.center(summary), box=ROUNDED, border_style="green", width=VIEWPORT_WIDTH, padding=(0, 1)),
        Panel(tbl, title="[bold cyan]Per-Game Performance[/bold cyan]", box=ROUNDED, border_style="cyan", width=VIEWPORT_WIDTH, padding=(0, 1)),
        Align.center(Text(controls, style="dim")),
    ]


def _run_stats_loop(console: Console, bankroll: BankrollManager, games: list[BaseGame]) -> None:
    while True:
        render_screen(console, build_stats_screen(bankroll, games), reserve_prompt_lines=2)
        choice = prompt_choice(console, "Bankroll>", ["f", "r", "b"], default="b")
        if choice == "b":
            return
        if choice == "f":
            if bankroll.refill_if_broke(DEFAULT_STARTING_CHIPS):
                console.print(f"[bold bright_green]Granted free ${DEFAULT_STARTING_CHIPS:,} refill![/bold bright_green]")
            else:
                console.print("[yellow]Refill is only available when your balance is $0.[/yellow]")
            press_enter(console)
        elif choice == "r":
            confirm = prompt_choice(console, "Reset balance & stats to $1,000? (y/n)>", ["y", "n"], default="n")
            if confirm == "y":
                bankroll.reset_profile(DEFAULT_STARTING_CHIPS)
                console.print("[bold cyan]Profile reset to $1,000.[/bold cyan]")
                press_enter(console)


def run_app(console: Console | None = None, bankroll: BankrollManager | None = None) -> int:
    """Run the interactive Gameland lobby loop."""
    con = console or create_console()
    bm = bankroll or BankrollManager()
    games = registry.list_games()
    notice = bm.last_daily_report.summary_line() if bm.last_daily_report.has_activity else ""

    while True:
        render_screen(con, build_lobby_screen(bm, games, notice=notice), reserve_prompt_lines=2)
        notice = ""
        valid = [str(i) for i in range(1, len(games) + 1)] + ["a", "b", "s", "q"]
        choice = prompt_choice(con, "Gameland>", valid)

        if choice == "q":
            bm.save()
            con.print("[bold cyan]Thanks for playing Gameland! Chips saved.[/bold cyan]")
            return 0
        if choice == "a":
            granted = bm.claim_daily_allowance()
            if granted > 0:
                notice = f"Claimed daily allowance: +${granted:,}! Balance: ${bm.balance:,}"
            else:
                notice = "Daily allowance already claimed today. Come back tomorrow!"
            continue
        if choice == "b":
            run_bank_loop(con, bm)
            continue
        if choice == "s":
            _run_stats_loop(con, bm, games)
            continue

        selected = games[int(choice) - 1]
        selected.play(con, bm)
        notice = f"Returned from {selected.metadata.name}. Balance: ${bm.balance:,}"


def main() -> int:
    """CLI entrypoint called by ./play_game."""
    return run_app()
