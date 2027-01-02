"""Persistent effect lifecycle and an acknowledged, encounter-wide due-event queue.

Queue entries contain only mechanics established by the rules/DM. Turn progression
never invents player rolls or applies pending damage. Acknowledgement and damage
resolution are separate from creation; events survive save/load until resolved.
"""
from __future__ import annotations

from uuid import uuid4

from state_manager import CombatState, Combatant

PHASES = frozenset({"start", "end"})


def _queue(combat: CombatState) -> list[dict]:
    return combat.effect_events


def pending_effect_events(combat: CombatState) -> list[dict]:
    """Expose pending events for DM review, ordered by creation."""
    return [dict(e) for e in _queue(combat) if e["status"] == "pending"]


def add_effect(combat: CombatState, target: Combatant, *, name: str, source: str,
               caster: Combatant | None = None, rounds: int | None = None,
               expires_at: str = "end", trigger_at: str | None = None,
               repeat_save: dict | None = None, damage: dict | None = None,
               concentration: bool = False, group_id: str | None = None,
               ac_bonus: int = 0, speed_bonus: int = 0,
               guidance: str | None = None, capability: str | None = None,
               choice: str | None = None, resistance: list[str] | None = None,
               condition: str | None = None, restriction: str | None = None,
               end_on_save_success: bool = False,
               caster_expiry: str | None = None, skill_bonus: int = 0,
               dm_note: str | None = None, triggers: list[dict] | None = None,
               restrictions: list[str] | None = None, escape: dict | None = None,
               terrain: dict | None = None, behavior: str | None = None,
               save_gate: str | None = None, save_at: str | None = None,
               post_move_save: dict | None = None) -> dict:
    """Register an effect with explicit timings and optional repeated triggers.

    Damage ``amount`` may be None for per-trigger, player-declared rolled damage.
    A save and damage in the same specification produce one atomic save+damage
    event; ``half_on_success`` is explicit in the damage specification.
    """
    if not isinstance(name, str) or not name.strip() or not isinstance(source, str):
        raise ValueError("Effect name/source required")
    if rounds is not None and (type(rounds) is not int or rounds < 1):
        raise ValueError("rounds must be positive")
    if expires_at not in PHASES or (trigger_at is not None and trigger_at not in PHASES):
        raise ValueError("Invalid trigger/expiry phase")
    if repeat_save is not None:
        from combat_events import SAVE_ABILITIES
        if (not isinstance(repeat_save, dict) or repeat_save.get("ability") not in SAVE_ABILITIES
                or type(repeat_save.get("dc")) is not int or repeat_save["dc"] < 1):
            raise ValueError("Invalid repeat saving throw")
        if trigger_at is None:
            raise ValueError("Repeated saves require trigger_at")
    if damage is not None:
        from combat_engine import DAMAGE_TYPES
        if (not isinstance(damage, dict) or damage.get("type") not in DAMAGE_TYPES
                or (damage.get("amount") is not None and (type(damage["amount"]) is not int or damage["amount"] < 0))
                or type(damage.get("half_on_success", False)) is not bool):
            raise ValueError("Damage requires a valid type and optional nonnegative amount")
        if trigger_at is None:
            raise ValueError("Delayed damage requires trigger_at")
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
    if behavior not in {None, "confused_d10"}:
        raise ValueError("Unknown turn behavior table")
    if save_gate not in {None, "line_of_sight_broken"}:
        raise ValueError("Unknown repeated-save gate")
    if save_at not in {None, "start", "end"}:
        raise ValueError("Invalid repeated save timing")
    if save_at and not repeat_save:
        raise ValueError("save_at requires a repeat saving throw")
    if behavior and trigger_at != "start":
        raise ValueError("Turn behavior must trigger at start of turn")
    if save_gate and (not repeat_save or trigger_at != "end"):
        raise ValueError("Line-of-sight gate requires an end-turn save")
    if post_move_save is not None:
        from combat_events import SAVE_ABILITIES
        if (not isinstance(post_move_save, dict) or post_move_save.get("ability") not in SAVE_ABILITIES
                or type(post_move_save.get("dc")) is not int or post_move_save["dc"] < 1):
            raise ValueError("Invalid post-movement save")
        if "directed_movement" not in (restrictions or []):
            raise ValueError("Post-movement saves require directed movement status")
    if type(end_on_save_success) is not bool:
        raise ValueError("end_on_save_success must be boolean")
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
             "dm_note": dm_note, "behavior": behavior, "save_gate": save_gate,
             "save_at": save_at, "post_move_save": post_move_save,
             "triggers": triggers or [],
             "restrictions": restrictions or [], "escape": escape, "terrain": terrain,
             "cast_round": combat.round_num if combat.active else None,
             "cast_turn_index": combat.turn_index if combat.active else None,
             "rounds": rounds, "expires_at": expires_at, "trigger_at": trigger_at,
             "repeat_save": repeat_save, "damage": damage,
             "end_on_save_success": end_on_save_success,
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
    if effect.get("behavior"):
        target.effect_state.pop("behavior_pending", None)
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
    """Create one durable due event per affected combatant turn/phase.

    The token prevents duplicate events when turn advancement is retried. Events
    already queued remain pending even if the source expires, unless the DM
    explicitly dismisses them (e.g. when determining an untriggered area).
    """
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
            if effect.get("trigger_at") == phase and effect.get("behavior"):
                due = {"id": uuid4().hex, "effect_id": effect["id"],
                       "type": "effect_behavior_due", "effect": effect["name"],
                       "target": target.name, "status": "pending", "turn": token,
                       "behavior": effect["behavior"], "ability": None, "dc": None,
                       "amount": None, "damage_type": None, "half_on_success": False}
                target.effect_state["behavior_pending"] = due["id"]
                _queue(combat).append(due)
                events.append(dict(due))
            if ((effect.get("save_at") or effect.get("trigger_at")) == phase and effect.get("repeat_save")
                    or effect.get("trigger_at") == phase and effect.get("damage")):
                save = effect.get("repeat_save")
                damage = effect.get("damage")
                event_type = ("effect_save_damage_due" if save and damage else
                              "effect_save_due" if save else "effect_damage_due")
                due = {"id": uuid4().hex, "effect_id": effect["id"], "type": event_type,
                       "effect": effect["name"], "target": target.name, "status": "pending",
                       "turn": token, "ability": save["ability"] if save else None,
                       "dc": save["dc"] if save else None,
                       "amount": damage.get("amount") if damage else None,
                       "damage_type": damage["type"] if damage else None,
                       "half_on_success": damage.get("half_on_success", False) if damage else False,
                       "save_gate": effect.get("save_gate")}
                # A single queue owns all due work. Never duplicate it in combatant state.
                _queue(combat).append(due)
                events.append(dict(due))
            if effect.get("expires_at") == phase and effect.get("rounds") is not None:
                effect["rounds"] -= 1
                if effect["rounds"] <= 0:
                    events.append({"type": "effect_expired", "effect": effect["name"], "target": target.name, "reason": "duration"})
                    remove_effect_stats(target, effect)
                    continue
        kept.append(effect)
    target.effect_state["active_effects"] = [e for e in kept if e in target.effect_state.get("active_effects", [])]
    return events


def resolve_effect_event(state, event_id: str, *, target_name: str | None = None,
                         player_total: int | None = None, damage: int | None = None,
                         dismiss: bool = False, gate_confirmed: bool | None = None) -> dict:
    """Resolve/acknowledge a pending event exactly once and persist the outcome.

    Player saving throws are never rolled; monster saves use existing rules.
    Roll-dependent damage must be declared by the player/DM before resolution.
    Resolution occurs only after all inputs are validated.
    """
    from combat_events import find_unit, resolve_save
    from effect_handlers import MechanicalContext, execute_effects
    combat = state.party.combat
    event = next((e for e in _queue(combat) if e["id"] == event_id and e["status"] == "pending"), None)
    if event is None:
        raise ValueError("No unresolved effect event with that ID")
    if target_name is not None and target_name.casefold() != event["target"].casefold():
        raise ValueError("Event target mismatch")
    target = find_unit(combat, event["target"])
    if type(dismiss) is not bool:
        raise ValueError("dismiss must be a boolean")
    if not dismiss and event.get("save_gate"):
        if type(gate_confirmed) is not bool:
            raise ValueError("DM must confirm whether the repeated-save gate is met")
        if not gate_confirmed:
            result = {"status": "resolved", "event_id": event_id, "target": target.name,
                      "save": None, "events": [], "gate_met": False,
                      "note": "No saving throw is available until the confirmed trigger is met"}
            event["status"] = "resolved"
            event["result"] = result
            state.save_party()
            return result
    if not dismiss and event["type"] == "effect_behavior_due":
        from engines.rules.status_effects import resolve_turn_behavior
        result = resolve_turn_behavior(target, event)
        event["status"] = "resolved"
        event["result"] = result
        state.save_party()
        return result
    if dismiss:
        if event["type"] == "effect_behavior_due":
            target.effect_state.pop("behavior_pending", None)
        result = {"status": "dismissed", "event_id": event_id, "target": target.name}
    else:
        needs_save = event["ability"] is not None
        needs_damage = event["damage_type"] is not None
        if needs_save and target.is_player and type(player_total) is not int:
            raise ValueError("Player must report a saving throw total")
        if player_total is not None and type(player_total) is not int:
            raise ValueError("player_total must be an integer")
        if not needs_save and player_total is not None:
            raise ValueError("Event does not require a saving throw")
        if not needs_damage and damage is not None:
            raise ValueError("Event does not require damage")
        amount = event["amount"] if damage is None else damage
        if needs_damage and (type(amount) is not int or amount < 0):
            raise ValueError("Nonnegative reported damage required for this event")
        if needs_damage and event["amount"] is not None and damage is not None and damage != event["amount"]:
            raise ValueError("Damage differs from the established delayed amount")
        save = (resolve_save(state, target, event["ability"], event["dc"], player_total=player_total)
                if needs_save else None)
        if needs_damage:
            applied = amount // 2 if save and save["success"] and event["half_on_success"] else amount
            if save and save["success"] and not event["half_on_success"]:
                applied = 0
            caster = next((unit for unit in combat.order if unit.name == event.get("caster")), target)
            ctx = MechanicalContext(state=state, actor=caster, target=target, values={"damage": applied})
            execute_effects(ctx, [{"op": "apply_damage", "damage_type": event["damage_type"]}])
            mechanics = ctx.events
        else:
            mechanics = []
        if target.is_player:
            sheet = next((c for c in state.party.characters if c.matches_name(target.name)), None)
            if sheet:
                sheet.hp = target.hp
        result = {"status": "resolved", "event_id": event_id, "target": target.name,
                  "remaining_hp": target.hp, "save": save, "events": mechanics}
    if not dismiss and result.get("save", {}) and result["save"]["success"]:
        for effect in list(target.effect_state.get("active_effects", [])):
            if effect.get("id") == event["effect_id"] and effect.get("end_on_save_success"):
                target.effect_state["active_effects"].remove(effect)
                remove_effect_stats(target, effect)
                result["effect_ended"] = effect["name"]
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
                break
    event["status"] = result["status"]
    event["result"] = result
    state.save_party()
    return result


def resolve_pending_damage(state, target_name: str, event_id: str) -> dict:
    """Existing Acid Arrow command; now backed by the general event queue."""
    event = next((e for e in _queue(state.party.combat) if e["id"] == event_id and e["status"] == "pending"), None)
    if event is None or event["type"] != "effect_damage_due":
        raise ValueError("No unresolved due damage event for target")
    return resolve_effect_event(state, event_id, target_name=target_name)
