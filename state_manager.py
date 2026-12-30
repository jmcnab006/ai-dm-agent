# Pydantic schema and persistence layer for a single local campaign.
# The files below live relative to this source module, not the shell working
# directory. This centralizes defaults but currently prevents choosing distinct
# campaigns or sessions with command-line parameters.
import json
from pathlib import Path
from uuid import uuid4
from typing import Any, Dict, List, Optional
from pydantic import ConfigDict, field_validator, model_validator
from pydantic import BaseModel, Field
from inventory import InventoryItem
from engines.rules.resolution import D20Request, D20Outcome
from engines.rules.adjudication import AdjudicationRequest, AdjudicationDecision

DATA_DIR = Path(__file__).parent / "data"
PARTY_FILE = DATA_DIR / "party.json"
ADVENTURE_FILE = DATA_DIR / "adventure.json"
SESSION_FILE = DATA_DIR / "session_history.json"


# Standard D&D coin denominations are tracked individually rather than being
# hidden inside free-form inventory strings. A balance cannot become negative.
class Currency(BaseModel):
    pp: int = Field(default=0, ge=0)
    gp: int = Field(default=0, ge=0)
    ep: int = Field(default=0, ge=0)
    sp: int = Field(default=0, ge=0)
    cp: int = Field(default=0, ge=0)

    @property
    def copper_value(self) -> int:
        """Return the exact combined value in copper pieces, avoiding float drift."""
        return self.pp * 1000 + self.gp * 100 + self.ep * 50 + self.sp * 10 + self.cp


# A character's durable identity, combat essentials and roleplaying hooks.
# Only name, class, HP/max HP and AC are required. The remaining data enriches
# AI narration but need not be maintained for honor-system dice rolls.
#
# Optional rules data follows the proposed 5e character sheet convention:
# ability_scores = [STR, DEX, CON, INT, WIS, CHA] (exactly six raw scores).
# initiative is a BONUS to a d20 roll, not a previously rolled initiative total.
# Saving throw/skill lists are proficiency names rather than numeric modifiers.
# Passive Perception is evaluated against adventure Perception DCs, while
# other ability checks and saving throws still require player rolls.
#
# extra="allow" is intentional for the transition from older party files:
# legacy dex_mod and numeric modifiers survive load/save without silently
# destroying existing data. New characters do not need either legacy field.
class Character(BaseModel):
    model_config = ConfigDict(extra="allow", validate_by_name=True)

    # `name` is the stable, concise gameplay identifier used for tools,
    # combatants and inline declarations; it need not be the character's
    # formal name.  An omitted full_name defaults to that identifier.
    name: str
    full_name: str = ""
    # The character sheet uses the JSON key "class"; Python uses class_name.
    # No legacy char_class input is accepted.
    class_name: str = Field(alias="class")
    race: str = ""
    sex: str = ""
    alignment: str = ""
    hp: int
    max_hp: int
    ac: int
    level: int = 1
    speed: int = 30
    # Only item ownership state is stored here; standard mechanics live in the catalog.
    inventory: List["InventoryItem"] = Field(default_factory=list)
    currency: Currency = Field(default_factory=Currency)
    personality: str = ""
    flaw: str = ""

    # Optional detailed sheet information; omit any of these entirely.
    ability_scores: Optional[List[int]] = None
    proficiency_bonus: Optional[int] = None
    saves: List[str] = []
    skills: List[str] = []
    passive_perception: Optional[int] = None
    perception: Optional[int] = None  # Alternate name for passive total, not skill bonus.
    initiative: Optional[int] = None
    # Optional fixed spell saving throw DC supplied by the character sheet.
    # This is the TOTAL opponents must meet or exceed, not a spell attack bonus.
    # Monster saving throws are rolled by the engine; player saves still require
    # their player's reported total (honor-system handling).
    spell_save_dc: Optional[int] = Field(default=None, ge=1, le=40)
    # Optional casting stat for multiclass characters and class-feature overrides.
    spellcasting_ability: Optional[str] = Field(default=None, pattern=r"^(str|dex|con|int|wis|cha)$")

    @model_validator(mode="before")
    @classmethod
    def reject_legacy_class_field(cls, value: Any) -> Any:
        """Require the canonical `class` key; reject obsolete class fields."""
        if isinstance(value, dict) and "char_class" in value:
            raise ValueError("Use the character JSON key 'class', not 'char_class'")
        return value

    @model_validator(mode="after")
    def default_full_name(self):
        """Allow existing saves without full_name and keep identifiers stable."""
        self.full_name = self.full_name.strip() or self.name
        return self

    def matches_name(self, value: str) -> bool:
        """Accept short and full names without changing combat roster keys."""
        return isinstance(value, str) and value.strip().casefold() in {
            self.name.casefold(), self.full_name.casefold()
        }

    @field_validator("ability_scores")
    @classmethod
    def validate_ability_scores(cls, value: Optional[List[int]]) -> Optional[List[int]]:
        """Require the standard six abilities when detailed scores are provided.

        In order: STR, DEX, CON, INT, WIS, CHA. The optional list must be
        complete so that a missing score cannot shift the indexing used for
        derived bonuses such as Dexterity-based initiative.
        """
        if value is not None and (len(value) != 6 or any(not 1 <= score <= 30 for score in value)):
            raise ValueError("ability_scores must contain six values between 1 and 30 (STR, DEX, CON, INT, WIS, CHA)")
        return value

    @property
    def initiative_bonus(self) -> int:
        """Find the automatic initiative modifier without rolling for a player.

        Prefer an explicitly entered initiative bonus (e.g. a feat-adjusted
        value), then derive DEX modifier from raw scores. Older saved sheets
        containing dex_mod still work. With no information, use +0.
        This property is used only as fallback when player initiative was not
        supplied, respecting the application's player-roll-first policy.
        """
        if self.initiative is not None:
            return self.initiative
        if self.ability_scores is not None:
            return (self.ability_scores[1] - 10) // 2
        return int((self.model_extra or {}).get("dex_mod", 0))

    @property
    def passive_perception_score(self) -> int:
        """Return a character's passive Wisdom (Perception) check total.

        Explicit passive_perception wins; the shorter perception key is an
        alternative for the same TOTAL score (not a modifier). Without either,
        compute 10 + Wisdom modifier + Perception proficiency bonus if enough
        sheet information is available. Otherwise preserve a legacy numeric
        modifiers.Perception bonus, or use the neutral passive baseline of 10.

        This property never makes an active skill roll, exposes DM-only secrets,
        or automatically changes the character's stored data.
        """
        if self.passive_perception is not None:
            return self.passive_perception
        if self.perception is not None:
            return self.perception

        if self.ability_scores is not None:
            wisdom_modifier = (self.ability_scores[4] - 10) // 2
            trained = any(skill.casefold() == "perception" for skill in self.skills)
            # Proficiency defaults to the standard 5e level progression only
            # when it is needed; explicit bonuses can accommodate house rules.
            proficiency = (
                self.proficiency_bonus
                if self.proficiency_bonus is not None
                else min(6, 2 + (max(1, self.level) - 1) // 4)
            )
            return 10 + wisdom_modifier + (proficiency if trained else 0)

        legacy_modifiers = (self.model_extra or {}).get("modifiers", {})
        if isinstance(legacy_modifiers, dict):
            for skill, bonus in legacy_modifiers.items():
                if str(skill).casefold() == "perception" and isinstance(bonus, int):
                    return 10 + bonus
        return 10


# Reusable, machine-readable monster abilities. The id identifies a supported
# combat-engine handler for passive traits; action entries describe a limited-
# use or rechargeable ability that the DM may choose during a monster turn.
# The optional mechanics dictionary carries handler-specific configuration.
# Unknown passive IDs intentionally fail closed when combat starts.
class MonsterAbility(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def expand_catalog_ability(cls, raw):
        """Resolve {catalog_ref: id} to a reusable executable ability graph."""
        if isinstance(raw, dict) and "catalog_ref" in raw:
            from rules_catalog import load_entry
            entry = load_entry("abilities", raw["catalog_ref"])
            data = {"id": entry["id"], "name": entry["name"],
                    "type": "action" if entry["trigger"] == "on_action" else "passive",
                    "description": entry.get("description", ""),
                    "mechanics": {"trigger": entry["trigger"], "effects": entry["effects"],
                                  "once_per_encounter": entry.get("once_per_encounter", False),
                                  "unless_damage_types": entry.get("unless_damage_types", []),
                                  "unless_critical": entry.get("unless_critical", False)}}
            data.update({k: v for k, v in raw.items() if k != "catalog_ref"})
            return data
        return raw

    id: str
    name: str
    type: str = "passive"  # passive or action
    description: str = ""
    mechanics: Dict[str, Any] = Field(default_factory=dict)


# Adventure template for an encounter creature. These are room definitions; active combat uses copied Combatant instances so damage is tracked per encounter.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class Monster(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def expand_catalog_template(cls, raw):
        """Allow adventure monsters to reference versioned catalog templates.

        Keys supplied alongside 'template' override its default stat block.
        Expanded data is persisted in combat snapshots, not in adventure JSON.
        """
        if isinstance(raw, dict) and "template" in raw:
            from rules_catalog import resolve_monster_template
            return resolve_monster_template(raw)
        return raw

    name: str
    ac: int
    hp: int
    dex_mod: int = 0
    attack_bonus: int
    damage_dice: str
    speed: int = Field(default=30, ge=0)
    saving_throws: Dict[str, int] = Field(default_factory=dict)
    damage_resistances: List[str] = Field(default_factory=list)
    damage_immunities: List[str] = Field(default_factory=list)
    damage_vulnerabilities: List[str] = Field(default_factory=list)
    condition_immunities: List[str] = Field(default_factory=list)
    abilities: List[MonsterAbility] = Field(default_factory=list)


# Runtime initiative participant shared by players and monsters. Player identity is marked by is_player; monster attack fields may be absent for player entries.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class Combatant(BaseModel):
    name: str
    initiative: int
    is_player: bool
    speed: int = Field(default=30, ge=0)
    hp: int
    max_hp: int
    ac: int
    attack_bonus: Optional[int] = None
    damage_dice: Optional[str] = None
    # Snapshot creature rules into the saved combatant: resumed encounters must
    # not lose their resistances or ability availability after a restart.
    saving_throws: Dict[str, int] = Field(default_factory=dict)
    damage_resistances: List[str] = Field(default_factory=list)
    damage_immunities: List[str] = Field(default_factory=list)
    damage_vulnerabilities: List[str] = Field(default_factory=list)
    condition_immunities: List[str] = Field(default_factory=list)
    abilities: List[MonsterAbility] = Field(default_factory=list)
    ability_ready: Dict[str, bool] = Field(default_factory=dict)
    ability_uses_remaining: Dict[str, int] = Field(default_factory=dict)
    regeneration_suppressed: bool = False
    # Generic rules engine state: temporary HP, movement, named effects and
    # resources. Persisted as part of an active encounter across application restarts.
    effect_state: Dict[str, Any] = Field(default_factory=dict)
    conditions: List[str] = Field(default_factory=list)
    # Round/turn-based event state; saved with the encounter for resume safety.
    timed_conditions: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    concentration: Optional[Dict[str, Any]] = None
    pending_concentration_dc: Optional[int] = None
    action_used: bool = False
    bonus_action_used: bool = False
    reaction_used: bool = False
    multiattack_queue: List[Dict[str, Any]] = Field(default_factory=list)
    attacks_remaining: int = 0
    death_successes: int = 0
    death_failures: int = 0
    stable: bool = False
    dead: bool = False


# Saved encounter lifecycle: active flag, one-based round, zero-based current turn index and initiative-sorted combatants.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class CombatState(BaseModel):
    active: bool = False
    # Room that created this encounter, even if saved combat is resumed later.
    encounter_node_id: Optional[str] = None
    round_num: int = 1
    turn_index: int = 0
    order: List[Combatant] = []


# Mutable campaign snapshot containing the graph node ID, active combat and character sheets. current_node must match a module.nodes key at runtime.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
# Mutable, player-visible scene conditions. Keep this separate from dm_secrets:
# the sidebar must never expose hidden traps or unobserved plot information.
# These are safe, neutral defaults for rooms that do not specify conditions.
# Adventure-wide defaults and room-specific environments can override them;
# never use these fields for undiscovered traps or other DM-only secrets.
class EnvironmentState(BaseModel):
    lighting: str = "Normal light"
    visibility: str = "Clear"
    terrain: str = "Normal"
    weather: str = "None"
    hazards: List[str] = Field(default_factory=list)
    notes: str = ""


class PartyState(BaseModel):
    current_node: str
    # Cleared, negotiated, or explicitly bypassed room encounters.
    resolved_encounter_nodes: List[str] = Field(default_factory=list)
    combat: CombatState = CombatState()
    environment: EnvironmentState = Field(default_factory=EnvironmentState)
    characters: List[Character]
    # One player-facing pending roll, persisted across restarts (phase 2).
    pending_resolution: Optional[D20Request] = None
    last_resolution: Optional[D20Outcome] = None
    # One outstanding bounded DM judgment; never grants arbitrary state writes.
    pending_adjudication: Optional[AdjudicationRequest] = None
    last_adjudication: Optional[AdjudicationDecision] = None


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
class AdventureItemPlacement(BaseModel):
    """An explicitly placed item, reward or piece of treasure in a scene.

    `hidden` preserves DM knowledge; only revealed items should be narrated.
    The name resolves against the SRD catalog or adventure-local definitions.
    """
    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)
    description: str = ""
    location: str = ""
    container: str = ""  # Contents remain secret until this container is opened.
    hidden: bool = False


class AdventureItemDefinition(BaseModel):
    """Homebrew/adventure item metadata, NOT a new official SRD entry.

    Custom mechanics remain narrative until deliberately mapped to safe
    generic effect handlers; descriptions must not be executed as Python.
    """
    name: str = Field(min_length=1)
    category: str = "custom"
    description: str = ""
    source: str = "adventure"


class AdventureNode(BaseModel):
    name: str
    read_aloud: str
    dm_secrets: str
    checks: List[Check]
    monsters: List[Monster]
    items: List[AdventureItemPlacement] = Field(default_factory=list)
    exits: Dict[str, str]
    # Optional room override of the adventure-wide default environment.
    # None inherits overview.default_environment; supplying an object sets
    # the complete initial environment for this room when it is entered.
    environment: Optional[EnvironmentState] = None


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
    # Authoritative adventure-wide conditions. Edit these in adventure.json
    # to change the default environment for rooms without an override.
    default_environment: EnvironmentState = Field(default_factory=EnvironmentState)


# Top-level parsed adventure containing overview metadata plus a dictionary of ID-addressable AdventureNode entries.
# Pydantic validates the shape/types at construction; it does not enforce
# campaign-rule or cross-file referential integrity.
class AdventureModule(BaseModel):
    overview: AdventureOverview = Field(default_factory=AdventureOverview)
    nodes: Dict[str, AdventureNode]
    # Only custom adventure items live here; the base rules/ catalog stays SRD-only.
    items: Dict[str, AdventureItemDefinition] = Field(default_factory=dict)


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
        # When loading an old party file without an environment, inherit the
        # configured room/adventure defaults. The previous sidebar release
        # wrote all-"Unspecified" placeholders; upgrade only that exact,
        # untouched placeholder snapshot. Preserve real in-game overrides.
        env = self.party.environment
        was_placeholder = (
            env.lighting == "Unspecified"
            and env.visibility == "Unspecified"
            and env.terrain == "Unspecified"
            and env.weather == "Unspecified"
            and not env.hazards
            and not env.notes
        )
        if "environment" not in self.party.model_fields_set or was_placeholder:
            self.party.environment = self.environment_for_node()
            self.save_party()

    def environment_for_node(self) -> EnvironmentState:
        """Return a fresh starting environment for the current adventure node.

        Room-specific data takes precedence over overview.default_environment;
        the model's built-in defaults apply only when neither is supplied.
        Deep-copying prevents temporary runtime updates from changing the
        module's reusable defaults in memory or on disk.
        """
        configured = self.active_node.environment
        if configured is None:
            configured = self.module.overview.default_environment
        return configured.model_copy(deep=True)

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
            json.dump(self.party.model_dump(by_alias=True), f, indent=2)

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
