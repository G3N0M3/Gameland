---
name: add-game
description: >-
  Use this skill when adding a new game module to Gameland, registering it in
  the main lobby, integrating the shared bankroll, and verifying 75x35 layout
  and unit tests.
---

# Add a New Game to Gameland

Follow these steps to add a new terminal game while preserving Gameland's
architecture, shared bankroll, and 75x35 viewport constraints.

## Steps

1. **Create the game package** under `gameland/games/<game_id>/`:
   - `__init__.py`
   - `engine.py`: Pure game state machine and payout math with `rng: random.Random | None = None`.
   - `game.py`: `BaseGame` subclass decorated with `@registry.register` and a pure `build_*` screen helper.

2. **Respect the 75x35 viewport**:
   - Use `render_header`, `render_screen`, `prompt_choice`, `prompt_int`, and `VIEWPORT_WIDTH = 75` from `gameland/core/ui.py`.
   - Keep animations gated on `console.is_terminal` so non-TTY tests run fast.
   - Avoid double-width emojis; stick to ASCII and `♠ ♥ ♦ ♣`.

3. **Integrate `BankrollManager`**:
   - Debit bets with `bankroll.debit(...)`, credit payouts with `bankroll.credit(...)`, and record stats via `bankroll.record_round(self.metadata.id, wagered, returned)`.
   - If the game uses a table buy-in, wrap the session in `try ... finally` to cash out remaining chips on exit.

4. **Register the game**:
   - Export and import the new `BaseGame` subclass in `gameland/games/__init__.py`.

5. **Add tests and verify**:
   - Create `tests/test_<game_id>.py` for pure engine rules and edge cases.
   - Add a viewport check for the new game's screen(s) in `tests/test_viewport.py`.
   - Run `pytest -v` and confirm all tests pass.
