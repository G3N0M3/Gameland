# Gameland

**Gameland** (`v0.2.0`) is a modular Linux terminal casino & card game suite built with Python 3 and [Rich](https://github.com/Textualize/rich), featuring a fixed **75-column × 35-line** TUI viewport, a shared persistent chip bankroll, and a local Bank & Loan system.

---

## Requirements & Installation

- **Python**: `3.10+` (tested on `3.12`)
- **Dependencies**: `rich >= 13.0` (and `pytest` for running tests)

1. **Clone the repository**:

   ```bash
   git clone https://github.com/G3N0M3/Gameland.git
   cd Gameland
   ```

2. **Install dependencies**:

   ```bash
   pip install rich
   ```

   If your system blocks global `pip install` (e.g., Debian/Ubuntu PEP 668), use a virtual environment inside the project directory:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install rich
   ```

3. **Launch Gameland**:

   ```bash
   ./play_game
   ```

   *(If `./play_game` is not executable for any reason, run `chmod +x play_game` first or `python3 play_game`. Your save file is automatically created at `data/profile.json` on first run.)*

Check the installed game version:

```bash
./play_game --version
```

---

## Included Games

| # | Game | Min Bet | Highlights |
|---|------|---------|------------|
| 1 | **Texas Hold'em Poker** | `$10` | Cash game vs. 1–5 AI bots (`Viper`, `Maverick`, `Boulder`, `Echo`, `Nova`), `$5/$10` / `$10/$20` / `$25/$50` blinds, exact 7-card hand evaluation, main & side pots, odd-chip splits |
| 2 | **Blackjack** | `$10` | 6-deck shoe (auto-reshuffles below 25%), S17 dealer, 3:2 natural Blackjack, Hit, Stand, Double Down, Split, and 2:1 Insurance |
| 3 | **Slot Machines** | `$5` | 3-reel weighted machine (~94.2% theoretical RTP), configurable bets, paytable viewer (`[P]`), animated TTY reel locks, and `100x` Triple 7s jackpot |

---

## Bankroll, Daily Allowance, Bank & Loans

- **Shared Wallet**: Starts at **`$1,000`** and persists atomically to `data/profile.json` (git-ignored).
- **Daily Allowance (`[A]`)**: Claim **`+$200`** once per calendar day from the Lobby or Bank & Loans (`BankrollManager.claim_daily_allowance()`).
- **Bank & Loans (`[B]`)**:
  - **Savings Deposit**: Earn **`+5%/day`** compound daily interest.
  - **Loans**: Borrow up to **`$2,000`** at **`+15%/day`** interest with a **7-day** due term.
  - **Overdue Default**: If a loan is not repaid within 7 days, the bank seizes your bank savings and wallet chips to cover the balance. Any remaining shortfall enters **arrears**, locking high-stakes tables/bets until paid off:
    - Poker: `$10/$20` and `$25/$50` locked (`$5/$10` only)
    - Blackjack: max bet capped at `$50`
    - Slots: max bet capped at `$25`
- **Stats & Free Refill (`[S]`)**: View per-game P&L, reset your profile, or claim a free **`$1,000`** refill if both wallet and bank savings hit `$0`.

---

## Versioning & Release Workflow

**Gameland** uses [Semantic Versioning](https://semver.org/) tracked in [VERSION](VERSION) (single source of truth read at runtime by `gameland/__init__.py`), synchronized with `pyproject.toml`, `CHANGELOG.md`, and annotated git tags (`vX.Y.Z`).

Use `./bump_version` to advance versions cleanly:

```bash
# Preview a bump without modifying files
./bump_version patch --dry-run

# Bump patch/minor/major (or explicit e.g. 0.3.0), update CHANGELOG.md, commit, and tag
./bump_version minor -m "Add Roulette game" --tag

# Push commits and version tag to GitHub
git push origin main --follow-tags
```

---

## Testing & Architecture

Run the full unit and viewport test suite:

```bash
pytest -v
```

### Repository Structure

```text
Gameland/
├── play_game               # Executable CLI entrypoint (--version supported)
├── bump_version            # Semantic version bumper + git tag helper
├── VERSION                 # Single-source semantic version string
├── CHANGELOG.md            # Release history
├── pyproject.toml          # Project metadata & pytest config
├── AGENTS.md               # Project rules for AI coding agents
├── .agents/                # Workspace rules & skills (add-game, verify-tui-layout, git-workflow, release-version)
├── gameland/
│   ├── app.py              # Lobby, Stats & Bankroll loop
│   ├── bank.py             # Bank & Loans TUI screen
│   ├── core/               # bankroll.py, cards.py, game.py (BaseGame/Registry), ui.py (75x35)
│   └── games/              # poker/, blackjack/, slots/ + __init__.py registrations
└── tests/                  # Engine, bankroll, versioning, and 75x35 viewport tests
```

### Adding a New Game

1. Create `gameland/games/<your_game>/` separating pure deterministic logic (`engine.py`) from Rich rendering (`game.py` implementing `BaseGame` + `@registry.register`).
2. Register the module in `gameland/games/__init__.py`.
3. Keep every screen within **75 columns × 35 lines** using `gameland/core/ui.py` helpers.
4. Add unit tests and a `tests/test_viewport.py` check, then run `pytest -v`.
