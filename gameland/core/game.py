"""Game plugin interface and registry for Gameland."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rich.console import Console

    from gameland.core.bankroll import BankrollManager


@dataclass(frozen=True)
class GameMetadata:
    """Metadata describing a registered Gameland game."""

    id: str
    name: str
    tagline: str
    description: str
    min_bet: int = 1


class BaseGame(ABC):
    """Abstract base class implemented by every game in Gameland."""

    metadata: GameMetadata

    @abstractmethod
    def play(self, console: Console, bankroll: BankrollManager) -> None:
        """Run the interactive game loop until the player returns to the lobby."""


class GameRegistry:
    """Central registry of available Gameland games."""

    def __init__(self) -> None:
        self._games: dict[str, BaseGame] = {}

    def register(self, game_cls: type[BaseGame]) -> type[BaseGame]:
        """Decorator or method to instantiate and register a BaseGame subclass."""
        instance = game_cls()
        game_id = instance.metadata.id
        if game_id in self._games:
            raise ValueError(f"Duplicate game id registered: {game_id!r}")
        self._games[game_id] = instance
        return game_cls

    def list_games(self) -> list[BaseGame]:
        """Return registered games in registration order."""
        return list(self._games.values())

    def get(self, game_id: str) -> BaseGame:
        """Look up a registered game by its id."""
        if game_id not in self._games:
            raise KeyError(f"Unknown game id: {game_id!r}")
        return self._games[game_id]


registry = GameRegistry()
