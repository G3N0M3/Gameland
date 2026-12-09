# Changelog

All notable changes to **Gameland** are documented in this file.
Versioning follows [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-09

### Added
- **Bank & Loans** (`gameland/bank.py`, `gameland/core/bankroll.py`): Savings deposits earning `+5%/day`, loans at `+15%/day` with a 7-day term (`$2,000` max), automatic overdue seizure of savings + wallet, and high-stakes locks while in arrears.
- **Daily Allowance**: `$200/day` claimable allowance (`[A]` in Lobby or Bank & Loans; `BankrollManager.claim_daily_allowance()`).
- **Version Management**: Added `VERSION`, `CHANGELOG.md`, `./play_game --version`, and `./bump_version` release helper script.

### Fixed
- Eliminated duplicate non-color console output caused by off-screen measurement buffers in `gameland/core/ui.py`.
- Word-wrapped Poker showdown/action logs, Lobby descriptions/notices, and Bank status messages so text never truncates mid-word inside the 75×35 viewport.
- Fixed `"You wins"` grammar in Poker logs.

## [0.1.0] - 2026-11-27

### Added
- Initial **Gameland** terminal suite (`./play_game`) with fixed 75-column × 35-line Rich TUI viewport and shared persistent JSON bankroll.
- **Texas Hold'em Poker** vs. 1–5 local AI personalities (`Viper`, `Maverick`, `Boulder`, `Echo`, `Nova`) with exact 7-card evaluator, heads-up blinds, side pots, and split pots.
- **Blackjack** with 6-deck shoe, S17 dealer, natural 3:2 Blackjack, Hit, Stand, Double Down, Split, and 2:1 Insurance.
- **Slot Machines** with 3-reel weighted RNG, paytable viewer, and animated Rich Live spin.
- AI agent customization rules (`AGENTS.md`, `.agents/rules/`) and skills (`.agents/skills/`).
