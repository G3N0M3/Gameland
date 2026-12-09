"""Built-in Gameland game registrations."""

from gameland.games.poker.game import PokerGame
from gameland.games.blackjack.game import BlackjackGame
from gameland.games.slots.game import SlotsGame

__all__ = ["BlackjackGame", "PokerGame", "SlotsGame"]
