"""Canonical, validated character resource edits and declared rest resolution.

This module owns mechanical changes; inventory cannot represent character resources.
"""
from __future__ import annotations

from engines.narrative.exploration_clock import advance_exploration
from engines.rules.mechanical_events import MechanicalContext, dispatch


def _character(state, name):
    result = next((c for c in state.party.characters if c.matches_name(name)), None)
    if result is None:
        raise ValueError(f"Unknown character: {name}")
    return result


def _targets(state, names):
    if names == "all":
        targets = list(state.party.characters)
    elif isinstance(names, list) and names and all(isinstance(n, str) for n in names):
        targets = [_character(state, n) for n in names]
    else:
        raise ValueError("targets must be 'all' or a nonempty array of character names")
    if len({c.name.casefold() for c in targets}) != len(targets):
        raise ValueError("Duplicate character target")
    return targets


def _sync_hp(state, character, previous):
    """Keep the active combatant in sync with the authoritative sheet."""
    from combat_events import apply_condition, remove_condition, concentration_after_damage
    from engines.combat.persistent_effects import expire_caster_effects, expire_character_concentration
    unit = next((c for c in state.party.combat.order
                 if c.is_player and c.name.casefold() == character.name.casefold()), None)
    if unit is not None and state.party.combat.active:
        unit.hp = character.hp
        if character.hp == 0:
            apply_condition(unit, "unconscious")
        elif previous == 0 and character.hp > 0:
            remove_condition(unit, "unconscious")
            unit.death_successes = unit.death_failures = 0
            unit.stable = False
        if character.hp < previous:
            outcome = concentration_after_damage(state, unit, previous - character.hp)
            if outcome and outcome.get("status") == "broken":
                expire_caster_effects(state.party.combat, unit)
        character.concentration = unit.concentration.copy() if unit.concentration else None
        character.pending_concentration_dc = unit.pending_concentration_dc
    elif character.hp < previous and character.concentration:
        if character.hp == 0:
            character.concentration = None
            character.pending_concentration_dc = None
            expire_character_concentration(state.party)
        else:
            character.pending_concentration_dc = min(30, max(10, (previous - character.hp) // 2))
    return {"character": character.name, "before": previous, "after": character.hp,
            "max_hp": character.max_hp}


def modify_character(state, *, attribute, operation, targets, value=None, reason=None):
    """Validated DM resource edits. Explicit operations only; no arbitrary setattr."""
    if attribute not in ("hp", "temp_hp", "max_hp", "exhaustion"):
        raise ValueError("Unsupported mutable attribute; expected hp, temp_hp, max_hp, or exhaustion")
    if operation not in ("set", "increase", "decrease", "restore"):
        raise ValueError("Unsupported resource operation")
    if operation == "restore":
        if attribute != "hp" or value is not None:
            raise ValueError("restore requires hp and no value")
    elif type(value) is not int or value < 0:
        raise ValueError("Resource value must be a nonnegative integer")
    if attribute == "max_hp" and operation != "set":
        raise ValueError("max_hp requires an explicit set")
    if attribute in {"temp_hp", "exhaustion"} and operation == "restore":
        raise ValueError("Temporary HP cannot be restored")
    selected = _targets(state, targets)
    # Compute every proposed update before changing anything.
    proposed = []
    for char in selected:
        old = getattr(char, attribute, 0)
        if operation == "restore":
            new = char.max_hp
        elif operation == "set":
            new = value
        elif operation == "increase":
            new = old + value
        else:
            new = max(0, old - value)
        if attribute == "hp":
            new = min(char.max_hp, new)
        if attribute == "max_hp" and new < 1:
            raise ValueError("max_hp must be positive")
        if attribute == "temp_hp" and new < 0:
            raise ValueError("temp_hp cannot be negative")
        if attribute == "exhaustion" and not 0 <= new <= 6:
            raise ValueError("exhaustion must be between 0 and 6")
        proposed.append((char, old, new))
    changed = []
    for char, old, new in proposed:
        if attribute == "temp_hp":
            # Character model may not have a dedicated temporary HP field yet.
            char.temp_hp = new
            char.effect_state["temporary_hp"] = new
            unit = next((u for u in state.party.combat.order if u.is_player and u.name.casefold() == char.name.casefold()), None)
            if unit is not None and state.party.combat.active:
                unit.effect_state["temporary_hp"] = new
            changed.append({"character": char.name, "before": old, "after": new})
        elif attribute == "exhaustion":
            char.exhaustion = new
            changed.append({"character": char.name, "before": old, "after": new})
        elif attribute == "max_hp":
            char.max_hp = new
            previous_hp = char.hp
            char.hp = min(char.hp, new)
            changed.append({"character": char.name, "before": old, "after": new,
                            "hp": _sync_hp(state, char, previous_hp)})
        else:
            char.hp = new
            changed.append(_sync_hp(state, char, old))
    state.save_party()
    return {"status": "ok", "attribute": attribute, "operation": operation,
            "changes": changed, "reason": reason}


def take_rest(state, *, kind, targets="all", hit_dice=None, reason=None):
    """Apply only deterministic rest effects; player-declared Hit Die totals are required.

    The app does not assume class-specific spell-slot inventories or invent rolled
    Hit Dice. A short rest heals only when the player supplies an allocated roll.
    """
    if kind not in ("short", "long"):
        raise ValueError("Rest kind must be short or long")
    if state.party.combat.active:
        raise ValueError("Finish combat before taking a rest")
    selected = _targets(state, targets)
    if any(c.hp == 0 for c in selected):
        raise ValueError("A creature must have at least 1 HP to begin a rest")
    declared = hit_dice if hit_dice is not None else []
    if not isinstance(declared, list) or (kind == "long" and declared):
        raise ValueError("Hit Dice declarations are only permitted for short rests")
    allocations = {}
    for entry in declared:
        if not isinstance(entry, dict) or set(entry) != {"character", "die", "count", "healing"}:
            raise ValueError("Hit Dice entries require character, die, count, and healing")
        c = _character(state, entry["character"])
        if c not in selected or c.name in allocations:
            raise ValueError("Duplicate or nonparticipant Hit Dice declaration")
        die, count, healing = entry["die"], entry["count"], entry["healing"]
        if type(count) is not int or count < 1 or type(healing) is not int or healing < 0:
            raise ValueError("Hit Dice count and healing must be nonnegative integers")
        pool = next((p for p in c.hit_dice if p["die"] == die), None)
        if not pool or count > pool["total"] - pool["spent"]:
            raise ValueError(f"Insufficient available Hit Dice for {c.name}")
        allocations[c.name] = (pool, count, healing)
    # Advancing the clock performs expiry and saves once. All inputs validated.
    elapsed = advance_exploration(state, activity="interact", seconds=3600 if kind == "short" else 28800)
    outcomes = []
    triggered = []
    for c in selected:
        previous = c.hp
        if kind == "long":
            c.hp = c.max_hp
            c.temp_hp = 0
            c.effect_state["temporary_hp"] = 0
            # SRD 5.2.1: a Long Rest restores ALL spent Hit Point Dice.
            for pool in c.hit_dice:
                pool["spent"] = 0
            # A long rest removes one Exhaustion level only if represented.
            if hasattr(c, "exhaustion") and type(c.exhaustion) is int:
                c.exhaustion = max(0, c.exhaustion - 1)
        elif c.name in allocations:
            pool, count, healing = allocations[c.name]
            pool["spent"] += count
            c.hp = min(c.max_hp, c.hp + healing)
        triggered.extend(dispatch(MechanicalContext(state, c, c, event=f"{kind}_rest_completed")))
        outcomes.append(_sync_hp(state, c, previous))
    state.save_party()
    return {"status": "ok", "rest": kind, "elapsed": elapsed,
            "characters": outcomes, "reason": reason,
            "events": [{"type": f"{kind}_rest_completed", "targets": [c.name for c in selected]}, *triggered],
            "note": "Untracked spell slots and class resources are player-managed; no rolls were invented."}


def activate_feature(state, sheet, entry, args):
    """Execute an owned, resource-backed feature through the effect registry."""
    from combat_events import find_unit, spend_budget, _incapacitated
    from effect_handlers import execute_effects
    if sheet is None or sheet.hp <= 0:
        raise ValueError("Feature requires a living player character")
    spec = entry["activation"]
    owned = [f for f in sheet.features if f.get("id") == entry["id"]]
    if len(owned) != 1:
        raise ValueError("Character does not possess this feature")
    feature = owned[0]
    pool_id = spec.get("pool", entry["id"])
    pools = [f for f in sheet.features if f.get("id") == pool_id]
    if len(pools) != 1:
        raise ValueError("Missing or ambiguous shared resource pool")
    feature = pools[0]
    class_name = spec.get("class")
    levels = sheet.class_levels
    class_level = levels.get(class_name, 0) if levels else (sheet.level if sheet.class_name.casefold() == (class_name or "").casefold() else 0)
    if class_name and class_level < spec.get("min_level", 1):
        raise ValueError("Insufficient class level")
    maximum, remaining = feature.get("max_uses"), feature.get("uses_remaining")
    if type(maximum) is not int or type(remaining) is not int or not 0 <= remaining <= maximum:
        raise ValueError("Feature requires a valid resource pool")
    cost = args.get("resource_amount", 1) if spec["cost"] == "chosen" else spec["cost"]
    if type(cost) is not int or not 1 <= cost <= remaining:
        raise ValueError("Insufficient feature resources or invalid expenditure")
    names = args.get("targets", [sheet.name])
    if not isinstance(names, list) or len(names) != 1 or not isinstance(names[0], str):
        raise ValueError("Feature requires exactly one target")
    combat = state.party.combat
    actor = find_unit(combat, sheet.name) if combat.active else sheet
    target = find_unit(combat, names[0]) if combat.active else _character(state, names[0])
    if spec["target"] == "self" and target is not actor:
        raise ValueError("Feature targets self only")
    if target is not actor and args.get("targets_confirmed") is not True:
        raise ValueError("DM must confirm target eligibility and reach")
    if any(e.get("op") == "remove_condition" and e["condition"] not in target.conditions for e in entry["effects"]):
        raise ValueError("Target does not have the condition")
    if spec.get("combat_only") and not combat.active:
        raise ValueError("Feature requires combat")
    if combat.active:
        if actor is not combat.order[combat.turn_index] or actor.hp <= 0 or _incapacitated(actor):
            raise ValueError("Feature requires an eligible active combatant")
        if spec["budget"] != "free" and getattr(actor, spec["budget"] + "_used"):
            raise ValueError("Feature action budget already spent")
        if spec["budget"] != "free":
            spend_budget(combat, actor, spec["budget"])
    ctx = MechanicalContext(state, actor, target, values={"resource_spent": cost, "class_level": class_level}, combat=combat if combat.active else None)
    execute_effects(ctx, entry["effects"])
    feature["uses_remaining"] -= cost
    if combat.active and target.is_player:
        target_sheet = _character(state, target.name)
        previous = target_sheet.hp
        target_sheet.hp = target.hp
        target_sheet.conditions = list(target.conditions)
        target_sheet.timed_conditions = target.timed_conditions.copy()
        _sync_hp(state, target_sheet, previous)
    state.save_party()
    return {"status": "resolved", "kind": "ability", "id": entry["id"], "actor": sheet.name,
            "target": target.name, "events": ctx.events, "resource_spent": cost,
            "uses_remaining": feature["uses_remaining"]}
