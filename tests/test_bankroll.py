"""Tests for BankrollManager persistence, bank deposits, loans, daily interest, and seizure."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from gameland.core.bankroll import (
    BankrollManager,
    DAILY_ALLOWANCE_AMOUNT,
    DEFAULT_STARTING_CHIPS,
    LOAN_TERM_DAYS,
    MAX_LOAN_PRINCIPAL,
)


def test_initial_balance_and_persistence(tmp_path):
    profile_path = tmp_path / "data" / "profile.json"
    bm = BankrollManager(profile_path)
    assert bm.balance == DEFAULT_STARTING_CHIPS

    bm.debit(250)
    assert bm.balance == 750
    bm.credit(100)
    assert bm.balance == 850
    bm.record_round("slots", wagered=250, returned=100)

    reloaded = BankrollManager(profile_path)
    assert reloaded.balance == 850
    stats = reloaded.get_stats("slots")
    assert stats.rounds_played == 1
    assert stats.losses == 1
    assert stats.net_profit == -150


def test_debit_credit_bounds(tmp_path):
    bm = BankrollManager(tmp_path / "profile.json")
    with pytest.raises(ValueError):
        bm.debit(0)
    with pytest.raises(ValueError):
        bm.debit(-10)
    with pytest.raises(ValueError):
        bm.debit(DEFAULT_STARTING_CHIPS + 1)
    with pytest.raises(ValueError):
        bm.credit(-5)


def test_refill_only_when_broke_and_reset(tmp_path):
    bm = BankrollManager(tmp_path / "profile.json")
    assert not bm.can_refill
    assert bm.refill_if_broke() is False

    # Having savings in the bank prevents free refill
    bm.deposit_to_bank(400)
    bm.debit(600)
    assert bm.balance == 0
    assert not bm.can_refill
    assert bm.refill_if_broke() is False

    bm.withdraw_from_bank(400)
    bm.debit(400)
    assert bm.balance == 0
    assert bm.can_refill
    assert bm.refill_if_broke() is True
    assert bm.balance == DEFAULT_STARTING_CHIPS
    assert bm.profile.refills_used == 1

    bm.record_round("blackjack", wagered=100, returned=250)
    bm.reset_profile()
    assert bm.balance == DEFAULT_STARTING_CHIPS
    assert bm.bank_balance == 0
    assert bm.loan_balance == 0
    assert bm.arrears_balance == 0
    assert bm.profile.refills_used == 0
    assert bm.total_stats().rounds_played == 0


def test_corrupt_json_falls_back_cleanly(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text("{not valid json", encoding="utf-8")
    bm = BankrollManager(path)
    assert bm.balance == DEFAULT_STARTING_CHIPS


def test_bank_deposit_withdraw_and_daily_interest(tmp_path):
    day = [date(2026, 11, 1)]
    path = tmp_path / "profile.json"
    bm = BankrollManager(path, today_fn=lambda: day[0])

    bm.deposit_to_bank(1000)
    assert bm.balance == 0
    assert bm.bank_balance == 1000

    # Advance 1 day -> 5% interest (+50 -> 1050)
    day[0] = date(2026, 11, 2)
    report1 = bm.sync_daily()
    assert report1.bank_interest_earned == 50
    assert bm.bank_balance == 1050

    # Advance 1 more day -> 5% of 1050 = 52.5 -> 52 or 53 (round(52.5)=52) -> 1102
    day[0] = date(2026, 11, 3)
    report2 = bm.sync_daily()
    assert report2.bank_interest_earned == int(round(1050 * 0.05))
    assert bm.bank_balance == 1050 + report2.bank_interest_earned

    bm.withdraw_from_bank(100)
    assert bm.balance == 100
    assert bm.bank_balance == 1050 + report2.bank_interest_earned - 100


def test_loan_interest_exceeds_bank_rate_and_early_repay(tmp_path):
    day = [date(2026, 11, 1)]
    path = tmp_path / "profile.json"
    bm = BankrollManager(path, today_fn=lambda: day[0])

    bm.deposit_to_bank(1000)
    bm.take_loan(1000)
    assert bm.balance == 1000
    assert bm.loan_balance == 1000
    assert bm.loan_days_remaining() == LOAN_TERM_DAYS

    with pytest.raises(ValueError):
        bm.take_loan(MAX_LOAN_PRINCIPAL)  # exceeds $2,000 cap

    # After 1 day: bank earns 5% (+50), loan charges 15% (+150)
    day[0] = date(2026, 11, 2)
    report = bm.sync_daily()
    assert report.bank_interest_earned == 50
    assert report.loan_interest_added == 150
    assert report.loan_interest_added > report.bank_interest_earned
    assert bm.loan_balance == 1150

    # Repay partially then fully
    paid = bm.repay_debt(500)
    assert paid == 500
    assert bm.loan_balance == 650
    assert bm.balance == 500

    bm.withdraw_from_bank(200)
    paid2 = bm.repay_debt(700)  # capped at remaining 650
    assert paid2 == 650
    assert bm.loan_balance == 0
    assert bm.balance == 50
    assert bm.loan_days_remaining() is None


def test_overdue_loan_seizes_assets_and_locks_high_stakes(tmp_path):
    day = [date(2026, 11, 1)]
    path = tmp_path / "profile.json"
    bm = BankrollManager(path, today_fn=lambda: day[0])

    # Put 200 in bank, leave 100 in wallet, lose 700, borrow 1000, lose 900 -> 100 wallet + 200 bank
    bm.deposit_to_bank(200)
    bm.debit(800)  # wallet=0
    bm.take_loan(1000)
    bm.debit(900)  # wallet=100, bank=200, loan=1000

    # Advance full 7-day term
    day[0] = date(2026, 11, 1) + timedelta(days=LOAN_TERM_DAYS)
    reloaded = BankrollManager(path, today_fn=lambda: day[0])
    report = reloaded.last_daily_report

    assert report.loan_seized is True
    assert report.seized_from_bank > 0
    assert report.seized_from_wallet == 100
    assert reloaded.balance == 0
    assert reloaded.bank_balance == 0
    assert reloaded.loan_balance == 0
    assert reloaded.arrears_balance > 0
    assert reloaded.is_high_stakes_restricted is True
    assert reloaded.allowed_poker_stakes() == ("1",)
    assert reloaded.max_blackjack_bet() == 50
    assert reloaded.max_slots_bet() == 25

    # Cannot take another loan while in arrears
    with pytest.raises(ValueError):
        reloaded.take_loan(100)

    # Refill when totally broke, then pay off arrears to unlock high stakes
    assert reloaded.refill_if_broke(3000) is True
    paid = reloaded.repay_debt(reloaded.arrears_balance)
    assert paid > 0
    assert reloaded.arrears_balance == 0
    assert reloaded.is_high_stakes_restricted is False
    assert reloaded.allowed_poker_stakes() == ("1", "2", "3")
    assert reloaded.max_blackjack_bet() is None
    assert reloaded.max_slots_bet() is None


def test_daily_allowance_once_per_day_and_persistence(tmp_path):
    day = [date(2026, 12, 7)]
    path = tmp_path / "profile.json"
    bm = BankrollManager(path, today_fn=lambda: day[0])

    assert bm.can_claim_daily_allowance() is True
    granted = bm.claim_daily_allowance()
    assert granted == DAILY_ALLOWANCE_AMOUNT
    assert bm.balance == DEFAULT_STARTING_CHIPS + DAILY_ALLOWANCE_AMOUNT
    assert bm.can_claim_daily_allowance() is False

    # Claiming again on the same day returns 0 and leaves balance unchanged
    assert bm.claim_daily_allowance() == 0
    assert bm.balance == DEFAULT_STARTING_CHIPS + DAILY_ALLOWANCE_AMOUNT

    # Reloading on same day preserves claimed status
    reloaded = BankrollManager(path, today_fn=lambda: day[0])
    assert reloaded.can_claim_daily_allowance() is False
    assert reloaded.claim_daily_allowance() == 0

    # Advancing to the next calendar day allows claiming again
    day[0] = date(2026, 12, 8)
    assert reloaded.can_claim_daily_allowance() is True
    assert reloaded.claim_daily_allowance() == DAILY_ALLOWANCE_AMOUNT
    assert reloaded.balance == DEFAULT_STARTING_CHIPS + (DAILY_ALLOWANCE_AMOUNT * 2)

    with pytest.raises(ValueError):
        reloaded.claim_daily_allowance(amount=0)

    # Resetting profile resets allowance eligibility
    reloaded.reset_profile()
    assert reloaded.can_claim_daily_allowance() is True
