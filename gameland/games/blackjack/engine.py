"""Blackjack game engine: 6-deck shoe, Hit/Stand/Double/Split/Insurance, S17 dealer."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum

from gameland.core.cards import Card, Rank, Shoe


def card_point_value(card: Card) -> int:
    """Return Blackjack value of a card (Ace = 11 before soft reduction)."""
    if card.rank == Rank.ACE:
        return 11
    if card.rank >= Rank.TEN:
        return 10
    return int(card.rank)


class RoundPhase(Enum):
    IDLE = "idle"
    INSURANCE = "insurance"
    PLAYER_TURN = "player_turn"
    SETTLED = "settled"


@dataclass
class BlackjackHand:
    """Single Blackjack hand (player or dealer)."""

    cards: list[Card] = field(default_factory=list)
    bet: int = 0
    is_split: bool = False
    is_doubled: bool = False
    is_stood: bool = False

    @property
    def best_total(self) -> int:
        total = sum(card_point_value(c) for c in self.cards)
        aces = sum(1 for c in self.cards if c.rank == Rank.ACE)
        while total > 21 and aces > 0:
            total -= 10
            aces -= 1
        return total

    @property
    def is_soft(self) -> bool:
        raw_total = sum(card_point_value(c) for c in self.cards)
        aces = sum(1 for c in self.cards if c.rank == Rank.ACE)
        reduced = 0
        while raw_total > 21 and reduced < aces:
            raw_total -= 10
            reduced += 1
        return (aces - reduced) > 0 and raw_total <= 21

    @property
    def is_blackjack(self) -> bool:
        return len(self.cards) == 2 and self.best_total == 21 and not self.is_split

    @property
    def is_bust(self) -> bool:
        return self.best_total > 21

    @property
    def is_done(self) -> bool:
        return self.is_bust or self.is_stood or self.best_total == 21 or self.is_doubled

    @property
    def can_double(self) -> bool:
        return len(self.cards) == 2 and not self.is_doubled and not self.is_bust

    @property
    def can_split(self) -> bool:
        if len(self.cards) != 2 or self.is_split:
            return False
        return card_point_value(self.cards[0]) == card_point_value(self.cards[1])

    def total_label(self) -> str:
        total = self.best_total
        if self.is_blackjack:
            return "21 (BJ!)"
        if self.is_bust:
            return f"{total} (BUST)"
        if self.is_soft:
            return f"{total - 10}/{total}"
        return str(total)


@dataclass(frozen=True)
class HandSettlement:
    """Settlement summary for one player hand."""

    hand_index: int
    wagered: int
    returned: int
    outcome: str  # "blackjack", "win", "push", "loss", "bust"


@dataclass(frozen=True)
class RoundSettlement:
    """Full settlement across all player hands and optional insurance bet."""

    hands: tuple[HandSettlement, ...]
    insurance_wagered: int
    insurance_returned: int
    total_wagered: int
    total_returned: int
    summary: str


class BlackjackEngine:
    """Stateful single-table Blackjack engine with S17 dealer and 3:2 Blackjack."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self.shoe = Shoe(num_decks=6, reshuffle_threshold=0.25, rng=rng)
        self.phase = RoundPhase.IDLE
        self.dealer_hand = BlackjackHand()
        self.player_hands: list[BlackjackHand] = []
        self.active_hand_idx = 0
        self.insurance_bet = 0
        self.last_reshuffled = False
        self.settlement: RoundSettlement | None = None

    @property
    def active_hand(self) -> BlackjackHand:
        return self.player_hands[self.active_hand_idx]

    @property
    def dealer_upcard(self) -> Card | None:
        return self.dealer_hand.cards[0] if self.dealer_hand.cards else None

    @property
    def can_split_active(self) -> bool:
        return (
            self.phase == RoundPhase.PLAYER_TURN
            and len(self.player_hands) == 1
            and self.active_hand.can_split
        )

    @property
    def can_double_active(self) -> bool:
        return self.phase == RoundPhase.PLAYER_TURN and self.active_hand.can_double

    def start_round(self, bet: int) -> None:
        """Deal a new round of Blackjack."""
        if bet <= 0:
            raise ValueError("Bet must be positive.")

        self.last_reshuffled = False
        if self.shoe.needs_reshuffle:
            self.shoe.reshuffle()
            self.last_reshuffled = True

        self.insurance_bet = 0
        self.settlement = None
        self.active_hand_idx = 0

        p_cards = [self.shoe.draw(), self.shoe.draw()]
        d_cards = [self.shoe.draw(), self.shoe.draw()]
        self.player_hands = [BlackjackHand(cards=p_cards, bet=bet)]
        self.dealer_hand = BlackjackHand(cards=d_cards)

        if self.dealer_upcard is not None and self.dealer_upcard.rank == Rank.ACE:
            self.phase = RoundPhase.INSURANCE
            return

        self._check_initial_blackjack_or_advance()

    def take_insurance(self, amount: int) -> None:
        """Place insurance side bet up to half of main bet and resolve dealer peek."""
        if self.phase != RoundPhase.INSURANCE:
            raise RuntimeError("Insurance is not currently offered.")
        max_ins = self.player_hands[0].bet // 2
        if amount <= 0 or amount > max_ins:
            raise ValueError(f"Insurance must be between 1 and {max_ins}.")
        self.insurance_bet = amount
        self._check_initial_blackjack_or_advance()

    def decline_insurance(self) -> None:
        """Decline insurance and resolve dealer peek."""
        if self.phase != RoundPhase.INSURANCE:
            raise RuntimeError("Insurance is not currently offered.")
        self.insurance_bet = 0
        self._check_initial_blackjack_or_advance()

    def _check_initial_blackjack_or_advance(self) -> None:
        player_bj = self.player_hands[0].is_blackjack
        dealer_bj = self.dealer_hand.is_blackjack
        if dealer_bj or player_bj:
            self.phase = RoundPhase.SETTLED
            self.settlement = self._compute_settlement()
        else:
            self.phase = RoundPhase.PLAYER_TURN

    def hit(self) -> Card:
        """Draw one card onto the active hand."""
        if self.phase != RoundPhase.PLAYER_TURN:
            raise RuntimeError("Cannot hit outside player turn.")
        card = self.shoe.draw()
        self.active_hand.cards.append(card)
        if self.active_hand.is_done:
            self._advance_hand_or_resolve()
        return card

    def stand(self) -> None:
        """Stand on the active hand."""
        if self.phase != RoundPhase.PLAYER_TURN:
            raise RuntimeError("Cannot stand outside player turn.")
        self.active_hand.is_stood = True
        self._advance_hand_or_resolve()

    def double_down(self) -> Card:
        """Double wager on active 2-card hand, draw exactly 1 card, and stand."""
        if not self.can_double_active:
            raise RuntimeError("Cannot double down on the active hand.")
        hand = self.active_hand
        hand.bet *= 2
        hand.is_doubled = True
        card = self.shoe.draw()
        hand.cards.append(card)
        hand.is_stood = True
        self._advance_hand_or_resolve()
        return card

    def split(self) -> None:
        """Split a pair into two independent hands, each receiving a second card."""
        if not self.can_split_active:
            raise RuntimeError("Cannot split the active hand.")
        orig = self.player_hands[0]
        c1, c2 = orig.cards
        h1 = BlackjackHand(cards=[c1, self.shoe.draw()], bet=orig.bet, is_split=True)
        h2 = BlackjackHand(cards=[c2, self.shoe.draw()], bet=orig.bet, is_split=True)
        self.player_hands = [h1, h2]
        self.active_hand_idx = 0
        # Standard rule: split Aces receive one card each and automatically stand
        if c1.rank == Rank.ACE and c2.rank == Rank.ACE:
            h1.is_stood = True
            h2.is_stood = True
            self.resolve_dealer()
            return
        if h1.is_done:
            self._advance_hand_or_resolve()

    def _advance_hand_or_resolve(self) -> None:
        while self.active_hand_idx < len(self.player_hands) - 1:
            self.active_hand_idx += 1
            if not self.active_hand.is_done:
                return
        self.resolve_dealer()

    def resolve_dealer(self) -> None:
        """Play out the dealer hand (S17: stand on all 17s) and settle all hands."""
        any_live = any(not h.is_bust for h in self.player_hands)
        if any_live:
            while self.dealer_hand.best_total < 17:
                self.dealer_hand.cards.append(self.shoe.draw())
        self.phase = RoundPhase.SETTLED
        self.settlement = self._compute_settlement()

    def _compute_settlement(self) -> RoundSettlement:
        dealer_bj = self.dealer_hand.is_blackjack
        dealer_bust = self.dealer_hand.is_bust
        dealer_total = self.dealer_hand.best_total

        hand_results: list[HandSettlement] = []
        total_wagered = self.insurance_bet
        ins_returned = self.insurance_bet * 3 if (self.insurance_bet > 0 and dealer_bj) else 0
        total_returned = ins_returned

        for idx, hand in enumerate(self.player_hands):
            total_wagered += hand.bet
            if hand.is_bust:
                outcome = "bust"
                returned = 0
            elif hand.is_blackjack and dealer_bj:
                outcome = "push"
                returned = hand.bet
            elif hand.is_blackjack:
                outcome = "blackjack"
                returned = hand.bet + (hand.bet * 3) // 2
            elif dealer_bj:
                outcome = "loss"
                returned = 0
            elif dealer_bust or hand.best_total > dealer_total:
                outcome = "win"
                returned = hand.bet * 2
            elif hand.best_total == dealer_total:
                outcome = "push"
                returned = hand.bet
            else:
                outcome = "loss"
                returned = 0

            total_returned += returned
            hand_results.append(
                HandSettlement(
                    hand_index=idx,
                    wagered=hand.bet,
                    returned=returned,
                    outcome=outcome,
                )
            )

        net = total_returned - total_wagered
        if len(hand_results) == 1:
            only = hand_results[0]
            if only.outcome == "blackjack":
                summary = f"BLACKJACK! Paid 3:2 -> +${net:,}"
            elif only.outcome == "win":
                summary = f"You win! +${net:,}"
            elif only.outcome == "push":
                summary = "Push — bet returned."
            elif only.outcome == "bust":
                summary = f"Bust! Lost ${only.wagered:,}."
            else:
                summary = f"Dealer wins. Lost ${only.wagered:,}."
            if self.insurance_bet > 0:
                if dealer_bj:
                    summary += f" (Insurance paid +${ins_returned - self.insurance_bet:,})"
                else:
                    summary += " (Insurance lost)"
        else:
            if net > 0:
                summary = f"Split settled: Net +${net:,}!"
            elif net < 0:
                summary = f"Split settled: Net -${abs(net):,}."
            else:
                summary = "Split settled: Break even (Push)."

        return RoundSettlement(
            hands=tuple(hand_results),
            insurance_wagered=self.insurance_bet,
            insurance_returned=ins_returned,
            total_wagered=total_wagered,
            total_returned=total_returned,
            summary=summary,
        )
