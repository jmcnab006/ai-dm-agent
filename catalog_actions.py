"""Safe, atomic entrypoint for data-defined SRD spells and monster abilities.

The DM supplies declared targets, verified player save totals and targeting
adjudication. Only approved effect-handler operations are executable; entries
marked 'manual' fail explicitly. This is a rules executor, not a spatial engine.
"""
from __future__ import annotations

from typing import Any
from combat_engine import roll_damage
from combat_events import find_unit, spend_budget
from effect_handlers import EffectContext, execute_effects, validate_effects
from rules_catalog import load_entry
from state_manager import GameState


def resolve_catalog_action(state: GameState, args: dict[str, Any]) -> dict[str, Any]:
    """Execute one approved catalog entry, returning individual target events.

    All inputs are validated before spending any action. The tool dispatcher
    snapshots and rolls back the whole party state on all raised errors.
    """
    combat = state.party.combat
    if not combat.active or not combat.order:
        raise ValueError("A combat encounter must be active")
    kind = args.get("kind", "spell")
    if kind not in {"spell", "ability"}:
        raise ValueError("kind must be 'spell' or 'ability'")
    key = args.get("id", "")
    entry = load_entry("spells" if kind == "spell" else "abilities", key)
    if kind == "spell" and entry["resolution"] == "manual":
        raise ValueError(f"{entry['name']} requires DM adjudication: {entry.get('notes', '')}")
    if kind == "ability" and entry["trigger"] != "on_action":
        raise ValueError("Triggered abilities cannot be manually invoked as actions")
    actor = find_unit(combat, args["actor"])
    if kind == "ability" and (actor.is_player or not any(a.id == key for a in actor.abilities)):
        raise ValueError("Actor does not possess this catalog ability")
    if actor is not combat.order[combat.turn_index]:
        raise ValueError("It must be the actor's turn")
    if actor.hp <= 0 or actor.action_used or any(x in actor.conditions for x in ("stunned", "paralyzed", "incapacitated", "unconscious")):
        raise ValueError("Actor cannot take an action")
    target_names = args.get("targets")
    if not isinstance(target_names, list) or not 1 <= len(target_names) <= 30 or not all(isinstance(t, str) for t in target_names):
        raise ValueError("Supply 1-30 target names")
    if len({t.casefold() for t in target_names}) != len(target_names):
        raise ValueError("Duplicate targets")
    targets = [find_unit(combat, t) for t in target_names]
    player_saves = args.get("player_saves", {})
    if not isinstance(player_saves, dict):
        raise ValueError("player_saves must be a mapping")
    effects = entry["effects"]
    validate_effects(effects)
    # Strictly disallow unresolved player saving throws BEFORE making changes.
    requires_save = _needs_save(effects)
    if requires_save:
        for target in targets:
            if target.is_player and type(player_saves.get(target.name)) is not int:
                raise ValueError(f"Player saving throw total required for {target.name}")
    dc = args.get("save_dc")
    if kind == "spell" and actor.is_player:
        sheet = next((c for c in state.party.characters if c.name.casefold() == actor.name.casefold()), None)
        if requires_save:
            if not sheet or sheet.spell_save_dc is None:
                raise ValueError("Caster spell_save_dc must be defined on character sheet")
            if dc is not None and dc != sheet.spell_save_dc:
                raise ValueError("Supplied spell DC conflicts with character sheet")
            dc = sheet.spell_save_dc
    if requires_save and (type(dc) is not int or dc < 1):
        raise ValueError("A known spell/ability save DC is required")
    # Explicit targeting confirmation: 2024 range/cover/line of sight remain
    # human/AI adjudicated, never silently assumed by this subsystem.
    if not args.get("targets_confirmed", False):
        raise ValueError("Confirm declared targets satisfy spell range/shape/visibility rules")
    # Many area spells use one damage roll shared among targets. The catalog's
    # leading set_damage step is rolled exactly once before per-target saves.
    shared_damage = None
    targeted_effects = effects
    if effects and effects[0].get("op") == "set_damage" and "dice" in effects[0]:
        shared_damage = roll_damage(effects[0]["dice"])
        targeted_effects = effects[1:]
    spend_budget(combat, actor, "action")
    outcomes = []
    for target in targets:
        values = {"save_dc": dc}
        if shared_damage is not None:
            values["damage"] = shared_damage
        ctx = EffectContext(state=state, actor=actor, target=target,
                            player_saves=player_saves, values=values)
        execute_effects(ctx, targeted_effects)
        outcomes.append({"target": target.name, "events": ctx.events,
                         "remaining_hp": target.hp})
    # Persistent character HP is a mirror of the combatant HP while fighting.
    for unit in combat.order:
        if unit.is_player:
            sheet = next((c for c in state.party.characters if c.name.casefold() == unit.name.casefold()), None)
            if sheet:
                sheet.hp = unit.hp
    state.save_party()
    return {"kind": kind, "id": key, "actor": actor.name,
            "shared_damage_roll": shared_damage, "targets": outcomes,
            "targeting_adjudicated": True,
            "limits": "Spell slots, components, concentration, geometry and exceptional spell text require DM handling unless modeled separately"}


def _needs_save(effects: list[dict]) -> bool:
    for effect in effects:
        if effect["op"] == "saving_throw":
            return True
        for key in ("effects", "on_success", "on_failure", "on_zero", "on_nonzero"):
            if _needs_save(effect.get(key, [])):
                return True
    return False


def trigger_monster_effects(state: GameState, unit, trigger: str, *,
                            damage_type: str | None = None, critical: bool = False,
                            damage: int = 0) -> list[dict]:
    """Execute reusable passive graphs attached to monster templates.

    This runs AFTER the legacy deterministic damage pipeline. Existing
    undead_fortitude and regeneration handlers are left untouched, preventing
    double invocation. A once-per-encounter trigger is persisted on the unit.
    """
    if unit.is_player:
        return []
    emitted = []
    for ability in unit.abilities:
        mechanics = ability.mechanics
        if ability.id in {"undead_fortitude", "regeneration"} and not mechanics.get("effects"):
            continue
        if mechanics.get("trigger") != trigger:
            continue
        if damage_type and damage_type in mechanics.get("unless_damage_types", []):
            continue
        if critical and mechanics.get("unless_critical"):
            continue
        consumed = unit.effect_state.setdefault("triggered_once", [])
        if mechanics.get("once_per_encounter") and ability.id in consumed:
            continue
        effects = mechanics.get("effects", [])
        validate_effects(effects)
        ctx = EffectContext(state=state, actor=unit, target=unit,
                            values={"last_damage": damage, "damage_type": damage_type,
                                    "critical": critical})
        execute_effects(ctx, effects)
        emitted.append({"ability": ability.id, "trigger": trigger, "events": ctx.events})
        if mechanics.get("once_per_encounter"):
            consumed.append(ability.id)
    return emitted
