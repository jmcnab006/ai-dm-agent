import json
from pathlib import Path
from typing import Dict, List
from pydantic import BaseModel

DATA_DIR = Path(__file__).parent / "data"
PARTY_FILE = DATA_DIR / "party.json"
ADVENTURE_FILE = DATA_DIR / "adventure.json"


class Character(BaseModel):
    name: str
    char_class: str
    hp: int
    max_hp: int
    ac: int
    modifiers: Dict[str, int]
    inventory: List[str]


class PartyState(BaseModel):
    current_node: str
    in_combat: bool
    characters: List[Character]


class Check(BaseModel):
    skill: str
    dc: int
    success: str
    failure: str


class Monster(BaseModel):
    name: str
    ac: int
    hp: int
    attack_bonus: int
    damage_dice: str


class AdventureNode(BaseModel):
    name: str
    read_aloud: str
    dm_secrets: str
    checks: List[Check]
    monsters: List[Monster]
    exits: Dict[str, str]


class GameState:
    def __init__(self):
        self.party: PartyState = self._load_party()
        self.adventure: Dict[str, AdventureNode] = self._load_adventure()

    def _load_party(self) -> PartyState:
        with open(PARTY_FILE, "r", encoding="utf-8") as f:
            return PartyState(**json.load(f))

    def _load_adventure(self) -> Dict[str, AdventureNode]:
        with open(ADVENTURE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
            return {k: AdventureNode(**v) for k, v in raw.items()}

    def save_party(self) -> None:
        with open(PARTY_FILE, "w", encoding="utf-8") as f:
            json.dump(self.party.model_dump(), f, indent=2)

    @property
    def active_node(self) -> AdventureNode:
        return self.adventure[self.party.current_node]

