# Rule: Fixed 75×35 TUI Viewport

Every screen in **Gameland** must obey the fixed terminal viewport defined in `gameland/core/ui.py`:

- `VIEWPORT_WIDTH = 75` display columns
- `VIEWPORT_HEIGHT = 35` lines (including bottom prompt/input lines)

## Guidelines

1. Use `create_console()` and `render_screen(console, renderables, reserve_prompt_lines=2)` from `gameland/core/ui.py`.
2. Explicitly set `width=VIEWPORT_WIDTH` on top-level `Panel` objects and `no_wrap=True` (with explicit slice/truncation like `text[:70]`) on table cells and status lines.
3. Reserve at least 2–4 lines (`reserve_prompt_lines`) for `console.input(...)` prompts so input echoes never push the screen past 35 lines.
4. Prefer `render_cards(..., compact=True)` (3-line mini cards) when multiple hands or 5-card boards share the screen with a multi-seat table.
5. Never embed double-width Unicode emojis; measure display width with `rich.cells.cell_len`.
6. Every new screen or view mode must have a pure `build_*` function covered by `tests/test_viewport.py`.
