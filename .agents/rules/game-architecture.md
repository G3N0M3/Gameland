# Rule: Game Architecture & Bankroll Contract

All games in **Gameland** must follow the plugin and persistence architecture:

1. **Registration**: Subclass `BaseGame` (`gameland/core/game.py`), define `metadata = GameMetadata(...)`, decorate with `@registry.register`, and import the module in `gameland/games/__init__.py`.
2. **Engine Isolation**: Put all rules, deck/shoe draws, payout math, and AI decisions in pure Python modules (`engine.py`, `ai.py`, `evaluator.py`) that accept `rng: random.Random | None = None` and have zero `rich.console` or `input()` dependencies.
3. **Shared Bankroll**:
   - Debit wagers via `bankroll.debit(amount)` before resolving an action or round.
   - Credit returns via `bankroll.credit(amount)` and record analytics with `bankroll.record_round(game_id, wagered, returned)`.
   - Never allow negative balances or unguarded chip loss on `KeyboardInterrupt`.
4. **Testing**: Every game must ship deterministic unit tests covering edge cases, payout math, and invalid inputs alongside viewport tests.
