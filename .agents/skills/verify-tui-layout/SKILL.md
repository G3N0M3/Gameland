---
name: verify-tui-layout
description: >-
  Use this skill after editing any Gameland UI, game screen, or core layout code
  to verify the 75-column by 35-line viewport bounds, unit tests, and ./play_game
  launch behavior.
---

# Verify Gameland TUI Layout & Functionality

Use this runbook to validate that Gameland stays within its 75x35 terminal
bounds and passes all automated and smoke checks.

## Steps

1. **Run the unit and viewport test suite**:
   ```bash
   pytest -v
   ```
   Confirm `tests/test_viewport.py` and all engine tests pass with zero failures.

2. **Check executable permissions on `play_game`**:
   ```bash
   ls -l play_game
   ```
   Ensure the executable bit is set (`chmod +x play_game` if needed).

3. **Run a CWD-independent non-interactive smoke test**:
   Pipe scripted inputs into `./play_game` from `/tmp` (e.g., spin Slots once,
   play one Blackjack hand, view Stats, and quit) and confirm exit code `0`
   with no tracebacks.

4. **Confirm clean state**:
   If smoke testing created a temporary `data/profile.json`, remove or reset it
   when appropriate so the player starts fresh if expected.
