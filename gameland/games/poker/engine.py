"""No-Limit Texas Hold'em state machine, side pots, and showdown settlement."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum

from gameland.core.cards import Card, Deck
from gameland.games.poker.ai import BOT_PERSONALITIES, BotPersonality, choose_bot_action
from gameland.games.poker.evaluator import HandRank, evaluate_hand


class Street(Enum):
    WAITING = "Waiting"
    PREFLOP = "Pre-Flop"
    FLOP = "Flop"
    TURN = "Turn"
    RIVER = "River"
    SHOWDOWN = "Showdown"


@dataclass
class PokerPlayer:
    """Single seat at the Texas Hold'em table."""

    seat: int
    name: str
    stack: int
    is_human: bool = False
    personality: BotPersonality | None = None
    hole_cards: list[Card] = field(default_factory=list)
    current_bet: int = 0
    total_committed: int = 0
    folded: bool = False
    all_in: bool = False
    acted_this_street: bool = False

    @property
    def in_hand(self) -> bool:
        return not self.folded and (self.stack > 0 or self.all_in or self.total_committed > 0)

    def reset_for_hand(self) -> None:
        self.hole_cards = []
        self.current_bet = 0
        self.total_committed = 0
        self.folded = self.stack <= 0
        self.all_in = False
        self.acted_this_street = False


@dataclass(frozen=True)
class PotSlice:
    """A main pot or side pot with eligible non-folded contender seats."""

    amount: int
    eligible_seats: tuple[int, ...]


@dataclass(frozen=True)
class ActionOption:
    """Legal betting options for the current actor."""

    can_fold: bool
    can_check: bool
    call_amount: int
    can_raise: bool
    min_raise_to: int
    max_raise_to: int


@dataclass(frozen=True)
class HandSummary:
    """Outcome summary of a completed poker hand."""

    winners_by_pot: tuple[tuple[int, tuple[str, ...], str], ...]  # (amount, names, reason)
    net_by_seat: dict[int, int]
    revealed_hands: dict[int, HandRank]


def compute_side_pots(players: list[PokerPlayer]) -> list[PotSlice]:
    """Split player commitments into main pot and side pots."""
    contributors = [p for p in players if p.total_committed > 0]
    if not contributors:
        return []

    levels = sorted({p.total_committed for p in contributors})
    pots: list[PotSlice] = []
    prev_level = 0

    for level in levels:
        delta = level - prev_level
        if delta <= 0:
            continue
        slice_amount = sum(delta for p in contributors if p.total_committed >= level)
        eligible = tuple(
            p.seat
            for p in contributors
            if p.total_committed >= level and not p.folded
        )
        if not eligible:
            # All contributors at this tier folded (shouldn't normally happen unless dead money);
            # merge into previous pot if possible.
            if pots:
                last = pots[-1]
                pots[-1] = PotSlice(amount=last.amount + slice_amount, eligible_seats=last.eligible_seats)
        elif pots and pots[-1].eligible_seats == eligible:
            last = pots[-1]
            pots[-1] = PotSlice(amount=last.amount + slice_amount, eligible_seats=eligible)
        else:
            pots.append(PotSlice(amount=slice_amount, eligible_seats=eligible))
        prev_level = level

    return pots


class PokerTable:
    """No-Limit Texas Hold'em cash-game table engine (2-6 players)."""

    def __init__(
        self,
        players: list[PokerPlayer],
        small_blind: int = 5,
        big_blind: int = 10,
        default_rebuy: int = 500,
        auto_rebuy_bots: bool = False,
        rng: random.Random | None = None,
    ) -> None:
        if not (2 <= len(players) <= 6):
            raise ValueError("PokerTable requires 2 to 6 players.")
        if small_blind <= 0 or big_blind < small_blind:
            raise ValueError("Invalid blind structure.")
        self.players = players
        self.small_blind = small_blind
        self.big_blind = big_blind
        self.default_rebuy = default_rebuy
        self.auto_rebuy_bots = auto_rebuy_bots
        self.rng = rng or random.Random()
        self.deck = Deck(rng=self.rng)

        self.dealer_idx = 0
        self.sb_idx = 0
        self.bb_idx = 1
        self.street = Street.WAITING
        self.community_cards: list[Card] = []
        self.current_bet = 0
        self.min_raise = big_blind
        self.actor_idx: int | None = None
        self.hand_number = 0
        self.last_summary: HandSummary | None = None
        self.action_log: list[str] = []
        self._starting_stacks: dict[int, int] = {}

    @classmethod
    def create_vs_bots(
        cls,
        human_stack: int,
        num_bots: int = 4,
        small_blind: int = 5,
        big_blind: int = 10,
        bot_stack: int | None = None,
        rng: random.Random | None = None,
    ) -> PokerTable:
        if not (1 <= num_bots <= 5):
            raise ValueError("num_bots must be between 1 and 5.")
        b_stack = bot_stack if bot_stack is not None else max(human_stack, big_blind * 50)
        players = [PokerPlayer(seat=0, name="You", stack=human_stack, is_human=True)]
        for i in range(num_bots):
            pers = BOT_PERSONALITIES[i % len(BOT_PERSONALITIES)]
            players.append(
                PokerPlayer(
                    seat=i + 1,
                    name=pers.name,
                    stack=b_stack,
                    is_human=False,
                    personality=pers,
                )
            )
        return cls(
            players=players,
            small_blind=small_blind,
            big_blind=big_blind,
            default_rebuy=b_stack,
            rng=rng,
        )

    @property
    def total_pot(self) -> int:
        return sum(p.total_committed for p in self.players)

    @property
    def current_actor(self) -> PokerPlayer | None:
        if self.actor_idx is None:
            return None
        return self.players[self.actor_idx]

    @property
    def is_hand_over(self) -> bool:
        return self.street in (Street.WAITING, Street.SHOWDOWN)

    def _log(self, msg: str) -> None:
        self.action_log.append(msg)
        if len(self.action_log) > 24:
            self.action_log = self.action_log[-24:]

    def rebuy_busted_bots(self) -> list[str]:
        """Automatically rebuy any busted AI bots between hands."""
        rebought: list[str] = []
        for p in self.players:
            if not p.is_human and p.stack <= 0:
                p.stack = self.default_rebuy
                rebought.append(p.name)
        return rebought

    def _active_seat_indices(self) -> list[int]:
        return [i for i, p in enumerate(self.players) if p.stack > 0]

    @property
    def can_start_hand(self) -> bool:
        """Return True if at least 2 funded players remain to play a hand."""
        if self.auto_rebuy_bots:
            return len(self.players) >= 2
        return len(self._active_seat_indices()) >= 2

    def _next_seat_matching(self, start_idx: int, predicate) -> int | None:
        n = len(self.players)
        for offset in range(1, n + 1):
            idx = (start_idx + offset) % n
            if predicate(self.players[idx]):
                return idx
        return None

    def start_hand(self) -> None:
        """Start a new Texas Hold'em hand."""
        if self.auto_rebuy_bots:
            self.rebuy_busted_bots()
        funded = self._active_seat_indices()
        if len(funded) < 2:
            raise RuntimeError("Need at least 2 players with chips to start a hand.")

        self.hand_number += 1
        self.last_summary = None
        self.community_cards = []
        self.action_log = []
        self.deck.reset()

        for p in self.players:
            p.reset_for_hand()
            self._starting_stacks[p.seat] = p.stack

        if self.hand_number > 1:
            nxt_btn = self._next_seat_matching(self.dealer_idx, lambda p: not p.folded)
            if nxt_btn is not None:
                self.dealer_idx = nxt_btn
        else:
            if self.players[self.dealer_idx].folded:
                self.dealer_idx = funded[0]

        # Blind positions (heads-up vs multi-way)
        contenders = [i for i, p in enumerate(self.players) if not p.folded]
        if len(contenders) == 2:
            self.sb_idx = self.dealer_idx
            self.bb_idx = next(i for i in contenders if i != self.dealer_idx)
        else:
            sb = self._next_seat_matching(self.dealer_idx, lambda p: not p.folded)
            assert sb is not None
            bb = self._next_seat_matching(sb, lambda p: not p.folded)
            assert bb is not None
            self.sb_idx = sb
            self.bb_idx = bb

        # Post blinds
        sb_amt = self._post_chips(self.players[self.sb_idx], self.small_blind)
        bb_amt = self._post_chips(self.players[self.bb_idx], self.big_blind)
        self._log(f"{self.players[self.sb_idx].name} posts SB ${sb_amt}")
        self._log(f"{self.players[self.bb_idx].name} posts BB ${bb_amt}")

        self.current_bet = max(self.players[self.sb_idx].current_bet, self.players[self.bb_idx].current_bet)
        self.min_raise = self.big_blind

        # Deal 2 hole cards clockwise from SB
        n = len(self.players)
        for _ in range(2):
            for offset in range(n):
                idx = (self.sb_idx + offset) % n
                if not self.players[idx].folded:
                    self.players[idx].hole_cards.append(self.deck.draw())

        self.street = Street.PREFLOP
        # First to act pre-flop is left of BB (in heads-up, that's SB/dealer)
        self.actor_idx = self._next_seat_matching(
            self.bb_idx, lambda p: not p.folded and not p.all_in
        )
        if self._should_auto_runout():
            self._runout_to_showdown()

    def _post_chips(self, player: PokerPlayer, amount: int) -> int:
        paid = min(amount, player.stack)
        player.stack -= paid
        player.current_bet += paid
        player.total_committed += paid
        if player.stack == 0:
            player.all_in = True
        return paid

    def can_player_raise(self, player: PokerPlayer) -> bool:
        to_call = max(0, self.current_bet - player.current_bet)
        return player.stack > to_call and not player.acted_this_street

    def min_total_bet_for(self, player: PokerPlayer) -> int:
        if self.current_bet == 0:
            return min(player.current_bet + player.stack, self.big_blind)
        return min(player.current_bet + player.stack, self.current_bet + self.min_raise)

    def legal_options(self, player: PokerPlayer | None = None) -> ActionOption:
        p = player or self.current_actor
        if p is None:
            return ActionOption(False, False, 0, False, 0, 0)
        to_call = max(0, self.current_bet - p.current_bet)
        can_check = to_call == 0
        call_amt = min(to_call, p.stack)
        max_to = p.current_bet + p.stack
        can_raise = p.stack > to_call and not p.acted_this_street
        min_to = self.min_total_bet_for(p)
        return ActionOption(
            can_fold=to_call > 0,
            can_check=can_check,
            call_amount=call_amt,
            can_raise=can_raise,
            min_raise_to=min_to,
            max_raise_to=max_to,
        )

    def apply_action(self, action: str, amount: int = 0) -> None:
        """Apply a player's betting action ('fold', 'check', 'call', 'bet', 'raise', 'all_in')."""
        if self.actor_idx is None or self.is_hand_over:
            raise RuntimeError("No active player to act.")

        player = self.players[self.actor_idx]
        act = action.lower()
        to_call = max(0, self.current_bet - player.current_bet)

        if act == "fold":
            player.folded = True
            player.acted_this_street = True
            self._log(f"{player.name} folds")
        elif act == "check":
            if to_call != 0:
                raise ValueError("Cannot check when facing a bet.")
            player.acted_this_street = True
            self._log(f"{player.name} checks")
        elif act == "call":
            paid = self._post_chips(player, to_call)
            player.acted_this_street = True
            suffix = " (All-In)" if player.all_in else ""
            self._log(f"{player.name} calls ${paid}{suffix}")
        elif act in ("bet", "raise", "all_in"):
            if act == "all_in":
                target_total = player.current_bet + player.stack
            else:
                target_total = amount
                max_possible = player.current_bet + player.stack
                if target_total > max_possible:
                    target_total = max_possible
                if target_total < self.min_total_bet_for(player) and target_total < max_possible:
                    raise ValueError(f"Raise to {target_total} is below minimum {self.min_total_bet_for(player)}.")

            added = target_total - player.current_bet
            if added <= 0:
                raise ValueError("Bet/raise must add positive chips.")
            self._post_chips(player, added)
            player.acted_this_street = True

            if player.current_bet > self.current_bet:
                raise_delta = player.current_bet - self.current_bet
                full_raise = raise_delta >= self.min_raise or self.current_bet == 0
                if self.current_bet == 0:
                    self.min_raise = max(self.big_blind, raise_delta)
                elif full_raise:
                    self.min_raise = raise_delta

                prev_bet = self.current_bet
                self.current_bet = player.current_bet
                # Full raise reopens betting for everyone else still able to act
                if full_raise:
                    for other in self.players:
                        if other is not player and not other.folded and not other.all_in:
                            other.acted_this_street = False

                if player.all_in:
                    self._log(f"{player.name} All-In ${player.current_bet}")
                elif prev_bet == 0:
                    self._log(f"{player.name} bets ${player.current_bet}")
                else:
                    self._log(f"{player.name} raises to ${player.current_bet}")
            else:
                suffix = " (All-In)" if player.all_in else ""
                self._log(f"{player.name} calls ${added}{suffix}")
        else:
            raise ValueError(f"Unknown poker action: {action!r}")

        self._advance_after_action()

    def step_bot(self) -> tuple[str, str, int]:
        """Run one AI bot turn and return (bot_name, action, amount)."""
        actor = self.current_actor
        if actor is None or actor.is_human:
            raise RuntimeError("Current actor is not an AI bot.")
        act, amt = choose_bot_action(actor, self, self.rng)
        self.apply_action(act, amt)
        return (actor.name, act, amt)

    def _non_folded_players(self) -> list[PokerPlayer]:
        return [p for p in self.players if not p.folded]

    def _should_auto_runout(self) -> bool:
        live = self._non_folded_players()
        if len(live) <= 1:
            return False
        can_act = [p for p in live if not p.all_in]
        if len(can_act) == 0:
            return True
        if len(can_act) == 1 and can_act[0].current_bet >= self.current_bet and can_act[0].acted_this_street:
            return True
        return False

    def _advance_after_action(self) -> None:
        live = self._non_folded_players()
        if len(live) == 1:
            self._resolve_fold_win(live[0])
            return

        # Find next player needing to act on this street
        assert self.actor_idx is not None
        nxt = self._next_seat_matching(
            self.actor_idx,
            lambda p: (
                not p.folded
                and not p.all_in
                and (not p.acted_this_street or p.current_bet < self.current_bet)
            ),
        )
        if nxt is not None:
            self.actor_idx = nxt
            return

        # Street complete
        if self.street == Street.RIVER:
            self._resolve_showdown()
            return

        self._advance_street()

    def _advance_street(self) -> None:
        for p in self.players:
            p.current_bet = 0
            p.acted_this_street = False
        self.current_bet = 0
        self.min_raise = self.big_blind

        if self.street == Street.PREFLOP:
            self.community_cards.extend(self.deck.draw() for _ in range(3))
            self.street = Street.FLOP
            self._log(f"--- Flop: {' '.join(c.label for c in self.community_cards)} ---")
        elif self.street == Street.FLOP:
            self.community_cards.append(self.deck.draw())
            self.street = Street.TURN
            self._log(f"--- Turn: {self.community_cards[-1].label} ---")
        elif self.street == Street.TURN:
            self.community_cards.append(self.deck.draw())
            self.street = Street.RIVER
            self._log(f"--- River: {self.community_cards[-1].label} ---")

        if self._should_auto_runout():
            self._runout_to_showdown()
            return

        self.actor_idx = self._next_seat_matching(
            self.dealer_idx,
            lambda p: not p.folded and not p.all_in,
        )
        if self.actor_idx is None:
            self._runout_to_showdown()

    def _runout_to_showdown(self) -> None:
        while len(self.community_cards) < 5:
            self.community_cards.append(self.deck.draw())
        self._resolve_showdown()

    def _resolve_fold_win(self, winner: PokerPlayer) -> None:
        pot = self.total_pot
        winner.stack += pot
        self.street = Street.SHOWDOWN
        self.actor_idx = None
        net = {p.seat: p.stack - self._starting_stacks[p.seat] for p in self.players}
        verb = "win" if winner.name == "You" else "wins"
        self._log(f"{winner.name} {verb} ${pot} (uncontested)")
        self.last_summary = HandSummary(
            winners_by_pot=((pot, (winner.name,), "Opponents folded"),),
            net_by_seat=net,
            revealed_hands={},
        )

    def _resolve_showdown(self) -> None:
        self.street = Street.SHOWDOWN
        self.actor_idx = None
        pots = compute_side_pots(self.players)
        live = self._non_folded_players()
        ranks: dict[int, HandRank] = {
            p.seat: evaluate_hand(p.hole_cards + self.community_cards)
            for p in live
        }
        seat_to_idx = {p.seat: idx for idx, p in enumerate(self.players)}
        pot_winners: list[tuple[int, tuple[str, ...], str]] = []

        for pot in pots:
            best_rank = max(ranks[s] for s in pot.eligible_seats)
            winning_seats = [s for s in pot.eligible_seats if ranks[s] == best_rank]
            # Order clockwise from left of dealer for odd chips
            n = len(self.players)
            ordered_winners = sorted(
                winning_seats,
                key=lambda s: (seat_to_idx[s] - self.dealer_idx - 1) % n,
            )
            share, remainder = divmod(pot.amount, len(ordered_winners))
            for i, seat in enumerate(ordered_winners):
                award = share + (1 if i < remainder else 0)
                self.players[seat_to_idx[seat]].stack += award

            names = tuple(self.players[seat_to_idx[s]].name for s in ordered_winners)
            pot_winners.append((pot.amount, names, best_rank.description))
            verb = "win" if (len(ordered_winners) > 1 or names[0] == "You") else "wins"
            self._log(f"{', '.join(names)} {verb} ${pot.amount} ({best_rank.description})")

        net = {p.seat: p.stack - self._starting_stacks[p.seat] for p in self.players}
        self.last_summary = HandSummary(
            winners_by_pot=tuple(pot_winners),
            net_by_seat=net,
            revealed_hands=ranks,
        )
