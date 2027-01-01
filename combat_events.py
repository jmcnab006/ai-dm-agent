"""Stateful SRD 5.2.1 combat event helpers.

Rules are resolved from explicit structured inputs. Player dice are reported by
players; this module never invents their die results. Distances/line-of-sight,
spell text and creature-specific exceptions require a DM's adjudication.
"""
from __future__ import annotations

import random
from typing import Any
from state_manager import Combatant, CombatState
from combat_engine import DAMAGE_TYPES, apply_monster_damage, roll_damage

CONDITIONS = frozenset({"blinded", "charmed", "deafened", "exhaustion", "frightened",
    "grappled", "incapacitated", "invisible", "paralyzed", "petrified", "poisoned",
    "prone", "restrained", "stunned", "unconscious"})
INCAPACITATING = {"incapacitated", "paralyzed", "petrified", "stunned", "unconscious"}
SAVE_ABILITIES = {"str", "dex", "con", "int", "wis", "cha"}


def find_unit(combat: CombatState, name: str) -> Combatant:
    """Return exactly one encounter combatant; reject ambiguous names."""
    matches = [u for u in combat.order if u.name.casefold() == name.casefold()]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one combatant named {name!r}")
    return matches[0]


def _active(combat: CombatState) -> Combatant:
    if not combat.active or not combat.order:
        raise ValueError("Combat is not active")
    return combat.order[combat.turn_index]


def _incapacitated(unit: Combatant) -> bool:
    return bool(set(unit.conditions) & INCAPACITATING)


def apply_condition(unit: Combatant, condition: str, *, rounds: int | None = None,
                    expires_at: str = "end", source: str = "", save_ability: str | None = None,
                    save_dc: int | None = None, save_timing: str = "end") -> dict[str, Any]:
    """Apply condition with optional owner-turn duration and repeat-save rules.

    rounds counts eligible starts/ends of the *affected creature's* turns.
    Source metadata does not itself automatically adjudicate environmental
    effects or spell-specific exceptions.
    """
    key = condition.strip().lower()
    if key not in CONDITIONS:
        raise ValueError(f"Unsupported condition: {condition}")
    if key in {x.lower() for x in unit.condition_immunities}:
        return {"status": "immune", "condition": key, "combatant": unit.name}
    if rounds is not None and (type(rounds) is not int or rounds < 1):
        raise ValueError("rounds must be a positive integer")
    if expires_at not in {"start", "end"} or save_timing not in {"start", "end"}:
        raise ValueError("timing must be start or end")
    if (save_ability is None) != (save_dc is None):
        raise ValueError("save_ability and save_dc must be supplied together")
    if save_ability is not None and (save_ability not in SAVE_ABILITIES or type(save_dc) is not int or save_dc < 1):
        raise ValueError("Invalid repeat saving throw")
    if key not in unit.conditions:
        unit.conditions.append(key)
    if rounds is not None or save_ability is not None:
        unit.timed_conditions[key] = {"rounds": rounds, "expires_at": expires_at,
            "source": source, "save_ability": save_ability, "save_dc": save_dc,
            "save_timing": save_timing}
    if _incapacitated(unit) and unit.concentration:
        unit.concentration = None
    return {"status": "applied", "condition": key, "combatant": unit.name,
            "remaining_rounds": rounds, "concentration": unit.concentration}


def remove_condition(unit: Combatant, condition: str) -> dict[str, Any]:
    """Clear both the visible condition and its optional duration metadata."""
    key = condition.strip().lower()
    if key not in unit.conditions:
        return {"status": "not_present", "condition": key}
    unit.conditions.remove(key)
    unit.timed_conditions.pop(key, None)
    return {"status": "removed", "condition": key, "combatant": unit.name}


def tick_conditions(unit: Combatant, when: str) -> list[dict]:
    """Advance turn-based durations, without guessing outstanding player saves.

    A condition with an unresolved repeat save remains until the DM submits
    that save; elapsed fixed duration still ends normally.
    """
    events = []
    for key, info in list(unit.timed_conditions.items()):
        if info.get("rounds") is not None and info.get("expires_at") == when:
            info["rounds"] -= 1
            if info["rounds"] <= 0:
                remove_condition(unit, key)
                events.append({"type": "condition_expired", "condition": key, "target": unit.name})
                continue
        if key in unit.timed_conditions and info.get("save_ability") and info.get("save_timing") == when:
            events.append({"type": "repeat_save_due", "target": unit.name, "condition": key,
                           "ability": info["save_ability"], "dc": info["save_dc"]})
    return events


def resolve_save(unit: Combatant, ability: str, dc: int, *, player_total: int | None = None,
                 end_condition: str | None = None) -> dict:
    """Resolve a saving throw, requiring a reported TOTAL for player units."""
    if ability not in SAVE_ABILITIES or type(dc) is not int or dc < 1:
        raise ValueError("Invalid saving throw ability or DC")
    if unit.is_player:
        if type(player_total) is not int:
            raise ValueError("Player saving throw total is required; do not roll for players")
        roll = None
        total = player_total
    else:
        roll = random.randint(1, 20)
        mode = unit.effect_state.get("advantage", {}).get("save", "normal")
        if mode in {"advantage", "disadvantage"}:
            second = random.randint(1, 20)
            roll = max(roll, second) if mode == "advantage" else min(roll, second)
        total = roll + unit.saving_throws.get(ability, 0)
    from engines.rules.status_effects import roll_modifier
    adjustments = roll_modifier(unit, "saving_throw", ability=ability, reported_total=total)
    reported_total = total
    total = adjustments["total"]
    success = total >= dc
    if success and end_condition:
        remove_condition(unit, end_condition)
    return {"target": unit.name, "ability": ability, "dc": dc, "roll": roll,
            "total": total, "reported_total": reported_total, "success": success, "status_modifiers": adjustments["breakdown"],
            "condition_removed": end_condition if success else None}


def begin_concentration(unit: Combatant, effect: str, duration_rounds: int | None = None) -> dict:
    """Replace an existing concentration effect with a new effect, if able."""
    if unit.hp == 0 or _incapacitated(unit):
        raise ValueError("Incapacitated or unconscious combatant cannot concentrate")
    if not effect.strip():
        raise ValueError("effect must be nonempty")
    if duration_rounds is not None and (type(duration_rounds) is not int or duration_rounds < 1):
        raise ValueError("duration_rounds must be a positive integer")
    prior = unit.concentration
    unit.concentration = {"effect": effect, "rounds": duration_rounds}
    return {"status": "concentrating", "effect": effect, "replaced": prior}


def concentration_after_damage(unit: Combatant, amount: int, *, player_total: int | None = None) -> dict | None:
    """Concentration save DC: max(10, floor(damage/2)), capped at 30.

    The damage is the actual HP damage suffered, not the rolled pre-resistance
    value. Players must report a saving throw total separately.
    """
    if not unit.concentration or amount <= 0:
        return None
    if unit.hp <= 0 or _incapacitated(unit):
        unit.concentration = None
        return {"status": "broken", "reason": "incapacitated_or_zero_hp"}
    dc = min(30, max(10, amount // 2))
    if unit.is_player and player_total is None:
        unit.pending_concentration_dc = dc
        return {"status": "pending_player_save", "dc": dc, "ability": "con"}
    outcome = resolve_save(unit, "con", dc, player_total=player_total)
    unit.pending_concentration_dc = None
    if not outcome["success"]:
        unit.concentration = None
    return {"status": "maintained" if outcome["success"] else "broken", "save": outcome}


def submit_concentration_save(unit: Combatant, total: int) -> dict:
    """Resolve an outstanding reported player concentration saving throw."""
    if not unit.is_player or unit.pending_concentration_dc is None:
        raise ValueError("No pending concentration save for this character")
    return concentration_after_damage(unit, 2 * unit.pending_concentration_dc, player_total=total)


def turn_start(combat: CombatState, unit: Combatant) -> list[dict]:
    # Every unit can be damaged during someone else's turn; one defensive
    # reduction is available per *active creature turn*, not per round.
    token = f"{combat.round_num}:{combat.turn_index}"
    for combatant in combat.order:
        combatant.effect_state["current_turn_token"] = token
    """Reset per-turn action/reaction budget and process duration events."""
    # Movement resets at the start of the creature's turn. Magical changes to
    # the base speed are represented by Combatant.speed, not map coordinates.
    shield_bonus = unit.effect_state.pop("reaction_shield_ac_bonus", 0)
    if shield_bonus:
        unit.ac -= shield_bonus
    unit.effect_state["movement_remaining"] = (unit.speed // 2 if any(
        "half_speed" in e.get("restrictions", []) for e in unit.effect_state.get("active_effects", []))
        else unit.speed)
    unit.action_used = False
    unit.bonus_action_used = False
    unit.reaction_used = False
    unit.attacks_remaining = 0
    events = tick_conditions(unit, "start")
    from engines.combat.persistent_effects import tick_effects
    events += tick_effects(combat, unit, "start")
    from engines.combat.persistent_effects import expire_caster_turn_effects
    events += expire_caster_turn_effects(combat, unit, "start")
    if unit.concentration and unit.concentration.get("rounds") is not None:
        unit.concentration["rounds"] -= 1
        if unit.concentration["rounds"] <= 0:
            events.append({"type": "concentration_expired", "effect": unit.concentration["effect"]})
            unit.concentration = None
            from engines.combat.persistent_effects import expire_caster_effects
            expire_caster_effects(combat, unit)
    return events


def turn_end(unit: Combatant, combat: CombatState | None = None) -> list[dict]:
    """End effects with end-of-owner-turn expiry before advancing initiative."""
    if unit.attacks_remaining:
        unit.attacks_remaining = 0
    events = tick_conditions(unit, "end")
    if combat is not None:
        from engines.combat.persistent_effects import tick_effects
        events += tick_effects(combat, unit, "end")
        from engines.combat.persistent_effects import expire_caster_turn_effects
        events += expire_caster_turn_effects(combat, unit, "end")
    return events


def set_turn_phase(combat: CombatState, phase: str) -> dict:
    """Explicit, idempotent turn boundary. All actions may interleave in active_turn.

    End-turn effects are queued once; pending work must be acknowledged before
    the initiative scheduler can advance. Never roll player dice automatically.
    """
    if not combat.active or not combat.order:
        raise ValueError("Combat is not active")
    if phase not in {"active_turn", "end_turn"}:
        raise ValueError("Phase must be active_turn or end_turn")
    actor = _active(combat)
    previous = combat.turn_phase
    if previous == "start_turn" and any(e.get("status") == "pending" for e in combat.effect_events):
        raise ValueError("Resolve pending start-turn effects before the action window")
    if phase == previous:
        return {"status": "unchanged", "phase": phase, "actor": actor.name, "turn_events": []}
    if phase == "active_turn" and previous != "start_turn":
        raise ValueError("Can only enter active_turn from start_turn")
    if phase == "end_turn" and previous != "active_turn":
        raise ValueError("Can only enter end_turn from active_turn")
    events = turn_end(actor, combat) if phase == "end_turn" else []
    combat.turn_phase = phase
    return {"status": "phase_changed", "previous": previous, "phase": phase,
            "actor": actor.name, "turn_events": events}


def spend_movement(combat: CombatState, actor: Combatant, distance: int, *, difficult_terrain_feet: int = 0) -> dict:
    """Track movement in freely interleaved segments, without inventing geometry."""
    from engines.rules.action_resolution import preflight_action
    preflight_action(actor)
    if type(distance) is not int or distance <= 0:
        raise ValueError("Movement distance must be a positive integer of feet")
    if type(difficult_terrain_feet) is not int or not 0 <= difficult_terrain_feet <= distance:
        raise ValueError("Difficult-terrain distance must be within movement distance")
    # Geometry is not inferred. DM confirms how many feet crossed difficult
    # terrain; each such foot costs one additional foot of movement budget.
    movement_cost = distance + difficult_terrain_feet
    if actor is not _active(combat) or combat.turn_phase == "end_turn":
        raise ValueError("Movement is permitted only on the active combatant's turn")
    if combat.turn_phase == "start_turn":
        set_turn_phase(combat, "active_turn")
    remaining = actor.effect_state.setdefault("movement_remaining", actor.speed)
    if type(remaining) is not int or remaining < 0:
        raise ValueError("Invalid remaining movement")
    current = actor.effect_state.get("turn_behavior", {})
    if current.get("token") == actor.effect_state.get("current_turn_token") and current.get("outcome") in {"no_action", "melee_attack"}:
        raise ValueError("Confusion behavior prohibits movement this turn")
    if actor.effect_state.get("behavior_pending"):
        raise ValueError("Turn behavior event must be resolved before movement")
    if movement_cost > remaining and not actor.is_player:
        raise ValueError("Movement exceeds remaining speed")
    actor.effect_state["movement_remaining"] = max(0, remaining - movement_cost)
    return {"status": "recorded" if actor.is_player else "spent", "actor": actor.name,
            "feet": distance, "difficult_terrain_feet": difficult_terrain_feet,
            "movement_cost": movement_cost, "remaining": actor.effect_state["movement_remaining"],
            "over_budget": movement_cost > remaining, "adjudication": "player_honor_system" if actor.is_player else None}


def spend_budget(combat: CombatState, actor: Combatant, kind: str, *, declared_action: str | None = None,
                 no_safe_route: bool = False) -> dict:
    """Enforce one action, bonus action, and reaction per eligible turn.

    Reactions are available again at the *start of the reactor's next turn*;
    caller must provide a genuine trigger when selecting a reaction.
    """
    if kind not in {"action", "bonus_action", "reaction"}:
        raise ValueError("kind must be action, bonus_action, or reaction")
    if kind != "reaction":
        if combat.turn_phase == "end_turn":
            raise ValueError("Action window has ended for this turn")
        if combat.turn_phase == "start_turn":
            if actor is not _active(combat):
                raise ValueError("Only active combatant may begin their action window")
            set_turn_phase(combat, "active_turn")
    from engines.rules.status_effects import action_allowed
    action_allowed(actor, kind, declared_action=declared_action, no_safe_route=no_safe_route)
    field = {"action": "action_used", "bonus_action": "bonus_action_used", "reaction": "reaction_used"}[kind]
    if actor.is_player:
        # Player resource counts are descriptive only; do not veto a declared
        # cinematic turn for being out of actions or on another turn.
        already = getattr(actor, field)
        setattr(actor, field, True)
        return {"status": "recorded", "actor": actor.name, "kind": kind,
                "already_recorded": already, "adjudication": "player_honor_system"}
    if actor.hp <= 0 or _incapacitated(actor):
        raise ValueError("Combatant cannot act while defeated/incapacitated")
    if kind != "reaction" and actor is not _active(combat):
        raise ValueError("Only the active combatant can take actions")
    if getattr(actor, field):
        raise ValueError(f"{kind} already used")
    setattr(actor, field, True)
    return {"status": "spent", "actor": actor.name, "kind": kind}


def take_reaction(combat: CombatState, actor: Combatant, trigger: str, reaction: str) -> dict:
    """Spend a reaction against an explicitly supplied trigger, no spatial guess."""
    if not trigger.strip() or not reaction.strip():
        raise ValueError("Both reaction and trigger descriptions are required")
    result = spend_budget(combat, actor, "reaction")
    result.update({"reaction": reaction, "trigger": trigger})
    return result


def begin_multiattack(combat: CombatState, actor: Combatant, ability_id: str) -> dict:
    """Begin Multiattack using only attack entries stored in adventure JSON.

    The caller cannot invent stronger attacks or bypass the monster template.
    Attack-specific targets are selected when resolving each subsequent strike.
    """
    ability = next((a for a in actor.abilities if a.id == ability_id and a.type == "action"), None)
    if ability is None or not isinstance(ability.mechanics.get("attacks"), list):
        raise ValueError(f"Unknown or unconfigured Multiattack ability {ability_id}")
    attacks = ability.mechanics["attacks"]
    from engines.rules.action_resolution import preflight_action
    preflight_action(actor)
    if actor.is_player or not attacks or len(attacks) > 12:
        raise ValueError("Expected 1-12 configured monster attacks")
    for attack in attacks:
        if not isinstance(attack, dict) or not isinstance(attack.get("name"), str) or type(attack.get("attack_bonus")) is not int:
            raise ValueError("Invalid multiattack entry")
        if not isinstance(attack.get("damage_dice"), str):
            raise ValueError("damage_dice required")
        from re import fullmatch
        if not fullmatch(r"\d+d\d+(?:[+-]\d+)?", attack["damage_dice"]):
            raise ValueError("Invalid multiattack damage dice")
        if attack.get("damage_type") not in DAMAGE_TYPES:
            raise ValueError("Invalid multiattack damage type")
    from engines.rules.status_effects import attack_limit
    if attack_limit(actor) == 1:
        attacks = attacks[:1]
    result = spend_budget(combat, actor, "action")
    actor.multiattack_queue = [a.copy() for a in attacks]
    actor.attacks_remaining = len(attacks)
    result["attacks_remaining"] = actor.attacks_remaining
    return result


def attack_condition_modes(attacker: Combatant, target: Combatant, *, within_five_feet: bool = False) -> tuple[bool, bool, bool]:
    """Apply the attack-roll condition interactions that do not need a map.

    Multiple sources of advantage and disadvantage never stack, and any
    source of each cancels the other. Adjacent-prone and paralyzed critical
    rules require a caller-confirmed distance, not an inferred position.
    """
    ac, tc = set(attacker.conditions), set(target.conditions)
    advantage = bool(tc & {"blinded", "paralyzed", "petrified", "restrained", "stunned", "unconscious"}) or "invisible" in ac
    disadvantage = bool(ac & {"blinded", "poisoned", "prone", "restrained"}) or "invisible" in tc
    if "prone" in tc:
        if within_five_feet:
            advantage = True
        else:
            disadvantage = True
    automatic_critical = within_five_feet and bool(tc & {"paralyzed", "unconscious"})
    explicit = attacker.effect_state.get("advantage", {}).get("attack", "normal")
    if explicit == "advantage":
        advantage = True
    elif explicit == "disadvantage":
        disadvantage = True
    return advantage, disadvantage, automatic_critical


def next_multiattack_strike(combat: CombatState, actor: Combatant, target: Combatant,
                            *, advantage: bool = False, disadvantage: bool = False,
                            within_five_feet: bool = False) -> dict:
    """Roll one monster attack in a declared sequence; player HP is not changed.

    Damage on a hit is returned to the DM and must be applied through a
    separate confirmed damage/save tool. The attack consumes one queue entry.
    """
    if actor is not _active(combat) or actor.attacks_remaining <= 0:
        raise ValueError("No pending multiattack strike")
    attack = actor.multiattack_queue.pop(0)
    actor.attacks_remaining -= 1
    if _incapacitated(actor):
        raise ValueError("Actor is incapacitated")
    condition_advantage, condition_disadvantage, condition_critical = attack_condition_modes(
        actor, target, within_five_feet=within_five_feet)
    advantage = advantage or condition_advantage
    disadvantage = disadvantage or condition_disadvantage
    first = random.randint(1, 20)
    second = random.randint(1, 20) if advantage != disadvantage else None
    die = (max(first, second) if advantage else min(first, second)) if second is not None else first
    bonus = attack["attack_bonus"]
    from engines.rules.action_resolution import resolve_attack
    status_roll = resolve_attack(actor, target.ac, die + bonus, natural=die, check_action=True)
    total = status_roll["total"]
    hit = status_roll["hit"]
    critical = hit and (die == 20 or condition_critical)
    damage = roll_damage(attack["damage_dice"], critical=critical) if hit else 0
    return {"attacker": actor.name, "attack": attack["name"], "target": target.name,
            "d20": die, "total": total, "status_modifiers": status_roll["status_modifiers"], "hit": hit, "critical": critical,
            "damage": damage, "damage_type": attack.get("damage_type"),
            "remaining_strikes": actor.attacks_remaining}


def death_save(unit: Combatant, roll: int) -> dict:
    """Record a player-reported death save; do not roll for the player."""
    if not unit.is_player or unit.hp != 0 or type(roll) is not int or not 1 <= roll <= 20:
        raise ValueError("Death save requires a zero-HP player and a reported d20")
    if unit.stable or unit.dead:
        raise ValueError("Character is stable or dead")
    if roll == 20:
        unit.hp = 1
        unit.death_successes = unit.death_failures = 0
        unit.conditions = [c for c in unit.conditions if c != "unconscious"]
        return {"status": "revived", "hp": 1}
    if roll == 1:
        unit.death_failures += 2
    elif roll < 10:
        unit.death_failures += 1
    else:
        unit.death_successes += 1
    if unit.death_failures >= 3:
        unit.dead = True
        return {"status": "dead"}
    if unit.death_successes >= 3:
        unit.stable = True
        return {"status": "stable"}
    return {"status": "dying", "successes": unit.death_successes, "failures": unit.death_failures}


def resolve_spell(combat: CombatState, caster: Combatant, *, spell: str,
                  targets: list[str], damage_dice: str | None = None,
                  damage_type: str | None = None, save_ability: str | None = None,
                  save_dc: int | None = None, player_saves: dict[str, int] | None = None,
                  half_on_success: bool = False, condition_on_failure: str | None = None,
                  concentration_rounds: int | None = None) -> dict:
    """Resolve a *configured simple* saving-throw spell against declared targets.

    The caller, not this engine, checks range, cover, spell slots, components,
    target selection, and any bespoke spell text. The same damage roll is
    shared by targets in an area. This intentionally rejects attack-roll spells
    and spells with exceptional conditional outcomes.
    """
    from engines.rules.action_resolution import preflight_action
    preflight_action(caster)
    if not spell.strip() or not targets or len(targets) > 30:
        raise ValueError("Spell name and 1-30 explicit targets are required")
    if len({name.casefold() for name in targets}) != len(targets):
        raise ValueError("Duplicate spell targets")
    if damage_dice and (damage_type not in DAMAGE_TYPES):
        raise ValueError("Damage spells require a valid damage_type")
    if (save_ability is None) != (save_dc is None):
        raise ValueError("Both save_ability and save_dc are required")
    if not damage_dice and not condition_on_failure:
        raise ValueError("No supported spell effect specified")
    units = [find_unit(combat, name) for name in targets]
    if save_ability:
        for u in units:
            if u.is_player and (not player_saves or type(player_saves.get(u.name)) is not int):
                raise ValueError(f"Player save total required for {u.name}; request the roll first")
    if not caster.is_player:
        if caster.hp <= 0 or _incapacitated(caster):
            raise ValueError("Caster cannot act")
        if caster is not _active(combat) or caster.action_used:
            raise ValueError("Caster must have the active turn and unused action")
    if concentration_rounds is not None and (type(concentration_rounds) is not int or concentration_rounds < 1):
        raise ValueError("Invalid concentration_rounds")
    # Roll the configured spell damage only once; per-target defenses are
    # applied independently. All inputs are checked before spending an action.
    damage = roll_damage(damage_dice) if damage_dice else 0
    outcomes = []
    for u in units:
        outcome = {"target": u.name}
        success = False
        if save_ability:
            check = resolve_save(u, save_ability, save_dc,
                                 player_total=(player_saves or {}).get(u.name))
            outcome["save"] = check
            success = check["success"]
        dealt = (damage // 2 if half_on_success else 0) if success and save_ability else damage
        if dealt:
            if u.is_player:
                u.hp = max(0, u.hp - dealt)
                outcome["remaining_hp"] = u.hp
                outcome["concentration"] = concentration_after_damage(u, dealt)
                if not u.hp:
                    apply_condition(u, "unconscious")
            else:
                # Crit flag is false for saving-throw damage; Undead Fortitude
                # remains eligible if a non-radiant spell reduces HP to zero.
                outcome["damage_result"] = apply_monster_damage(u, dealt, damage_type, False)
        outcome["damage"] = dealt
        if condition_on_failure and not success:
            outcome["condition"] = apply_condition(u, condition_on_failure)
        outcomes.append(outcome)
    spend_budget(combat, caster, "action")
    if concentration_rounds is not None:
        begin_concentration(caster, spell, concentration_rounds)
    return {"spell": spell, "caster": caster.name, "rolled_damage": damage,
            "targets": outcomes, "requires_dm_adjudication": "range, cover, spell slots, components, exceptional spell rules"}
