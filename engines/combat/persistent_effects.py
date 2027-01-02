"""Persistent effects register and dispatch declarative triggers."""
from __future__ import annotations

from uuid import uuid4

from state_manager import CombatState, Combatant

PHASES = frozenset({"start", "end"})


def add_effect(combat: CombatState, target: Combatant, *, name: str, source: str,
               caster: Combatant | None = None, rounds: int | None = None,
               expires_at: str = "end",
               concentration: bool = False, group_id: str | None = None,
               ac_bonus: int = 0, speed_bonus: int = 0,
               guidance: str | None = None, capability: str | None = None,
               choice: str | None = None, resistance: list[str] | None = None,
               condition: str | None = None, restriction: str | None = None,
               caster_expiry: str | None = None, skill_bonus: int = 0,
               dm_note: str | None = None, triggers: list[dict] | None = None,
               restrictions: list[str] | None = None, escape: dict | None = None,
               terrain: dict | None = None) -> dict:
    """Register an effect with explicit timings and optional repeated triggers.

    """
    if not isinstance(name, str) or not name.strip() or not isinstance(source, str):
        raise ValueError("Effect name/source required")
    if rounds is not None and (type(rounds) is not int or rounds < 1):
        raise ValueError("rounds must be positive")
    if expires_at not in PHASES:
        raise ValueError("Invalid trigger/expiry phase")
    if concentration and (caster is None or not caster.name):
        raise ValueError("Concentration requires a caster")
    if type(ac_bonus) is not int or abs(ac_bonus) > 30 or type(speed_bonus) is not int or abs(speed_bonus) > 120:
        raise ValueError("Invalid bounded persistent modifier")
    if target.speed + speed_bonus < 0 or target.ac + ac_bonus < 0:
        raise ValueError("Persistent modifier would make a stat negative")
    if caster_expiry not in {None, "start", "end"}:
        raise ValueError("Invalid caster-relative expiry")
    if condition is not None and condition not in {"blinded", "deafened", "poisoned", "paralyzed", "restrained", "frightened", "charmed"}:
        raise ValueError("Unsupported persistent condition")
    if restriction is not None and restriction not in {"no_healing", "no_opportunity_attacks", "no_invisibility", "next_attack_disadvantage"}:
        raise ValueError("Unsupported restriction")
    if capability is not None and (not isinstance(capability, str) or not capability.isidentifier() or len(capability) > 64):
        raise ValueError("Invalid capability")
    if choice is not None and (not isinstance(choice, str) or len(choice) > 80):
        raise ValueError("Invalid effect choice")
    if type(skill_bonus) is not int or not 0 <= skill_bonus <= 30:
        raise ValueError("Invalid skill bonus")
    if resistance is not None:
        from combat_engine import DAMAGE_TYPES
        if not isinstance(resistance, list) or any(x not in DAMAGE_TYPES for x in resistance):
            raise ValueError("Invalid resistance type")
    from engines.rules.status_effects import RESTRICTIONS
    if not isinstance(triggers or [], list) or len(triggers or []) > 8:
        raise ValueError("Invalid status modifiers")
    from engines.rules.mechanical_events import validate_trigger
    for modifier in triggers or []:
        validate_trigger(modifier)
    if not isinstance(restrictions or [], list) or any(r not in RESTRICTIONS for r in restrictions or []):
        raise ValueError("Unsupported status restriction")
    if escape is not None and (not isinstance(escape, dict) or escape.get("kind") != "athletics"
            or escape.get("cost") != "action" or type(escape.get("dc")) is not int or escape["dc"] < 1):
        raise ValueError("Unsupported status escape")
    if terrain is not None and (not isinstance(terrain, dict) or terrain.get("type") != "difficult"
            or terrain.get("shape") != "square" or terrain.get("size_ft") != 20
            or not isinstance(terrain.get("location"), str) or not terrain["location"].strip()):
        raise ValueError("Terrain requires a confirmed 20-foot square location")
    if condition and condition in {c.casefold() for c in target.condition_immunities}:
        return {"type": "effect_immune", "target": target.name, "effect": name}
    ident = uuid4().hex
    if concentration:
        from combat_events import begin_concentration
        if group_id is None:
            group_id = uuid4().hex
        if not caster.concentration or caster.concentration.get("instance_id") != group_id:
            begin_concentration(caster, name, rounds)
            caster.concentration["instance_id"] = group_id
            caster.pending_concentration_dc = None
            expire_caster_effects(combat, caster)
    # Identical spell effects don't stack. Replace older instances and undo
    # their reversible modifiers before applying the new instance.
    active = target.effect_state.setdefault("active_effects", [])
    for previous in list(active):
        if (previous["name"].casefold() == name.casefold()
                and previous.get("caster") == (caster.name if caster else None)):
            remove_effect_stats(target, previous)
            active.remove(previous)
    # Condition ownership avoids erasing an unrelated pre-existing condition.
    condition_added = bool(condition and condition not in target.conditions)
    if condition_added:
        target.conditions.append(condition)
    # Named spell modifiers don't stack across different casters. Keep each
    # casting as a distinct source so the remaining one takes over on expiry.
    duplicate = any(e.get("name", "").casefold() == name.casefold() and
                    e.get("source") == source for e in active)
    applied_ac = 0 if duplicate else ac_bonus
    applied_speed = 0 if duplicate else speed_bonus
    target.ac += applied_ac
    target.speed += applied_speed
    if "half_speed" in (restrictions or []) and "movement_remaining" in target.effect_state:
        target.effect_state["movement_remaining"] = min(
            target.effect_state["movement_remaining"], target.speed // 2)
    entry = {"id": ident, "name": name, "source": source,
             "caster": caster.name if caster else None, "concentration": concentration,
             "group_id": group_id, "ac_bonus": ac_bonus, "speed_bonus": speed_bonus,
             "applied_ac_bonus": applied_ac, "applied_speed_bonus": applied_speed,
             "guidance": guidance, "capability": capability, "choice": choice,
             "resistance": resistance or [], "condition": condition,
             "condition_added": condition_added, "restriction": restriction,
             "caster_expiry": caster_expiry, "skill_bonus": skill_bonus,
             "dm_note": dm_note,
             "triggers": triggers or [],
             "restrictions": restrictions or [], "escape": escape, "terrain": terrain,
             "cast_round": combat.round_num if combat.active else None,
             "cast_turn_index": combat.turn_index if combat.active else None,
             "rounds": rounds, "expires_at": expires_at,
             "expires_at_seconds": None,
             "triggered_at": None}
    active.append(entry)
    return {"type": "effect_started", "target": target.name, "id": ident, "effect": name}


def remove_effect_stats(target: Combatant, effect: dict) -> None:
    """Undo only modifiers owned by this instance; safe for replacement/expiry."""
    current_ac = effect.get("applied_ac_bonus", effect.get("ac_bonus", 0))
    current_speed = effect.get("applied_speed_bonus", effect.get("speed_bonus", 0))
    same_spell = next((e for e in target.effect_state.get("active_effects", [])
        if e is not effect and e.get("name", "").casefold() == effect.get("name", "").casefold()
           and e.get("source") == effect.get("source")), None)
    if same_spell and (current_ac or current_speed):
        # Transfer the active named spell bonus to the remaining source.
        next_ac, next_speed = same_spell.get("ac_bonus", 0), same_spell.get("speed_bonus", 0)
        target.ac += next_ac - current_ac
        target.speed += next_speed - current_speed
        same_spell["applied_ac_bonus"] = next_ac
        same_spell["applied_speed_bonus"] = next_speed
    else:
        target.ac -= current_ac
        target.speed -= current_speed
    if target.effect_state.get("turn_behavior", {}).get("effect_id") == effect.get("id"):
        target.effect_state.pop("turn_behavior", None)
    condition = effect.get("condition")
    if condition and effect.get("condition_added"):
        remaining = [e for e in target.effect_state.get("active_effects", [])
                     if e is not effect and e.get("condition") == condition]
        if remaining:
            remaining[0]["condition_added"] = True
        elif condition in target.conditions:
            target.conditions.remove(condition)


def expire_caster_effects(combat: CombatState, caster: Combatant) -> None:
    """Eagerly remove all concentration children when a caster loses concentration."""
    for target in combat.order:
        active = target.effect_state.get("active_effects", [])
        kept = []
        for effect in active:
            if effect.get("concentration") and effect.get("caster") == caster.name and (
                not caster.concentration or effect.get("group_id") != caster.concentration.get("instance_id")
            ):
                remove_effect_stats(target, effect)
            else:
                kept.append(effect)
        target.effect_state["active_effects"] = kept

def expire_character_concentration(party) -> None:
    """Clean concentration-linked effects on persistent sheets immediately.

    Safe outside combat; no invented rolls or untracked campaign clock.
    """
    for target in party.characters:
        kept = []
        for effect in target.effect_state.get("active_effects", []):
            caster = next((c for c in party.characters if c.name == effect.get("caster")), None)
            if effect.get("concentration") and (caster is None or not caster.concentration
                    or effect.get("group_id", effect["id"]) != caster.concentration.get("instance_id")):
                remove_effect_stats(target, effect)
            else:
                kept.append(effect)
        target.effect_state["active_effects"] = kept

def expire_caster_turn_effects(combat: CombatState, caster: Combatant, phase: str) -> list[dict]:
    """Expire riders at the caster turn boundary, not at the recipient boundary."""
    expired = []
    if phase not in PHASES:
        raise ValueError("Invalid phase")
    for target in combat.order:
        active = target.effect_state.get("active_effects", [])
        for effect in list(active):
            if (effect.get("caster") == caster.name and effect.get("caster_expiry") == phase
                    and effect.get("cast_round") is not None):
                # A spell cast on the caster's turn must survive that turn's end.
                # The boundary is the *next* matching turn, not the current one.
                if (effect.get("cast_round") == combat.round_num
                        and effect.get("cast_turn_index") == combat.turn_index):
                    continue
                active.remove(effect)
                remove_effect_stats(target, effect)
                expired.append({"type": "effect_expired", "effect": effect["name"],
                                "target": target.name, "reason": "caster_turn_boundary"})
    return expired


def tick_effects(state, target: Combatant, phase: str) -> list[dict]:
    """Dispatch each effect once per target turn and phase."""
    if phase not in PHASES:
        raise ValueError("Invalid phase")
    combat = state.party.combat
    events, kept = [], []
    token = f"{combat.round_num}:{combat.turn_index}:{target.name.casefold()}:{phase}"
    for effect in list(target.effect_state.get("active_effects", [])):
        if effect not in target.effect_state.get("active_effects", []):
            continue
        caster = next((u for u in combat.order if u.name == effect.get("caster")), None)
        if effect.get("concentration") and (caster is None or not caster.concentration or caster.concentration.get("instance_id") != effect.get("group_id", effect["id"])):
            remove_effect_stats(target, effect)
            events.append({"type": "effect_expired", "effect": effect["name"], "target": target.name, "reason": "concentration_ended"})
            continue
        first_tick = effect.get("last_tick") != token
        if first_tick:
            effect["last_tick"] = token
            from engines.rules.mechanical_events import execute_triggers, MechanicalContext
            event_name = "turn_started" if phase == "start" else "turn_ended"
            ctx = MechanicalContext(state, caster or target, target, event=event_name,
                                    combat=combat, source=effect)
            triggered = execute_triggers(ctx, token=token)
            if triggered and target.is_player:
                sheet = next((c for c in state.party.characters if c.matches_name(target.name)), None)
                if sheet:
                    sheet.hp = target.hp
                    sheet.concentration = target.concentration
                    sheet.pending_concentration_dc = target.pending_concentration_dc
            events.extend(triggered)
            if effect not in target.effect_state.get("active_effects", []):
                continue
            if effect.get("expires_at") == phase and effect.get("rounds") is not None:
                effect["rounds"] -= 1
                if effect["rounds"] <= 0:
                    events.append({"type": "effect_expired", "effect": effect["name"], "target": target.name, "reason": "duration"})
                    remove_effect_stats(target, effect)
                    continue
        kept.append(effect)
    target.effect_state["active_effects"] = [e for e in kept if e in target.effect_state.get("active_effects", [])]
    return events


def expire_effect_instance(state, target, effect_id):
    combat = state.party.combat
    for effect in list(target.effect_state.get("active_effects", [])):
        if effect.get("id") == effect_id:
            target.effect_state["active_effects"].remove(effect)
            remove_effect_stats(target, effect)
            ended = effect["name"]
            # End concentration when its last affected target breaks free.
            # Preserve it when other targets still share the casting ID.
            if effect.get("concentration"):
                group = effect.get("group_id")
                if group and not any(other.get("concentration") and other.get("group_id") == group
                                     for unit in combat.order
                                     for other in unit.effect_state.get("active_effects", [])):
                    caster = next((unit for unit in combat.order
                                   if unit.name == effect.get("caster")), None)
                    if caster and caster.concentration and caster.concentration.get("instance_id") == group:
                        caster.concentration = None
                        if caster.is_player:
                            sheet = next((c for c in state.party.characters if c.matches_name(caster.name)), None)
                            if sheet:
                                sheet.concentration = None
            if target.is_player:
                sheet = next((c for c in state.party.characters if c.matches_name(target.name)), None)
                if sheet:
                    sheet.conditions = target.conditions.copy()
                    sheet.ac = target.ac
                    sheet.speed = target.speed
                    sheet.effect_state = __import__("copy").deepcopy(target.effect_state)
            return ended
    return None
