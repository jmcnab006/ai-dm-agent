# Pydantic schema and persistence layer for a single local campaign.
# The files below live relative to this source module, not the shell working
# directory. This centralizes defaults but currently prevents choosing distinct
# campaigns or sessions with command-line parameters.
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

DATA_DIR = Path(__file__).parent / "data"
PARTY_FILE = DATA_DIR / "party.json"
ADVENTURE_FILE = DATA_DIR / "adventure.json"
SESSION_FILE = DATA_DIR / "session_history.json"


# One player character: identity/class, mutable HP, armor, initiative modifier, skill modifiers and inventory. max_hp caps healing in update_hp.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class Character(BaseModel):
    name: str
    char_class: str
    hp: int
    max_hp: int
    ac: int
    dex_mod: int = 0
    modifiers: Dict[str, int]
    inventory: List[str]


# Adventure template for an encounter creature. These are room definitions; active combat uses copied Combatant instances so damage is tracked per encounter.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class Monster(BaseModel):
    name: str
    ac: int
    hp: int
    dex_mod: int = 0
    attack_bonus: int
    damage_dice: str


# Runtime initiative participant shared by players and monsters. Player identity is marked by is_player; monster attack fields may be absent for player entries.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class Combatant(BaseModel):
    name: str
    initiative: int
    is_player: bool
    hp: int
    max_hp: int
    ac: int
    attack_bonus: Optional[int] = None
    damage_dice: Optional[str] = None


# Saved encounter lifecycle: active flag, one-based round, zero-based current turn index and initiative-sorted combatants.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class CombatState(BaseModel):
    active: bool = False
    round_num: int = 1
    turn_index: int = 0
    order: List[Combatant] = []


# Mutable campaign snapshot containing the graph node ID, active combat and character sheets. current_node must match a module.nodes key at runtime.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class PartyState(BaseModel):
    current_node: str
    combat: CombatState = CombatState()
    characters: List[Character]


# Structured ability/skill check text for a node. The DM prompt interprets the DC and success/failure narrative; this model does not roll checks.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class Check(BaseModel):
    skill: str
    dc: int
    success: str
    failure: str


# One graph room/scene: player-facing description, private secrets, checks, encounter templates and named outgoing node links.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class AdventureNode(BaseModel):
    name: str
    read_aloud: str
    dm_secrets: str
    checks: List[Check]
    monsters: List[Monster]
    exits: Dict[str, str]


# Campaign-wide lore, antagonist, hook, factions and goals supplied to the DM prompt. Defaults support legacy node-only files.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class AdventureOverview(BaseModel):
    title: str = "Untitled Adventure"
    backstory: str = ""
    player_hook: str = ""
    main_antagonist_and_motives: str = ""
    key_npcs_and_factions: List[str] = []
    campaign_goals: List[str] = []


# Top-level parsed adventure containing overview metadata plus a dictionary of ID-addressable AdventureNode entries.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class AdventureModule(BaseModel):
    overview: AdventureOverview = AdventureOverview()
    nodes: Dict[str, AdventureNode]


# Own the loaded party and adventure objects plus their disk representation.
# Gameplay tools mutate self.party and call save_party() immediately; adventure
# data is read-only in normal play. History is written to a separate file and
# should not be confused with a complete event-sourced world-state log.
class GameState:
    # Eagerly read both required JSON files and validate against Pydantic models.
    # No automatic recovery, file creation, or schema migration is attempted.
    def __init__(self):
        self.party: PartyState = self._load_party()
        self.module: AdventureModule = self._load_adventure()

    # Deserialize the fixed party.json path into typed PartyState.
    # Raises standard filesystem/JSON errors or Pydantic validation errors.
    def _load_party(self) -> PartyState:
        with open(PARTY_FILE, "r", encoding="utf-8") as f:
            return PartyState(**json.load(f))

    # Load the canonical {overview, nodes} format, falling back to legacy
    # flat {node_id: node_data} adventures when the 'nodes' key is absent.
    # Older files receive an overview populated from model defaults.
    def _load_adventure(self) -> AdventureModule:
        with open(ADVENTURE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
            if "nodes" in raw:
                return AdventureModule(**raw)
            # Backwards-compatible fallback for older flat node-only JSON files
            return AdventureModule(
                nodes={k: AdventureNode(**v) for k, v in raw.items()}
            )

    # Serialize current party/combat data to party.json with readable indents.
    # This directly overwrites the file; it is not an atomic rename or backup.
    def save_party(self) -> None:
        with open(PARTY_FILE, "w", encoding="utf-8") as f:
            json.dump(self.party.model_dump(), f, indent=2)

    # Resolve the party's current node into its AdventureNode object.
    # Invalid or deleted node IDs cause KeyError; validate data before play.
    @property
    def active_node(self) -> AdventureNode:
        return self.module.nodes[self.party.current_node]

    # Persist a bounded model conversation without its system-role message.
    # Accept plain role dictionaries or SDK message objects supporting
    # model_dump(). Truncate to the latest max_messages and remove leading tool
    # responses, which cannot begin a valid chat history by themselves.
    # Caution: this does not guarantee the first retained assistant tool_calls
    # message has all matching tool replies or that all conversation boundaries
    # are valid. It is message-count trimming, not semantic summarization.
    # Args: messages is the live model exchange; max_messages is a count, not
    # a token budget. Returns nothing; writes session_history.json on disk.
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

    # Return the saved role dictionaries for session resumption.
    # Missing files represent a fresh session; malformed JSON is not suppressed.
    # The caller is responsible for adding a fresh system prompt before history.
    def load_history(self) -> List[dict]:
        if not SESSION_FILE.exists():
            return []
        with open(SESSION_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
