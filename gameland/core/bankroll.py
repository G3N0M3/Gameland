"""Persistent bankroll, bank savings, loans, daily interest, and stats management."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

DEFAULT_STARTING_CHIPS = 1000
DAILY_ALLOWANCE_AMOUNT = 200
DEFAULT_PROFILE_PATH = Path(__file__).resolve().parents[2] / "data" / "profile.json"

BANK_DAILY_RATE = 0.05
LOAN_DAILY_RATE = 0.15
LOAN_TERM_DAYS = 7
MAX_LOAN_PRINCIPAL = 2000

RESTRICTED_BLACKJACK_MAX_BET = 50
RESTRICTED_SLOTS_MAX_BET = 25


@dataclass
class GameStats:
    """Per-game cumulative statistics."""

    rounds_played: int = 0
    wins: int = 0
    losses: int = 0
    pushes: int = 0
    total_wagered: int = 0
    total_won: int = 0
    biggest_win: int = 0

    @property
    def net_profit(self) -> int:
        return self.total_won - self.total_wagered

    @classmethod
    def from_dict(cls, data: dict) -> GameStats:
        return cls(
            rounds_played=int(data.get("rounds_played", 0)),
            wins=int(data.get("wins", 0)),
            losses=int(data.get("losses", 0)),
            pushes=int(data.get("pushes", 0)),
            total_wagered=int(data.get("total_wagered", 0)),
            total_won=int(data.get("total_won", 0)),
            biggest_win=int(data.get("biggest_win", 0)),
        )


@dataclass(frozen=True)
class DailyUpdateReport:
    """Summary of daily bank interest, loan interest, and overdue seizure."""

    days_elapsed: int = 0
    bank_interest_earned: int = 0
    loan_interest_added: int = 0
    loan_seized: bool = False
    seized_from_bank: int = 0
    seized_from_wallet: int = 0
    arrears_added: int = 0

    @property
    def has_activity(self) -> bool:
        return (
            self.bank_interest_earned > 0
            or self.loan_interest_added > 0
            or self.loan_seized
        )

    def summary_line(self) -> str:
        parts: list[str] = []
        if self.bank_interest_earned > 0:
            parts.append(f"+${self.bank_interest_earned:,} bank interest")
        if self.loan_interest_added > 0:
            parts.append(f"+${self.loan_interest_added:,} loan interest")
        if self.loan_seized:
            total_seized = self.seized_from_bank + self.seized_from_wallet
            seize_msg = f"OVERDUE LOAN: seized ${total_seized:,}"
            if self.arrears_added > 0:
                seize_msg += f" (${self.arrears_added:,} arrears; high-stakes locked)"
            parts.append(seize_msg)
        return " | ".join(parts)


@dataclass
class PlayerProfile:
    """Persistent player wallet, bank account, loan, and per-game stats."""

    balance: int = DEFAULT_STARTING_CHIPS
    bank_balance: int = 0
    loan_balance: int = 0
    loan_taken_date: str | None = None
    loan_due_date: str | None = None
    arrears_balance: int = 0
    last_interest_date: str | None = None
    last_allowance_date: str | None = None
    refills_used: int = 0
    games: dict[str, GameStats] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "balance": self.balance,
            "bank_balance": self.bank_balance,
            "loan_balance": self.loan_balance,
            "loan_taken_date": self.loan_taken_date,
            "loan_due_date": self.loan_due_date,
            "arrears_balance": self.arrears_balance,
            "last_interest_date": self.last_interest_date,
            "last_allowance_date": self.last_allowance_date,
            "refills_used": self.refills_used,
            "games": {gid: asdict(stats) for gid, stats in self.games.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> PlayerProfile:
        balance = max(0, int(data.get("balance", DEFAULT_STARTING_CHIPS)))
        bank_balance = max(0, int(data.get("bank_balance", 0)))
        loan_balance = max(0, int(data.get("loan_balance", 0)))
        arrears_balance = max(0, int(data.get("arrears_balance", 0)))
        loan_taken_date = data.get("loan_taken_date")
        loan_due_date = data.get("loan_due_date")
        last_interest_date = data.get("last_interest_date")
        last_allowance_date = data.get("last_allowance_date")
        refills_used = max(0, int(data.get("refills_used", 0)))
        raw_games = data.get("games", {})
        games: dict[str, GameStats] = {}
        if isinstance(raw_games, dict):
            for gid, gdata in raw_games.items():
                if isinstance(gdata, dict):
                    games[str(gid)] = GameStats.from_dict(gdata)
        if loan_balance == 0:
            loan_taken_date = None
            loan_due_date = None
        return cls(
            balance=balance,
            bank_balance=bank_balance,
            loan_balance=loan_balance,
            loan_taken_date=str(loan_taken_date) if loan_taken_date else None,
            loan_due_date=str(loan_due_date) if loan_due_date else None,
            arrears_balance=arrears_balance,
            last_interest_date=str(last_interest_date) if last_interest_date else None,
            last_allowance_date=str(last_allowance_date) if last_allowance_date else None,
            refills_used=refills_used,
            games=games,
        )


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


class BankrollManager:
    """Manages shared player chips, bank deposits, loans, and atomic JSON persistence."""

    def __init__(
        self,
        path: Path | str = DEFAULT_PROFILE_PATH,
        today_fn: Callable[[], date] | None = None,
    ) -> None:
        self.path = Path(path)
        self._today_fn = today_fn or date.today
        self.profile = self._load()
        self.last_daily_report = self.sync_daily()

    @property
    def balance(self) -> int:
        return self.profile.balance

    @property
    def bank_balance(self) -> int:
        return self.profile.bank_balance

    @property
    def loan_balance(self) -> int:
        return self.profile.loan_balance

    @property
    def arrears_balance(self) -> int:
        return self.profile.arrears_balance

    @property
    def total_debt(self) -> int:
        return self.profile.loan_balance + self.profile.arrears_balance

    @property
    def is_high_stakes_restricted(self) -> bool:
        return self.profile.arrears_balance > 0

    @property
    def can_refill(self) -> bool:
        return self.profile.balance == 0 and self.profile.bank_balance == 0

    def loan_days_remaining(self, today: date | None = None) -> int | None:
        """Return remaining days until loan due date, or None if no active loan."""
        if self.profile.loan_balance <= 0:
            return None
        due = _parse_iso_date(self.profile.loan_due_date)
        if due is None:
            return None
        ref = today or self._today_fn()
        return max(0, (due - ref).days)

    def max_additional_loan(self) -> int:
        """Maximum additional principal the player can borrow right now."""
        if self.is_high_stakes_restricted:
            return 0
        return max(0, MAX_LOAN_PRINCIPAL - self.profile.loan_balance)

    def max_blackjack_bet(self) -> int | None:
        return RESTRICTED_BLACKJACK_MAX_BET if self.is_high_stakes_restricted else None

    def max_slots_bet(self) -> int | None:
        return RESTRICTED_SLOTS_MAX_BET if self.is_high_stakes_restricted else None

    def allowed_poker_stakes(self) -> tuple[str, ...]:
        return ("1",) if self.is_high_stakes_restricted else ("1", "2", "3")

    def _load(self) -> PlayerProfile:
        if not self.path.exists():
            return PlayerProfile()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return PlayerProfile.from_dict(raw)
        except (OSError, ValueError, TypeError):
            pass
        return PlayerProfile()

    def save(self) -> None:
        """Atomically persist the profile JSON to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.profile.to_dict(), indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.path.parent),
            prefix=".profile_",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def sync_daily(self, today: date | None = None) -> DailyUpdateReport:
        """Accrue daily bank/loan interest and seize overdue loans."""
        current_day = today or self._today_fn()
        last_day = _parse_iso_date(self.profile.last_interest_date)

        if last_day is None:
            self.profile.last_interest_date = current_day.isoformat()
            if self.path.exists():
                self.save()
            return DailyUpdateReport()

        if current_day <= last_day:
            return DailyUpdateReport()

        days_elapsed = (current_day - last_day).days
        bank_interest_total = 0
        loan_interest_total = 0
        loan_seized = False
        seized_bank_total = 0
        seized_wallet_total = 0
        arrears_added = 0

        due_day = _parse_iso_date(self.profile.loan_due_date)

        for offset in range(1, days_elapsed + 1):
            day = last_day + timedelta(days=offset)

            if self.profile.bank_balance > 0:
                gain = int(round(self.profile.bank_balance * BANK_DAILY_RATE))
                if gain > 0:
                    self.profile.bank_balance += gain
                    bank_interest_total += gain

            if self.profile.loan_balance > 0:
                charge = max(1, int(round(self.profile.loan_balance * LOAN_DAILY_RATE)))
                self.profile.loan_balance += charge
                loan_interest_total += charge

                if due_day is not None and day >= due_day:
                    owed = self.profile.loan_balance
                    from_bank = min(self.profile.bank_balance, owed)
                    self.profile.bank_balance -= from_bank
                    owed -= from_bank

                    from_wallet = min(self.profile.balance, owed)
                    self.profile.balance -= from_wallet
                    owed -= from_wallet

                    seized_bank_total += from_bank
                    seized_wallet_total += from_wallet
                    if owed > 0:
                        self.profile.arrears_balance += owed
                        arrears_added += owed

                    self.profile.loan_balance = 0
                    self.profile.loan_taken_date = None
                    self.profile.loan_due_date = None
                    due_day = None
                    loan_seized = True

        self.profile.last_interest_date = current_day.isoformat()
        self.save()
        return DailyUpdateReport(
            days_elapsed=days_elapsed,
            bank_interest_earned=bank_interest_total,
            loan_interest_added=loan_interest_total,
            loan_seized=loan_seized,
            seized_from_bank=seized_bank_total,
            seized_from_wallet=seized_wallet_total,
            arrears_added=arrears_added,
        )

    def deposit_to_bank(self, amount: int) -> int:
        """Move chips from wallet into interest-bearing bank savings."""
        if amount <= 0:
            raise ValueError("Deposit amount must be positive.")
        if amount > self.profile.balance:
            raise ValueError(
                f"Insufficient wallet chips: tried to deposit {amount}, have {self.profile.balance}."
            )
        self.profile.balance -= amount
        self.profile.bank_balance += amount
        if self.profile.last_interest_date is None:
            self.profile.last_interest_date = self._today_fn().isoformat()
        self.save()
        return self.profile.bank_balance

    def withdraw_from_bank(self, amount: int) -> int:
        """Move chips from bank savings back to wallet."""
        if amount <= 0:
            raise ValueError("Withdrawal amount must be positive.")
        if amount > self.profile.bank_balance:
            raise ValueError(
                f"Insufficient bank savings: tried to withdraw {amount}, have {self.profile.bank_balance}."
            )
        self.profile.bank_balance -= amount
        self.profile.balance += amount
        self.save()
        return self.profile.bank_balance

    def take_loan(self, amount: int, today: date | None = None) -> int:
        """Borrow chips from the bank at 15%/day interest with a 7-day due term."""
        if amount <= 0:
            raise ValueError("Loan amount must be positive.")
        if self.is_high_stakes_restricted:
            raise ValueError(
                f"Cannot borrow while ${self.profile.arrears_balance:,} in overdue arrears."
            )
        allowed = self.max_additional_loan()
        if amount > allowed:
            raise ValueError(
                f"Loan exceeds remaining limit (${allowed:,} available of ${MAX_LOAN_PRINCIPAL:,} max)."
            )
        ref = today or self._today_fn()
        self.profile.balance += amount
        self.profile.loan_balance += amount
        if self.profile.loan_taken_date is None:
            self.profile.loan_taken_date = ref.isoformat()
            self.profile.loan_due_date = (ref + timedelta(days=LOAN_TERM_DAYS)).isoformat()
        if self.profile.last_interest_date is None:
            self.profile.last_interest_date = ref.isoformat()
        self.save()
        return self.profile.loan_balance

    def repay_debt(self, amount: int) -> int:
        """Pay down overdue arrears and/or active loan from wallet chips. Returns amount paid."""
        if amount <= 0:
            raise ValueError("Repayment amount must be positive.")
        if amount > self.profile.balance:
            raise ValueError(
                f"Insufficient wallet chips: tried to pay {amount}, have {self.profile.balance}."
            )
        if self.total_debt <= 0:
            raise ValueError("No active loan or arrears to repay.")

        to_pay = min(amount, self.total_debt)
        self.profile.balance -= to_pay
        remaining = to_pay

        if self.profile.arrears_balance > 0:
            paid_arrears = min(remaining, self.profile.arrears_balance)
            self.profile.arrears_balance -= paid_arrears
            remaining -= paid_arrears

        if remaining > 0 and self.profile.loan_balance > 0:
            paid_loan = min(remaining, self.profile.loan_balance)
            self.profile.loan_balance -= paid_loan
            remaining -= paid_loan
            if self.profile.loan_balance == 0:
                self.profile.loan_taken_date = None
                self.profile.loan_due_date = None

        self.save()
        return to_pay

    def debit(self, amount: int) -> int:
        """Deduct wagered chips from the player's wallet."""
        if amount <= 0:
            raise ValueError("Debit amount must be positive.")
        if amount > self.profile.balance:
            raise ValueError(
                f"Insufficient balance: tried to bet {amount}, have {self.profile.balance}."
            )
        self.profile.balance -= amount
        self.save()
        return self.profile.balance

    def credit(self, amount: int) -> int:
        """Add chips back to the player's wallet."""
        if amount < 0:
            raise ValueError("Credit amount cannot be negative.")
        if amount > 0:
            self.profile.balance += amount
            self.save()
        return self.profile.balance

    def get_stats(self, game_id: str) -> GameStats:
        """Return cumulative stats for a specific game."""
        if game_id not in self.profile.games:
            self.profile.games[game_id] = GameStats()
        return self.profile.games[game_id]

    def total_stats(self) -> GameStats:
        """Aggregate stats across all games."""
        agg = GameStats()
        for stats in self.profile.games.values():
            agg.rounds_played += stats.rounds_played
            agg.wins += stats.wins
            agg.losses += stats.losses
            agg.pushes += stats.pushes
            agg.total_wagered += stats.total_wagered
            agg.total_won += stats.total_won
            if stats.biggest_win > agg.biggest_win:
                agg.biggest_win = stats.biggest_win
        return agg

    def record_round(self, game_id: str, wagered: int, returned: int) -> None:
        """Record round outcome and net payout in per-game stats."""
        if wagered < 0 or returned < 0:
            raise ValueError("Wagered and returned amounts must be non-negative.")
        stats = self.get_stats(game_id)
        stats.rounds_played += 1
        stats.total_wagered += wagered
        stats.total_won += returned
        net = returned - wagered
        if net > 0:
            stats.wins += 1
            if net > stats.biggest_win:
                stats.biggest_win = net
        elif net < 0:
            stats.losses += 1
        else:
            stats.pushes += 1
        self.save()

    def can_claim_daily_allowance(self, today: date | None = None) -> bool:
        """Return True if today's daily allowance has not yet been claimed."""
        ref = today or self._today_fn()
        last_claimed = _parse_iso_date(self.profile.last_allowance_date)
        return last_claimed is None or last_claimed < ref

    def claim_daily_allowance(
        self,
        amount: int = DAILY_ALLOWANCE_AMOUNT,
        today: date | None = None,
    ) -> int:
        """Claim today's flat daily allowance once per calendar day.

        Returns the credited chip amount, or 0 if already claimed today.
        """
        if amount <= 0:
            raise ValueError("Daily allowance amount must be positive.")
        ref = today or self._today_fn()
        if not self.can_claim_daily_allowance(today=ref):
            return 0
        self.profile.balance += amount
        self.profile.last_allowance_date = ref.isoformat()
        self.save()
        return amount

    def refill_if_broke(self, amount: int = DEFAULT_STARTING_CHIPS) -> bool:
        """Grant a free refill when both wallet and bank savings are zero."""
        if amount <= 0:
            raise ValueError("Refill amount must be positive.")
        if not self.can_refill:
            return False
        self.profile.balance = amount
        self.profile.refills_used += 1
        self.save()
        return True

    def reset_profile(self, starting_chips: int = DEFAULT_STARTING_CHIPS) -> None:
        """Reset balance, bank, loans, and all statistics to defaults."""
        if starting_chips <= 0:
            raise ValueError("Starting chips must be positive.")
        self.profile = PlayerProfile(
            balance=starting_chips,
            last_interest_date=self._today_fn().isoformat(),
        )
        self.save()
