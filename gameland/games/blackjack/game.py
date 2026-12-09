"""Rich terminal UI for Gameland Blackjack (bounded to 75x35)."""

from __future__ import annotations

from rich.align import Align
from rich.box import ROUNDED
from rich.console import Console, RenderableType
from rich.panel import Panel
from rich.text import Text

from gameland.core.bankroll import BankrollManager
from gameland.core.cards import render_cards
from gameland.core.game import BaseGame, GameMetadata, registry
from gameland.core.ui import (
    VIEWPORT_WIDTH,
    prompt_choice,
    prompt_int,
    render_header,
    render_screen,
)
from gameland.games.blackjack.engine import BlackjackEngine, RoundPhase


def build_table_view(
    engine: BlackjackEngine,
    balance: int,
    message: str,
    message_style: str = "white",
    controls_hint: str = "",
) -> list[RenderableType]:
    """Build all Blackjack table renderables strictly within 75x35."""
    reveal = engine.phase == RoundPhase.SETTLED
    is_split = len(engine.player_hands) > 1
    max_cards = max([len(engine.dealer_hand.cards)] + [len(h.cards) for h in engine.player_hands] + [0])
    use_compact = is_split or max_cards > 7

    items: list[RenderableType] = [
        render_header("Blackjack (6-Deck S17, BJ 3:2)", balance),
    ]

    # Dealer panel
    if engine.dealer_hand.cards:
        if reveal:
            d_cards = engine.dealer_hand.cards
            d_title = f"Dealer [{engine.dealer_hand.total_label()}]"
        else:
            d_cards = [engine.dealer_hand.cards[0], None]
            up = engine.dealer_hand.cards[0]
            d_title = f"Dealer [Showing {up.label}]"
        dealer_panel = Panel(
            Align.center(render_cards(d_cards, compact=use_compact)),
            title=f"[bold yellow]{d_title}[/bold yellow]",
            box=ROUNDED,
            border_style="yellow",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        )
    else:
        dealer_panel = Panel(
            Align.center(Text("Waiting for bet...", style="dim")),
            title="[bold yellow]Dealer[/bold yellow]",
            box=ROUNDED,
            border_style="yellow",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        )
    items.append(dealer_panel)

    # Player hand(s)
    if engine.player_hands:
        for idx, hand in enumerate(engine.player_hands):
            active_tag = (
                " *"
                if (engine.phase == RoundPhase.PLAYER_TURN and idx == engine.active_hand_idx and is_split)
                else ""
            )
            prefix = f"Hand {idx + 1}" if is_split else "Your Hand"
            title = f"{prefix}{active_tag} [{hand.total_label()}] - Bet: ${hand.bet:,}"
            border = (
                "bright_green"
                if (engine.phase == RoundPhase.PLAYER_TURN and idx == engine.active_hand_idx)
                else "green"
            )
            items.append(
                Panel(
                    Align.center(render_cards(hand.cards, compact=use_compact)),
                    title=f"[bold {border}]{title}[/bold {border}]",
                    box=ROUNDED,
                    border_style=border,
                    width=VIEWPORT_WIDTH,
                    padding=(0, 1),
                )
            )
    else:
        items.append(
            Panel(
                Align.center(Text("Place your bet to deal cards.", style="dim")),
                title="[bold green]Your Hand[/bold green]",
                box=ROUNDED,
                border_style="green",
                width=VIEWPORT_WIDTH,
                padding=(0, 1),
            )
        )

    items.append(
        Panel(
            Text(message, style=message_style, justify="center"),
            border_style="blue",
            width=VIEWPORT_WIDTH,
            padding=(0, 1),
        )
    )
    if controls_hint:
        items.append(Align.center(Text(controls_hint, style="dim")))
    return items


@registry.register
class BlackjackGame(BaseGame):
    """Interactive Blackjack game with Split, Double Down, and Insurance."""

    metadata = GameMetadata(
        id="blackjack",
        name="Blackjack",
        tagline="6-deck Vegas S17 rules, 3:2 Blackjack, Double & Split",
        description="Beat the dealer to 21 without busting. Blackjack pays 3:2.",
        min_bet=10,
    )

    def play(self, console: Console, bankroll: BankrollManager) -> None:
        engine = BlackjackEngine()
        last_bet = min(25, bankroll.balance) if bankroll.balance >= self.metadata.min_bet else self.metadata.min_bet

        while True:
            if bankroll.balance < self.metadata.min_bet:
                if bankroll.can_refill:
                    msg = "You are out of chips! Press [R] for a free $1,000 refill or [Q] to exit."
                    hint = "[R] Free $1,000 Refill  [Q] Lobby"
                    opts = ["r", "q"]
                else:
                    msg = "Insufficient wallet chips! Withdraw from Bank or return to Lobby."
                    hint = "[Q] Lobby"
                    opts = ["q"]
                render_screen(
                    console,
                    build_table_view(engine, bankroll.balance, msg, "bold red", hint),
                    reserve_prompt_lines=2,
                )
                choice = prompt_choice(console, "Action>", opts)
                if choice == "q":
                    return
                bankroll.refill_if_broke()
                last_bet = 25
                continue

            # Betting prompt
            max_cap = bankroll.max_blackjack_bet()
            max_bet = min(bankroll.balance, max_cap) if max_cap is not None else bankroll.balance
            default_bet = min(last_bet, max_bet)
            lock_note = f" (High-stakes locked: max ${max_cap})" if max_cap is not None else ""
            render_screen(
                console,
                build_table_view(
                    engine,
                    bankroll.balance,
                    f"Place bet (${self.metadata.min_bet}-${max_bet:,}){lock_note} or 0 to leave.",
                    "bold cyan",
                    f"[Enter] Bet ${default_bet:,}  [0] Leave Table",
                ),
                reserve_prompt_lines=2,
            )
            bet = self._prompt_bet(console, max_bet, default_bet)
            if bet == 0:
                return

            last_bet = bet
            bankroll.debit(bet)
            engine.start_round(bet)

            # Insurance offer when dealer shows Ace
            if engine.phase == RoundPhase.INSURANCE:
                max_ins = min(bet // 2, bankroll.balance)
                if max_ins > 0:
                    render_screen(
                        console,
                        build_table_view(
                            engine,
                            bankroll.balance,
                            f"Dealer shows an Ace! Take Insurance (up to ${max_ins:,}, pays 2:1)?",
                            "bold yellow",
                            "[Y] Take Insurance  [N] Decline",
                        ),
                        reserve_prompt_lines=2,
                    )
                    ins_choice = prompt_choice(console, "Insurance (y/n)>", ["y", "n"], default="n")
                    if ins_choice == "y":
                        ins_amt = prompt_int(
                            console,
                            f"Insurance amount (1-{max_ins}):",
                            min_val=1,
                            max_val=max_ins,
                            default=max_ins,
                        )
                        bankroll.debit(ins_amt)
                        engine.take_insurance(ins_amt)
                    else:
                        engine.decline_insurance()
                else:
                    engine.decline_insurance()

            # Player action loop
            while engine.phase == RoundPhase.PLAYER_TURN:
                hand = engine.active_hand
                actions = ["h", "s"]
                hints = ["[H] Hit", "[S] Stand"]
                if engine.can_double_active and bankroll.balance >= hand.bet:
                    actions.append("d")
                    hints.append("[D] Double")
                if engine.can_split_active and bankroll.balance >= hand.bet:
                    actions.append("p")
                    hints.append("[P] Split")

                render_screen(
                    console,
                    build_table_view(
                        engine,
                        bankroll.balance,
                        "Choose your action.",
                        "white",
                        "  ".join(hints),
                    ),
                    reserve_prompt_lines=2,
                )
                act = prompt_choice(console, "Move>", actions)
                if act == "h":
                    engine.hit()
                elif act == "s":
                    engine.stand()
                elif act == "d":
                    bankroll.debit(hand.bet)
                    engine.double_down()
                elif act == "p":
                    bankroll.debit(hand.bet)
                    engine.split()

            # Settled
            settlement = engine.settlement
            assert settlement is not None
            if settlement.total_returned > 0:
                bankroll.credit(settlement.total_returned)
            bankroll.record_round(
                self.metadata.id,
                wagered=settlement.total_wagered,
                returned=settlement.total_returned,
            )
            net = settlement.total_returned - settlement.total_wagered
            msg_style = "bold bright_green" if net > 0 else ("cyan" if net == 0 else "red")
            if engine.last_reshuffled:
                summary = f"{settlement.summary} (Shoe reshuffled)"
            else:
                summary = settlement.summary

            render_screen(
                console,
                build_table_view(
                    engine,
                    bankroll.balance,
                    summary,
                    msg_style,
                    "[Enter] Next Hand  [Q] Lobby",
                ),
                reserve_prompt_lines=2,
            )
            nxt = prompt_choice(console, "Next>", ["", "q"], default="")
            if nxt == "q":
                return

    def _prompt_bet(self, console: Console, balance: int, default_bet: int) -> int:
        while True:
            raw = console.input(
                f"[bold cyan]Bet (${self.metadata.min_bet}-{balance:,}, 0=Quit) [{default_bet}]:[/bold cyan] "
            ).strip()
            if not raw:
                return default_bet
            try:
                val = int(raw)
            except ValueError:
                console.print("[red]Enter a valid chip amount or 0 to quit.[/red]")
                continue
            if val == 0:
                return 0
            if self.metadata.min_bet <= val <= balance:
                return val
            console.print(f"[red]Bet must be between ${self.metadata.min_bet} and ${balance:,}.[/red]")
