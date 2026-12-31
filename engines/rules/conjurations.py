"""SRD 5.2.1 conjurations: player direction, DM control, catalog stat blocks.

Only Animate Dead and Create Undead call up independently acting monsters in
this subset. Most 2024 Conjure spells describe zones/spirits, NOT monsters.
The caller/player confirms targets, spell slots, materials, placement and time.
No spell resources, corpses, or scene contents are fabricated or consumed.
"""
from __future__ import annotations

import re
from uuid import uuid4
from typing import Any

from rules_catalog import load_entry, resolve_spell_id
from state_manager import Combatant, Conjuration, GameState

# Exact base-slot creature entitlements from the SRD. Upcast variants need a
# separate choice/rule implementation; don't silently use the base-slot result.
CREATURE_SPELLS = {
    "animate_dead": {"level": 3, "templates": {"skeleton", "zombie"}, "max": 1,
                     "control": "24 hours; DM tracks expiration", "command_range_ft": 60},
    "create_undead": {"level": 6, "templates": {"ghoul"}, "max": 3,
                      "control": "24 hours; DM tracks expiration", "command_range_ft": 120},
}

# Types are explicitly noncreature and never acquire monster attacks.
ZONE_SPELLS = frozenset({
    "conjure_animals", "conjure_celestial", "conjure_elemental", "conjure_fey",
    "conjure_minor_elementals", "conjure_woodland_beings",
})
RESOURCE_SPELLS = frozenset({"create_food_and_water", "create_or_destroy_water"})
REQUIRES_SPECIAL_TEMPLATE = frozenset({"animate_objects", "summon_dragon"})
TRANSPORT_SPELLS = frozenset({"plane_shift", "teleport"})


def _actor(state: GameState, name: str):
    sheet = next((c for c in state.party.characters if c.matches_name(name)), None)
    if sheet is None:
        raise ValueError("A known player character must direct this conjuration")
    return sheet


def _entry(spoken: str) -> dict:
    spell_id = resolve_spell_id(spoken)
    if spell_id is None:
        raise ValueError("Unknown or ambiguous spell")
    return load_entry("spells", spell_id)


def _monster_unit(record: Conjuration, *, initiative: int) -> Combatant:
    """Use SRD monster snapshot; do not synthesize or simplify creature attacks."""
    block = record.snapshot
    speed = block.get("speed", {})
    walk = speed.get("walk", 30) if isinstance(speed, dict) else 30
    return Combatant(name=record.name, initiative=initiative, is_player=False,
                     conjuration_id=record.id, controller=record.caster,
                     monster_id=record.monster_id, hp=record.hp, max_hp=record.max_hp,
                     ac=record.ac, speed=walk if isinstance(walk, int) else 30,
                     saving_throws=block.get("saving_throws", {}),
                     damage_resistances=block.get("damage_resistances", []),
                     damage_immunities=block.get("damage_immunities", []),
                     damage_vulnerabilities=block.get("damage_vulnerabilities", []),
                     condition_immunities=block.get("condition_immunities", []))


def _link_combat(state: GameState, record: Conjuration) -> None:
    combat = state.party.combat
    if not combat.active or combat.encounter_node_id != record.scene_id:
        return
    if any(c.conjuration_id == record.id for c in combat.order):
        return
    # Summons enter after the caster at the caster initiative. This is a DM
    # scheduling convenience; Animate Dead remains a commanded NPC, never a PC.
    caster = next((c for c in combat.order if c.is_player and c.name == record.caster), None)
    unit = _monster_unit(record, initiative=caster.initiative if caster else 0)
    if caster:
        insert = next(i for i, c in enumerate(combat.order) if c is caster) + 1
        while insert < len(combat.order) and combat.order[insert].controller == caster.name:
            insert += 1
    else:
        insert = len(combat.order)
    if insert <= combat.turn_index:
        combat.turn_index += 1
    combat.order.insert(insert, unit)


def sync_creatures(state: GameState) -> None:
    """Mirror encounter damage; no HP reset when combat ends or resumes."""
    for unit in state.party.combat.order:
        if unit.conjuration_id:
            record = next((c for c in state.party.conjurations if c.id == unit.conjuration_id), None)
            if record is not None:
                record.hp = unit.hp


def enter_combat(state: GameState) -> None:
    """Join existing same-scene creatures to a new combat, preserving identity."""
    for record in state.party.conjurations:
        if record.kind == "creature" and record.scene_id == state.party.current_node and record.hp > 0:
            _link_combat(state, record)


def execute_conjuration(state: GameState, args: dict[str, Any]) -> dict:
    """One validated operation. Tool handler owns rollback and persistence."""
    op = args.get("op")
    actor = _actor(state, str(args.get("actor", "")))
    if op in {"direct", "dismiss", "release"}:
        ident = args.get("id")
        entry = next((c for c in state.party.conjurations if c.id == ident), None)
        if entry is None or entry.caster != actor.name:
            raise ValueError("Unknown conjuration or caller is not its controller")
        if op == "direct":
            if entry.kind != "creature" or entry.control != "directed":
                raise ValueError("Only controlled creatures accept player directions")
            command = args.get("command")
            if not isinstance(command, str) or not command.strip() or len(command) > 400:
                raise ValueError("Provide a short player-directed command")
            entry.command = command.strip()
            return {"status": "directed", "id": entry.id, "command": entry.command,
                    "next": "DM chooses the creature's lawful action from its stat block"}
        if op == "release":
            if entry.kind != "creature":
                raise ValueError("Only a controlled creature can be released")
            entry.control = "independent"
            entry.command = ""
            return {"status": "released", "id": entry.id,
                    "next": "DM controls it as an independent creature"}
        state.party.conjurations.remove(entry)
        combat = state.party.combat
        idx = next((i for i, c in enumerate(combat.order) if c.conjuration_id == ident), None)
        if idx is not None:
            combat.order.pop(idx)
            if idx < combat.turn_index:
                combat.turn_index -= 1
            if combat.order:
                combat.turn_index %= len(combat.order)
        return {"status": "dismissed", "id": ident}

    if op not in {"summon", "create"}:
        raise ValueError("Unsupported conjuration operation")
    spell = _entry(str(args.get("spell", "")))
    spell_id = spell["id"]
    if spell_id in TRANSPORT_SPELLS:
        return {"status": "dm_adjudication", "spell": spell_id,
                "reason": "Transport needs destination, planar and arrival adjudication; no location changed"}
    if spell_id in REQUIRES_SPECIAL_TEMPLATE:
        return {"status": "dm_adjudication", "spell": spell_id,
                "reason": "Spell uses its own creature stat block, not a generic monster; no creature created"}
    if op == "summon":
        rule = CREATURE_SPELLS.get(spell_id)
        if rule is None:
            raise ValueError("This SRD spell creates an effect, not an independent monster")
        slot = args.get("slot_level", rule["level"])
        if type(slot) is not int or slot != rule["level"]:
            return {"status": "dm_adjudication", "spell": spell_id,
                    "reason": "Higher-slot creation/control rules require adjudication; no monster created"}
        monster_id = args.get("monster_id")
        if monster_id not in rule["templates"]:
            raise ValueError("Monster choice is not permitted by this spell at this slot level")
        count = args.get("count", 1)
        if type(count) is not int or not 1 <= count <= rule["max"]:
            raise ValueError("Count exceeds SRD base-slot allowance")
        if args.get("confirmed") is not True:
            raise ValueError("Player/DM must confirm valid corpses/bones, materials, time and placement")
        block = load_entry("monsters", monster_id)["monster"]
        for field in ("hp", "ac", "attacks"):
            if field not in block:
                raise ValueError("Incomplete SRD monster template")
        if type(block["hp"]) is not int or block["hp"] < 1:
            raise ValueError("Invalid monster HP")
        created = []
        for _ in range(count):
            ident = uuid4().hex
            display_name = f"{block['name']} ({ident[:6]})"
            record = Conjuration(id=ident, kind="creature", spell_id=spell_id,
                 caster=actor.name, scene_id=state.party.current_node,
                 name=display_name, monster_id=monster_id, hp=block["hp"],
                 max_hp=block["hp"], ac=block["ac"], snapshot=block,
                 control="directed", duration=rule["control"])
            state.party.conjurations.append(record)
            _link_combat(state, record)
            created.append({"id": ident, "name": display_name, "monster_id": monster_id,
                            "ac": record.ac, "hp": record.hp, "attacks": block["attacks"],
                            "default_when_uncommanded": "Dodge and avoid harm"})
        return {"status": "created", "spell": spell_id, "creatures": created,
                "control": "DM operates monsters; player directs them (Bonus Action)",
                "expires": rule["control"], "notes": "DM tracks 24-hour control, command range and valid corpses"}

    if spell_id not in ZONE_SPELLS | RESOURCE_SPELLS:
        raise ValueError("Spell cannot create a typed world effect with this handler")
    if args.get("confirmed") is not True:
        raise ValueError("DM must confirm placement, targets and components")
    description = args.get("description", "")
    if not isinstance(description, str) or not description.strip() or len(description) > 500:
        raise ValueError("Provide a concise description of the declared placement/effect")
    kind = "zone" if spell_id in ZONE_SPELLS else "resource"
    ident = uuid4().hex
    record = Conjuration(id=ident, kind=kind, spell_id=spell_id,
                        caster=actor.name, scene_id=state.party.current_node,
                        name=spell["name"], duration=spell.get("duration", ""),
                        concentration=bool(spell.get("concentration")),
                        details={"description": description.strip()})
    state.party.conjurations.append(record)
    return {"status": "recorded", "kind": kind, "id": ident, "spell": spell_id,
            "duration": record.duration, "concentration": record.concentration,
            "next": "DM adjudicates area, recurring saves, movement and effects; do not invent attacks"}
