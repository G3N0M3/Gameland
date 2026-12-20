"""Shared Rich TUI helpers with a strict 75-column x 35-line viewport."""

from __future__ import annotations

import io
from typing import Iterable, Sequence

from rich.align import Align
from rich.box import ROUNDED
from rich.cells import cell_len
from rich.console import Console, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

VIEWPORT_WIDTH = 75
VIEWPORT_HEIGHT = 35


def create_console(record: bool = False) -> Console:
    """Create a Rich Console locked to Gameland's 75x35 viewport."""
    return Console(
        width=VIEWPORT_WIDTH,
        height=VIEWPORT_HEIGHT,
        soft_wrap=False,
        record=record,
    )


def clear_screen(console: Console) -> None:
    """Clear the terminal when running interactively."""
    if console.is_terminal:
        console.clear()


def render_header(title: str, balance: int, subtitle: str = "") -> Panel:
    """Render a compact 3-line header panel exactly 75 columns wide."""
    grid = Table.grid(expand=True)
    grid.add_column(ratio=1, no_wrap=True)
    grid.add_column(justify="right", no_wrap=True)

    left = Text()
    left.append("GAMELAND", style="bold bright_cyan")
    if title:
        left.append(" | ", style="dim")
        left.append(title, style="bold white")
    if subtitle:
        left.append(f"  {subtitle}", style="dim")

    right = Text(f"Chips: ${balance:,}", style="bold bright_green")
    grid.add_row(left, right)
    return Panel(grid, box=ROUNDED, border_style="cyan", width=VIEWPORT_WIDTH, padding=(0, 1))


def measure_renderables(
    renderables: Sequence[RenderableType],
    width: int = VIEWPORT_WIDTH,
) -> tuple[int, int, list[str]]:
    """Measure rendered line count and max display width for a sequence of renderables."""
    probe = Console(
        file=io.StringIO(),
        width=width,
        force_terminal=False,
        color_system=None,
        soft_wrap=False,
        record=True,
    )
    for item in renderables:
        probe.print(item)
    raw = probe.export_text(styles=False)
    lines = raw.splitlines()
    max_w = max((cell_len(line) for line in lines), default=0)
    return len(lines), max_w, lines


def measure_renderable(
    renderable: RenderableType,
    width: int = VIEWPORT_WIDTH,
) -> tuple[int, int]:
    """Return (line_count, max_display_width) for a single renderable."""
    count, max_w, _ = measure_renderables([renderable], width=width)
    return count, max_w


def render_screen(
    console: Console,
    renderables: Sequence[RenderableType],
    reserve_prompt_lines: int = 2,
) -> None:
    """Clear and print a screen bounded to VIEWPORT_HEIGHT - reserve_prompt_lines."""
    clear_screen(console)
    max_body_lines = max(1, VIEWPORT_HEIGHT - max(0, reserve_prompt_lines))
    line_count, _, _ = measure_renderables(renderables, width=VIEWPORT_WIDTH)
    if line_count <= max_body_lines:
        for item in renderables:
            console.print(item)
        return

    # Defensive clamp: if a screen ever exceeds the line budget, truncate cleanly
    # so the terminal output never breaks the 35-line height invariant.
    buf = Console(
        file=io.StringIO(),
        width=VIEWPORT_WIDTH,
        force_terminal=False,
        color_system=None,
        soft_wrap=False,
        record=True,
    )
    for item in renderables:
        buf.print(item)
    rendered_lines = buf.export_text(styles=False).splitlines()
    clipped = rendered_lines[:max_body_lines]
    console.print(Text("\n".join(clipped)))


def centered_text(message: str, style: str = "") -> Align:
    """Center a short line of text within the viewport."""
    return Align.center(Text(message, style=style))


def prompt_choice(
    console: Console,
    prompt: str,
    valid_choices: Iterable[str],
    default: str | None = None,
    hidden_choices: Iterable[str] = (),
) -> str:
    """Prompt until the user enters one of valid_choices or hidden_choices (case-insensitive)."""
    normalized = {c.lower(): c.lower() for c in valid_choices}
    hidden = {c.lower(): c.lower() for c in hidden_choices}
    while True:
        raw = console.input(f"[bold cyan]{prompt}[/bold cyan] ").strip().lower()
        if not raw and default is not None:
            return default.lower()
        if raw in normalized:
            return normalized[raw]
        if raw in hidden:
            return hidden[raw]
        opts = "/".join(sorted(normalized.keys()))
        console.print(f"[red]Invalid choice. Enter one of: {opts}[/red]")


def prompt_int(
    console: Console,
    prompt: str,
    min_val: int,
    max_val: int,
    default: int | None = None,
) -> int:
    """Prompt until the user enters an integer in [min_val, max_val]."""
    while True:
        raw = console.input(f"[bold cyan]{prompt}[/bold cyan] ").strip()
        if not raw and default is not None:
            return default
        try:
            val = int(raw)
        except ValueError:
            console.print(f"[red]Enter a whole number ({min_val}-{max_val}).[/red]")
            continue
        if min_val <= val <= max_val:
            return val
        console.print(f"[red]Value must be between {min_val} and {max_val}.[/red]")


def press_enter(console: Console, message: str = "Press Enter to continue...") -> None:
    """Wait for the user to press Enter."""
    console.input(f"[dim]{message}[/dim]")
