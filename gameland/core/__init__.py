"""Core framework modules for Gameland."""

from gameland.core.bankroll import (
    BankrollManager,
    DAILY_ALLOWANCE_AMOUNT,
    DEFAULT_STARTING_CHIPS,
    GameStats,
)
from gameland.core.cards import Card, Deck, Rank, Shoe, Suit, render_cards
from gameland.core.game import BaseGame, GameMetadata, GameRegistry, registry
from gameland.core.ui import (
    VIEWPORT_HEIGHT,
    VIEWPORT_WIDTH,
    clear_screen,
    create_console,
    measure_renderable,
    press_enter,
    prompt_choice,
    prompt_int,
    render_header,
    render_screen,
)

__all__ = [
    "BankrollManager",
    "BaseGame",
    "Card",
    "DAILY_ALLOWANCE_AMOUNT",
    "DEFAULT_STARTING_CHIPS",
    "Deck",
    "GameMetadata",
    "GameRegistry",
    "GameStats",
    "Rank",
    "Shoe",
    "Suit",
    "VIEWPORT_HEIGHT",
    "VIEWPORT_WIDTH",
    "clear_screen",
    "create_console",
    "measure_renderable",
    "press_enter",
    "prompt_choice",
    "prompt_int",
    "registry",
    "render_cards",
    "render_header",
    "render_screen",
]
