"""Rich terminal UI for Gameland Bank & Loans (bounded to 75x35)."""

from __future__ import annotations

from rich.align import Align
from rich.box import ROUNDED
from rich.console import Console, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from gameland.core.bankroll import (
    BANK_DAILY_RATE,
    DAILY_ALLOWANCE_AMOUNT,
    LOAN_DAILY_RATE,
    LOAN_TERM_DAYS,
    MAX_LOAN_PRINCIPAL,
    RESTRICTED_BLACKJACK_MAX_BET,
    RESTRICTED_SLOTS_MAX_BET,
    BankrollManager,
)
from gameland.core.ui import (
    VIEWPORT_WIDTH,
    prompt_choice,
    prompt_int,
    render_header,
    render_screen,
)


def build_bank_screen(
    bankroll: BankrollManager,
    message: str = "Manage savings (+5%/day) and loans (+15%/day).",
    message_style: str = "white",
) -> list[RenderableType]:
    """Build the Bank & Loans screen within 75x35."""
    acct_tbl = Table(box=None, show_header=False, expand=True, padding=(0, 1))
    acct_tbl.add_column("Item", width=23, style="bold cyan", no_wrap=True)
    acct_tbl.add_column("Value", no_wrap=True)

    acct_tbl.add_row("Wallet (Playable)", f"[bold bright_green]${bankroll.balance:,}[/bold bright_green]")
    acct_tbl.add_row(
        f"Bank Savings ({int(BANK_DAILY_RATE * 100)}%/day)",
        f"[bold cyan]${bankroll.bank_balance:,}[/bold cyan]",
    )

    if bankroll.loan_balance > 0:
        days_left = bankroll.loan_days_remaining()
        due_str = bankroll.profile.loan_due_date or "Unknown"
        days_str = f"{days_left}d left" if days_left is not None else "active"
        loan_val = f"[bold yellow]${bankroll.loan_balance:,}[/bold yellow] [dim](Due {due_str}, {days_str})[/dim]"
    else:
        loan_val = "[dim]$0 (None)[/dim]"
    acct_tbl.add_row(f"Active Loan ({int(LOAN_DAILY_RATE * 100)}%/day)", loan_val)

    if bankroll.is_high_stakes_restricted:
        status_val = (
            f"[bold red]${bankroll.arrears_balance:,} ARREARS - HIGH-STAKES LOCKED[/bold red]"
        )
    else:
        avail = bankroll.max_additional_loan()
        status_val = f"[green]CLEAR[/green] [dim](Borrowable: ${avail:,} / ${MAX_LOAN_PRINCIPAL:,})[/dim]"
    acct_tbl.add_row("Credit Status", status_val)
    allow_val = (
        f"[bold bright_green]Ready (+${DAILY_ALLOWANCE_AMOUNT:,})[/bold bright_green]"
        if bankroll.can_claim_daily_allowance()
        else "[dim]Claimed today[/dim]"
    )
    acct_tbl.add_row("Daily Allowance", allow_val)

    terms_text = Text()
    terms_text.append(
        f"Bank Interest: +{int(BANK_DAILY_RATE * 100)}%/day   "
        f"Loan Interest: +{int(LOAN_DAILY_RATE * 100)}%/day ({LOAN_TERM_DAYS}-day term)\n",
        style="white",
    )
    terms_text.append(
        "Overdue Loan: Bank seizes savings + wallet; remaining debt enters arrears.\n",
        style="yellow",
    )
    terms_text.append(
        f"High-Stakes Lock: Poker $5/$10 max | BJ ${RESTRICTED_BLACKJACK_MAX_BET} max | "
        f"Slots ${RESTRICTED_SLOTS_MAX_BET} max",
        style="dim",
    )

    controls = "[D] Deposit  [W] Withdraw  [L] Loan  [P] Pay  [A] Allowance  [Q] Lobby"

    return [
        render_header("Bank & Loans", bankroll.balance),
        Panel(
            acct_tbl,
            title="[bold cyan]Account Overview[/bold cyan]",
            box=ROUNDED,
            border_style="cyan",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        ),
        Panel(
            terms_text,
            title="[bold yellow]Rates & Terms[/bold yellow]",
            box=ROUNDED,
            border_style="yellow",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        ),
        Panel(
            Text(message, style=message_style, justify="center"),
            border_style="blue",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        ),
        Align.center(Text(controls, style="dim")),
    ]


def run_bank_loop(console: Console, bankroll: BankrollManager) -> None:
    """Interactive loop for the Gameland Bank & Loans screen."""
    message = "Welcome to Gameland Bank! Earn 5%/day on deposits."
    message_style = "white"
    if bankroll.is_high_stakes_restricted:
        message = f"Pay ${bankroll.arrears_balance:,} arrears to unlock high-stakes games."
        message_style = "bold red"

    while True:
        render_screen(
            console,
            build_bank_screen(bankroll, message=message, message_style=message_style),
            reserve_prompt_lines=2,
        )
        choice = prompt_choice(console, "Bank>", ["d", "w", "l", "p", "a", "q"], default="q")
        if choice == "q":
            return

        if choice == "a":
            granted = bankroll.claim_daily_allowance()
            if granted > 0:
                message = f"Claimed daily allowance: +${granted:,}! Wallet: ${bankroll.balance:,}"
                message_style = "bold bright_green"
            else:
                message = "Daily allowance already claimed today. Come back tomorrow!"
                message_style = "yellow"
            continue

        if choice == "d":
            if bankroll.balance <= 0:
                message = "No wallet chips available to deposit."
                message_style = "yellow"
                continue
            amt = prompt_int(
                console,
                f"Deposit amount (1-{bankroll.balance:,}, 0=Cancel):",
                0,
                bankroll.balance,
                default=0,
            )
            if amt == 0:
                message = "Deposit cancelled."
                message_style = "dim"
                continue
            bankroll.deposit_to_bank(amt)
            message = f"Deposited ${amt:,}. Savings: ${bankroll.bank_balance:,}"
            message_style = "bold bright_green"

        elif choice == "w":
            if bankroll.bank_balance <= 0:
                message = "Your bank savings balance is $0."
                message_style = "yellow"
                continue
            amt = prompt_int(
                console,
                f"Withdraw amount (1-{bankroll.bank_balance:,}, 0=Cancel):",
                0,
                bankroll.bank_balance,
                default=0,
            )
            if amt == 0:
                message = "Withdrawal cancelled."
                message_style = "dim"
                continue
            bankroll.withdraw_from_bank(amt)
            message = f"Withdrew ${amt:,}. Wallet: ${bankroll.balance:,}"
            message_style = "bold bright_green"

        elif choice == "l":
            if bankroll.is_high_stakes_restricted:
                message = f"Loans blocked until ${bankroll.arrears_balance:,} arrears are paid."
                message_style = "bold red"
                continue
            avail = bankroll.max_additional_loan()
            if avail <= 0:
                message = f"Max loan limit (${MAX_LOAN_PRINCIPAL:,}) already reached."
                message_style = "yellow"
                continue
            amt = prompt_int(
                console,
                f"Loan amount (1-{avail:,}, 0=Cancel):",
                0,
                avail,
                default=0,
            )
            if amt == 0:
                message = "Loan cancelled."
                message_style = "dim"
                continue
            bankroll.take_loan(amt)
            message = (
                f"Borrowed ${amt:,}! Due {bankroll.profile.loan_due_date} "
                f"({int(LOAN_DAILY_RATE * 100)}%/day)."
            )
            message_style = "bold yellow"

        elif choice == "p":
            debt = bankroll.total_debt
            if debt <= 0:
                message = "You have no active loan or arrears to repay."
                message_style = "cyan"
                continue
            if bankroll.balance <= 0:
                message = "No wallet chips to make a payment. Withdraw savings or earn chips."
                message_style = "yellow"
                continue
            max_pay = min(bankroll.balance, debt)
            amt = prompt_int(
                console,
                f"Pay debt (1-{max_pay:,}, 0=Cancel) [{max_pay}]:",
                0,
                max_pay,
                default=max_pay,
            )
            if amt == 0:
                message = "Payment cancelled."
                message_style = "dim"
                continue
            paid = bankroll.repay_debt(amt)
            if bankroll.total_debt == 0:
                message = f"Paid ${paid:,}! Debt cleared — all stakes unlocked."
                message_style = "bold bright_green"
            else:
                message = f"Paid ${paid:,}. Remaining debt: ${bankroll.total_debt:,}"
                message_style = "bold cyan"
