"""Versioned monster stat blocks and safe, data-only combat projections.

No external files are executed. Raw scores determine ordinary modifiers; explicit
saving throw bonuses override the corresponding raw-score modifier. This module
is independent of the terminal UI and works for both licensed SRD catalogs and
private imported XML data.
"""
from __future__ import annotations

import copy
import re
from typing import Any
from pydantic import BaseModel, Field, ConfigDict, model_validator

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
DAMAGE_TYPES = frozenset({"acid", "bludgeoning", "cold", "fire", "force", "lightning",
    "necrotic", "piercing", "poison", "psychic", "radiant", "slashing", "thunder"})


def modifier(score: int) -> int:
    """Compute D&D's floor((score - 10)/2), including negative modifiers."""
    return (score - 10) // 2


class DamagePart(BaseModel):
    dice: str
    damage_type: str

    @model_validator(mode="after")
    def validate_part(self):
        if not re.fullmatch(r"\d+d\d+(?:[+-]\d+)?", self.dice):
            raise ValueError("Damage dice must use NdS[+/-M] notation")
        if self.damage_type not in DAMAGE_TYPES:
            raise ValueError(f"Unsupported damage type: {self.damage_type}")
        return self


class Attack(BaseModel):
    """An attack definition; targeting legality remains DM-adjudicated."""
    id: str
    name: str
    kind: str = "melee"
    attack_bonus: int = 0
    reach_ft: int | None = None
    range_ft: int | None = None
    long_range_ft: int | None = None
    damage: list[DamagePart] = Field(default_factory=list)
    effects: list[dict[str, Any]] = Field(default_factory=list)
    description: str = ""


class Sense(BaseModel):
    range_ft: int | None = Field(default=None, ge=0)
    notes: str = ""


class MonsterStatBlock(BaseModel):
    """Full static definition (not mutable encounter state).

    Missing ability scores default to 10; saves default to computed ability
    modifiers, not to zero. An explicit saving-throw override is a TOTAL save
    bonus. Zero remains the neutral fallback for standalone optional numeric
    bonuses (initiative, attack, skills) when no other source is available.
    """
    model_config = ConfigDict(extra="allow")  # preserves importer annotations
    name: str
    size: str = "Medium"
    creature_type: str = "unknown"
    alignment: str = "Unaligned"
    ac: int = Field(default=10, ge=0)
    hp: int = Field(default=1, ge=1)
    hit_dice: str | None = None
    ability_scores: dict[str, int] = Field(default_factory=dict)
    saving_throws: dict[str, int] = Field(default_factory=dict)
    skills: dict[str, int] = Field(default_factory=dict)
    initiative_bonus: int | None = None
    speed: dict[str, int] = Field(default_factory=lambda: {"walk": 30})
    senses: dict[str, Sense] = Field(default_factory=dict)
    passive_perception: int | None = None
    languages: list[str] = Field(default_factory=list)
    cr: str = "0"
    proficiency_bonus: int | None = None
    damage_resistances: list[str] = Field(default_factory=list)
    damage_immunities: list[str] = Field(default_factory=list)
    damage_vulnerabilities: list[str] = Field(default_factory=list)
    condition_immunities: list[str] = Field(default_factory=list)
    abilities: list[dict[str, Any]] = Field(default_factory=list)
    attacks: list[Attack] = Field(default_factory=list)
    actions: list[dict[str, Any]] = Field(default_factory=list)
    bonus_actions: list[dict[str, Any]] = Field(default_factory=list)
    reactions: list[dict[str, Any]] = Field(default_factory=list)
    legendary_actions: list[dict[str, Any]] = Field(default_factory=list)
    description: str = ""
    habitats: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_scores(self):
        unknown = set(self.ability_scores) - set(ABILITIES)
        if unknown or any(type(v) is not int or not 1 <= v <= 30 for v in self.ability_scores.values()):
            raise ValueError("Ability scores must use str/dex/con/int/wis/cha with values 1-30")
        if set(self.saving_throws) - set(ABILITIES):
            raise ValueError("Saving throw overrides require a six-ability key")
        if any(value < 0 for value in self.speed.values()):
            raise ValueError("Speeds cannot be negative")
        return self

    def ability_modifier(self, ability: str) -> int:
        """Return the derived bonus; missing raw scores represent 10 (+0)."""
        if ability not in ABILITIES:
            raise ValueError(f"Unknown ability: {ability}")
        return modifier(self.ability_scores.get(ability, 10))

    def save_bonus(self, ability: str) -> int:
        """Use the explicit 2024 save entry or fall back to ability modifier."""
        return self.saving_throws.get(ability, self.ability_modifier(ability))

    @property
    def initiative_modifier(self) -> int:
        return self.initiative_bonus if self.initiative_bonus is not None else self.ability_modifier("dex")

    @property
    def passive_perception_total(self) -> int:
        if self.passive_perception is not None:
            return self.passive_perception
        return 10 + self.skills.get("perception", self.ability_modifier("wis"))

    def combat_snapshot(self) -> dict[str, Any]:
        """Project full bestiary data into the existing combatant schema.

        Backward-compatible attack_bonus and damage_dice are populated from
        the first attack only; full attack/effect data are also provided for
        advanced engines. The caller stores current HP, conditions, and uses
        separately from this immutable template.
        """
        primary = self.attacks[0] if self.attacks else None
        return {
            "name": self.name, "ac": self.ac, "hp": self.hp, "creature_type": self.creature_type,
            "dex_mod": self.initiative_modifier,
            "speed": self.speed.get("walk", 0),
            "attack_bonus": primary.attack_bonus if primary else 0,
            "damage_dice": primary.damage[0].dice if primary and primary.damage else "0d1",
            "saving_throws": {a: self.save_bonus(a) for a in ABILITIES},
            "damage_resistances": list(self.damage_resistances),
            "damage_immunities": list(self.damage_immunities),
            "damage_vulnerabilities": list(self.damage_vulnerabilities),
            "condition_immunities": list(self.condition_immunities),
            "abilities": copy.deepcopy(self.abilities),
            "monster_details": self.model_dump(),
        }


class MonsterEntry(BaseModel):
    id: str
    name: str
    ruleset: str = "srd_5_2_1"
    source: str = ""
    license: str = ""
    monster: MonsterStatBlock


def validate_monster_entry(raw: dict[str, Any]) -> MonsterEntry:
    """Validate full bestiary metadata plus the executable stat block."""
    entry = MonsterEntry.model_validate(raw)
    if entry.monster.name != entry.name:
        raise ValueError("Entry name and monster name must match")
    return entry
