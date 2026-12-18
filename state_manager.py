import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

DATA_DIR = Path(__file__).parent / "data"
PARTY_FILE = DATA_DIR / "party.json"
ADVENTURE_FILE = DATA_DIR / "adventure.json"
SESSION_FILE = DATA_DIR / "session_history.json"


class Character(BaseModel):
    name: str
    char_class: str
    hp: int
    max_hp: int
    ac: int
    dex_mod: int = 0
    modifiers: Dict[str, int]
    inventory: List[str]


class Monster(BaseModel):
    name: str
    ac: int
    hp: int
    dex_mod: int = 0
    attack_bonus: int
    damage_dice: str


class Combatant(BaseModel):
    name: str
    initiative: int
    is_player: bool
    hp: int
    max_hp: int
    ac: int
    attack_bonus: Optional[int] = None
    damage_dice: Optional[str] = None


class CombatState(BaseModel):
    active: bool = False
    round_num: int = 1
    turn_index: int = 0
    order: List[Combatant] = []


class PartyState(BaseModel):
    current_node: str
    combat: CombatState = CombatState()
    characters: List[Character]


class Check(BaseModel):
    skill: str
    dc: int
    success: str
    failure: str


class AdventureNode(BaseModel):
    name: str
    read_aloud: str
    dm_secrets: str
    checks: List[Check]
    monsters: List[Monster]
    exits: Dict[str, str]


class AdventureOverview(BaseModel):
    title: str = "Untitled Adventure"
    backstory: str = ""
    player_hook: str = ""
    main_antagonist_and_motives: str = ""
    key_npcs_and_factions: List[str] = []
    campaign_goals: List[str] = []


class AdventureModule(BaseModel):
    overview: AdventureOverview = AdventureOverview()
    nodes: Dict[str, AdventureNode]


class GameState:
    def __init__(self):
        self.party: PartyState = self._load_party()
        self.module: AdventureModule = self._load_adventure()

    def _load_party(self) -> PartyState:
        with open(PARTY_FILE, "r", encoding="utf-8") as f:
            return PartyState(**json.load(f))

    def _load_adventure(self) -> AdventureModule:
        with open(ADVENTURE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
            if "nodes" in raw:
                return AdventureModule(**raw)
            # Backwards-compatible fallback for older flat node-only JSON files
            return AdventureModule(
                nodes={k: AdventureNode(**v) for k, v in raw.items()}
            )

    def save_party(self) -> None:
        with open(PARTY_FILE, "w", encoding="utf-8") as f:
            json.dump(self.party.model_dump(), f, indent=2)

    @property
    def active_node(self) -> AdventureNode:
        return self.module.nodes[self.party.current_node]

    def save_history(self, messages: List[Any], max_messages: int = 40) -> None:
        serializable: List[dict] = []
        for msg in messages:
            if isinstance(msg, dict):
                if msg.get("role") == "system":
                    continue
                serializable.append(msg)
            elif hasattr(msg, "model_dump"):
                serializable.append(msg.model_dump(exclude_none=True))

        # Trim oldest messages while ensuring we never leave an orphaned 'tool' message at index 0
        trimmed = serializable[-max_messages:]
        while trimmed and trimmed[0].get("role") == "tool":
            trimmed.pop(0)

        SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(SESSION_FILE, "w", encoding="utf-8") as f:
            json.dump(trimmed, f, indent=2)

    def load_history(self) -> List[dict]:
        if not SESSION_FILE.exists():
            return []
        with open(SESSION_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
