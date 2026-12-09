# Gameland — Project Rules for AI Agents

**Gameland** is a modular Python 3.12 + Rich terminal game suite launched via `./play_game` and contained completely inside this directory.

## Core Invariants

1. **Program Name**: Always refer to the suite as **Gameland** in headers, banners, docs, and tests.
2. **Fixed TUI Viewport (`<= 75` chars wide × `<= 35` lines tall)**:
   - Every rendered screen (lobby, stats, setup, gameplay, showdown) MUST fit within `VIEWPORT_WIDTH = 75` English/ASCII display columns and `VIEWPORT_HEIGHT = 35` terminal lines (including prompt lines).
   - Never use double-width emojis (e.g., `🎰`, `💎`, `🃏`, `🍒`) because terminal column widths vary; use ASCII or single-width suit symbols (`♠ ♥ ♦ ♣`).
3. **Engine / UI Separation**:
   - Keep pure, deterministic game state & math in `engine.py` (and `evaluator.py` / `ai.py` where applicable) with injectable `random.Random` seeds.
   - Keep Rich terminal rendering and input prompts in `game.py`, exposing pure `build_*` renderable functions so `tests/test_viewport.py` can validate dimensions without needing a live TTY.
4. **Bankroll Safety**:
   - All chip mutations go through `BankrollManager` (`gameland/core/bankroll.py`), which persists atomically via temp file + `os.replace`.
   - Table-stack games (like Poker) MUST wrap active sessions in `try ... finally` to credit any remaining stack back to `BankrollManager` on exit or `KeyboardInterrupt`.
5. **Non-TTY Compatibility**:
   - Gate `time.sleep` / `rich.live.Live` animations behind `if console.is_terminal:` so scripted stdin smoke tests run cleanly and instantaneously.

## Repository Map

- `./play_game`: Executable Python entrypoint (`chmod +x`), works from any working directory.
- `gameland/app.py`: Main lobby, stats/bankroll screen, and loop.
- `gameland/core/`: `bankroll.py`, `cards.py`, `game.py` (`BaseGame` / `GameRegistry`), `ui.py` (viewport helpers).
- `gameland/games/`: `poker/`, `blackjack/`, `slots/` + registration in `__init__.py`.
- `tests/`: Unit tests for every module plus `tests/test_viewport.py`.

## Verification Commands

- Run full test suite: `pytest -v`
- Verify executable entrypoint: `./play_game`
