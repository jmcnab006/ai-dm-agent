"""Shared scoped mechanical execution data."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING
if TYPE_CHECKING:
    from state_manager import Character, Combatant, GameState

@dataclass
class MechanicalContext:
    """Single action's scoped data; ephemeral values are never persisted."""
    state: GameState
    actor: Combatant | Character | None
    target: Combatant | Character | None
    player_saves: dict[str, int] = field(default_factory=dict)
    values: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    depth: int = 0
    event: str | None = None
    combat: Any = None
    source: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.state is None or not hasattr(self.state, "party"):
            raise ValueError("Mechanical execution requires game state")

    def emit(self, name: str, **data: Any) -> dict[str, Any]:
        event = {"effect": name, "target": self.target.name, **data}
        self.events.append(event)
        return event

