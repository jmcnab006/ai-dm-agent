"""Source-owned StatusEffect queries, roll modifiers and restrictions.

Effects live in the existing persisted ``active_effects`` collection. This
module never starts another duration or concentration clock. No arbitrary
expressions or source-provided Python can run through its small vocabulary.
"""
from __future__ import annotations

import random
import re
from typing import Any
from pydantic import BaseModel, Field


class StatusEffect(BaseModel):
    id: str
    name: str
    source: str
    caster: str | None = None
    group_id: str | None = None
    concentration: bool = False
    modifiers: list[dict[str, Any]] = Field(default_factory=list)
    restrictions: list[str] = Field(default_factory=list)
    escape: dict[str, Any] | None = None
    terrain: dict[str, Any] | None = None

    model_config = {"extra": "allow"}


ROLL_KINDS = frozenset({"attack_roll", "saving_throw", "ability_check"})
RESTRICTIONS = frozenset({"no_reactions", "action_or_bonus", "one_attack", "somatic_failure_25", "half_speed", "forced_dash", "no_bonus_actions", "directed_movement"})


def active_statuses(unit) -> list[dict]:
    """Return active source records; never merge two distinct spell instances."""
    return unit.effect_state.get("active_effects", [])


def validate_roll_modifier(modifier):
    from engines.rules.resolution import SKILLS
    if not isinstance(modifier, dict) or modifier.get("kind") not in ROLL_KINDS:
        raise ValueError("Invalid status modifier kind")
    dice = modifier.get("dice")
    if dice is not None:
        if not isinstance(dice, str) or not re.fullmatch(r"[+-]?[1-9]d(?:4|6|8|10|12|20)", dice) or "value" in modifier:
            raise ValueError("Invalid status modifier dice")
    elif type(modifier.get("value")) is not int or not -20 <= modifier["value"] <= 20:
        raise ValueError("Invalid status modifier value")
    if modifier.get("ability") not in {None, "str", "dex", "con", "int", "wis", "cha"}:
        raise ValueError("Invalid modifier ability")
    if modifier.get("skill") not in (None, "$effect_choice", *SKILLS):
        raise ValueError("Invalid modifier skill")
    if modifier.get("skill") is not None and modifier["kind"] != "ability_check":
        raise ValueError("Skill filter requires ability check")


def roll_modifier(unit, kind: str, *, ability: str | None = None, skill: str | None = None,
                  reported_total: int | None = None) -> dict:
    """Apply automatic source-owned bonuses to pre-effect totals for every actor."""
    if kind not in ROLL_KINDS:
        raise ValueError("Unknown roll type")
    modifiers, adjustment, seen = [], 0, set()
    for effect in reversed(active_statuses(unit)):
        key = (effect.get("name", "").casefold(), effect.get("source"))
        if key in seen:
            continue
        applicable = []
        for m in effect.get("modifiers", []):
            wanted = m.get("skill")
            if wanted == "$effect_choice":
                wanted = str(effect.get("choice") or "").casefold()
            if m.get("kind") == kind and m.get("ability") in (None, ability) and wanted in (None, skill):
                validate_roll_modifier(m)
                applicable.append(m)
        if not applicable:
            continue
        seen.add(key)
        for m in applicable:
            dice = m.get("dice")
            rolls = []
            if dice:
                count, sides = dice.lstrip("+-").split("d")
                rolls = [random.randint(1, int(sides)) for _ in range(int(count))]
                change = sum(rolls) * (-1 if dice.startswith("-") else 1)
            else:
                change = m["value"]
            adjustment += change
            modifiers.append({"source_id": effect["id"], "name": effect["name"],
                              "delta": change, "dice": dice, "rolls": rolls,
                              "die": sum(rolls) if rolls else None, "player_applies": False})
    return {"modifier": adjustment, "breakdown": modifiers,
            "total": reported_total + adjustment if reported_total is not None else None,
            "player_report_includes_modifiers": False}


def has_restriction(unit, restriction: str) -> bool:
    if restriction not in RESTRICTIONS:
        raise ValueError("Unknown status restriction")
    return any(restriction in effect.get("restrictions", []) for effect in active_statuses(unit))


def action_allowed(unit, kind: str, *, declared_action: str | None = None,
                   no_safe_route: bool = False) -> None:
    """NPC action budget enforcement; player turns remain on the honor system."""
    if unit.effect_state.get("behavior_pending") and kind in {"action", "bonus_action", "reaction"}:
        raise ValueError("Turn behavior event must be resolved before acting")
    if kind == "bonus_action" and has_restriction(unit, "no_bonus_actions"):
        raise ValueError("Status prevents Bonus Actions")
    if kind == "action" and has_restriction(unit, "forced_dash") and declared_action != "Dash" and not no_safe_route:
        raise ValueError("Status requires the Dash action unless the DM confirms no safe route")
    turn = unit.effect_state.get("turn_behavior")
    if turn and turn.get("token") == unit.effect_state.get("current_turn_token"):
        outcome = turn["outcome"]
        if kind == "action" and (outcome in {"random_movement", "no_action"} or
                                  outcome == "melee_attack" and declared_action != "Melee Attack"):
            raise ValueError("Turn behavior restricts the selected action")
        if kind == "bonus_action":
            raise ValueError("Turn behavior prevents Bonus Actions")
    if kind == "reaction" and has_restriction(unit, "no_reactions"):
        raise ValueError("Status prevents reactions")
    if not unit.is_player and has_restriction(unit, "action_or_bonus"):
        if kind == "action" and unit.bonus_action_used or kind == "bonus_action" and unit.action_used:
            raise ValueError("Status permits action or bonus action, not both")


def attack_limit(unit) -> int | None:
    return 1 if has_restriction(unit, "one_attack") else None


def remove_status(unit, instance_id: str) -> dict:
    """Remove precisely one source; preserve other contributors to conditions."""
    from engines.combat.persistent_effects import remove_effect_stats
    current = active_statuses(unit)
    entry = next((item for item in current if item["id"] == instance_id), None)
    if entry is None:
        raise ValueError("Status effect instance not found")
    current.remove(entry)
    remove_effect_stats(unit, entry)
    return {"id": instance_id, "name": entry["name"], "target": unit.name}


def escape_status(combat, actor, effect_id: str, *, player_total: int | None = None,
                  check_bonus: int | None = None) -> dict:
    """Attempt an explicit Action escape; no repeat save is invented."""
    from combat_events import spend_budget
    effect = next((e for e in active_statuses(actor) if e["id"] == effect_id), None)
    if effect is None or not effect.get("escape"):
        raise ValueError("No escape action is available for this status")
    spec = effect["escape"]
    if spec.get("kind") != "athletics" or spec.get("cost") != "action":
        raise ValueError("Unsupported escape contract")
    if actor.is_player:
        if type(player_total) is not int:
            raise ValueError("Player must report Strength (Athletics) check total")
        total, natural = player_total, None
    else:
        if type(check_bonus) is not int or not -20 <= check_bonus <= 30:
            raise ValueError("DM must confirm NPC Athletics modifier")
        natural = random.randint(1, 20)
        total = natural + check_bonus
    # Check the action budget before mutating any effect or rolling again.
    budget = spend_budget(combat, actor, "action")
    success = total >= spec["dc"]
    removed = remove_status(actor, effect_id) if success else None
    return {"type": "status_escape", "target": actor.name, "effect_id": effect_id,
            "check": "Strength (Athletics)", "natural": natural, "total": total,
            "dc": spec["dc"], "success": success, "budget": budget, "removed": removed}


def resolve_turn_behavior(unit, event: dict) -> dict:
    """DM-roll a catalog-whitelisted behavior table once per turn.

    Player attack/save rolls remain player-reported. The table roll itself is
    not an attack or saving throw, so the DM owns the random decision.
    """
    if event.get("behavior") != "confused_d10":
        raise ValueError("Unknown persisted behavior table")
    value = random.randint(1, 10)
    outcome = ("random_movement" if value == 1 else "no_action" if value <= 6
               else "melee_attack" if value <= 8 else "free_choice")
    direction = None
    if value == 1:
        direction = ("north", "east", "south", "west")[random.randint(1, 4) - 1]
    unit.effect_state.pop("behavior_pending", None)
    unit.effect_state["turn_behavior"] = {"effect_id": event["effect_id"],
                                           "token": unit.effect_state.get("current_turn_token"),
                                           "outcome": outcome, "direction": direction}
    return {"status": "resolved", "event_id": event["id"], "target": unit.name,
            "d10": value, "outcome": outcome, "direction": direction,
            "note": "DM confirms reachable movement and melee targets; do not invent geometry."}


DIRECTIONS = frozenset({"north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"})

def direct_status(combat, caster, effect_id: str, direction: str) -> dict:
    """Spend one Bonus Action to assign a horizontal direction to one casting.

    Does not infer which route is safe or move a creature for the DM.
    """
    from combat_events import spend_budget
    if direction not in DIRECTIONS:
        raise ValueError("Direction must be a horizontal compass direction")
    linked = [(unit, e) for unit in combat.order for e in active_statuses(unit)
              if e.get("id") == effect_id]
    if len(linked) != 1 or linked[0][1].get("caster") != caster.name:
        raise ValueError("No owned status effect with the specified ID")
    source = linked[0][1]
    if "directed_movement" not in source.get("restrictions", []):
        raise ValueError("Status does not permit directed movement")
    group = source.get("group_id")
    recipients = [(unit, e) for unit in combat.order for e in active_statuses(unit)
                  if e.get("group_id") == group and e.get("name") == source["name"]
                  and "directed_movement" in e.get("restrictions", [])]
    budget = spend_budget(combat, caster, "bonus_action")
    for unit, effect in recipients:
        effect["direction"] = direction
    return {"status": "direction_declared", "direction": direction,
            "targets": [unit.name for unit, _ in recipients], "budget": budget,
            "note": "DM confirms safest route and distance when each target moves."}

def complete_status_movement(combat, target, effect_id: str, *, confirmed: bool) -> dict:
    """Queue a repeated save once, only after confirmed directed movement."""
    from uuid import uuid4
    if confirmed is not True:
        raise ValueError("DM must confirm completed directed movement")
    if combat.order[combat.turn_index] is not target or combat.turn_phase == "end_turn":
        raise ValueError("Directed movement must finish during the target's active turn")
    effect = next((e for e in active_statuses(target) if e["id"] == effect_id), None)
    if not effect or not effect.get("post_move_save") or not effect.get("direction"):
        raise ValueError("No active directed-movement obligation and save")
    token = f"{combat.round_num}:{combat.turn_index}:{target.name.casefold()}:move"
    if effect.get("last_movement_save") == token:
        raise ValueError("Movement save already queued for this turn")
    save = effect["post_move_save"]
    event = {"id": uuid4().hex, "effect_id": effect["id"], "type": "effect_save_due",
             "effect": effect["name"], "target": target.name, "status": "pending",
             "turn": token, "ability": save["ability"], "dc": save["dc"],
             "amount": None, "damage_type": None, "half_on_success": False}
    combat.effect_events.append(event)
    effect["last_movement_save"] = token
    direction = effect.pop("direction")
    return {"status": "save_due", "direction": direction, "target": target.name,
            "event": event, "note": "The DM confirmed the directed movement; resolve the saving throw."}
