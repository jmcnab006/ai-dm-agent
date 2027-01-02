"""Combat tool implementations; called through the public tool facade."""

# Model-callable actions that enforce and persist selected game mechanics.
# TOOL_DEFINITIONS is the OpenAI Chat Completions JSON tool schema; execute_tool
# is the local dispatcher implementing the same names and argument contracts.
# This separation prevents the model from editing party.json directly, but the
# dispatcher currently trusts some model-supplied values without validation.
import json
import copy
import random
import re
from typing import Dict
from combat_events import (
    find_unit, apply_condition, remove_condition, resolve_save,
    begin_concentration, submit_concentration_save, concentration_after_damage,
    turn_start, turn_end, spend_budget, take_reaction,
    begin_multiattack, next_multiattack_strike, death_save, resolve_spell,
)
from state_manager import Combatant, CombatState, GameState
from inventory import change_inventory, resolve_item_action, catalog, item_display
from catalog_actions import resolve_catalog_action, trigger_monster_effects
from combat_engine import (
    apply_monster_damage, initialize_monster_resources, start_monster_turn,
    use_monster_action, add_monster_condition, roll_damage,
)

# Public tool catalog exposed on every DM model request. Descriptions guide
# model selection; parameters are JSON-schema shapes, not Python validators.
# When adding an operation, update this catalog AND execute_tool below; keep
# parameter names in sync or the model will request unsupported arguments.

from engines.combat.event_ops import _combat_event

def execute_tool(name: str, args: dict, state: GameState) -> str:
    if name == "combat_event":
        # Validate all inputs against a temporary copy before changing the
        # persistent encounter; malformed tool calls must not corrupt a save.
        original = state.party.model_copy(deep=True)
        try:
            return json.dumps(_combat_event(args, state))
        except (KeyError, ValueError, TypeError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})
    if name == "start_combat":
        if state.party.combat.active:
            return json.dumps({"error": "Combat is already active", "encounter_node_id": state.party.combat.encounter_node_id})
        if not state.active_node.monsters and not any(
            c.kind == "creature" and c.scene_id == state.party.current_node and c.hp > 0
            for c in state.party.conjurations
        ):
            return json.dumps({"error": "No monsters or summons in the current room; do not start an empty encounter", "current_node": state.party.current_node})
        combatants = []
        player_inits: Dict[str, int] = args["player_initiatives"]

        for char in state.party.characters:
            # Prefer the roll supplied by the players; only use the sheet
            # initiative bonus for compatibility with incomplete input.
            declared = next((value for key, value in player_inits.items()
                             if char.matches_name(key)), None)
            init_val = declared if declared is not None else random.randint(1, 20) + char.initiative_bonus
            combatants.append(
                Combatant(
                    name=char.name,
                    initiative=init_val,
                    is_player=True,
                    speed=char.speed,
                    hp=char.hp,
                    max_hp=char.max_hp,
                    ac=char.ac,
                    conditions=char.conditions.copy(),
                    stable="stable" in {c.casefold() for c in char.conditions},
                    effect_state=copy.deepcopy(char.effect_state),
                    concentration=char.concentration.copy() if char.concentration else None,
                    pending_concentration_dc=char.pending_concentration_dc,
                )
            )

        # Assign unique numbered names when duplicate monster types appear (e.g., Goblin 1, Goblin 2)
        name_counts: Dict[str, int] = {}
        for m in state.active_node.monsters:
            name_counts[m.name] = name_counts.get(m.name, 0) + 1
            total_of_type = sum(1 for x in state.active_node.monsters if x.name == m.name)
            display_name = f"{m.name} {name_counts[m.name]}" if total_of_type > 1 else m.name
            combatants.append(
                Combatant(
                    name=display_name,
                    creature_type=m.creature_type,
                    initiative=random.randint(1, 20) + m.dex_mod,
                    is_player=False,
                    speed=m.speed,
                    hp=m.hp,
                    max_hp=m.hp,
                    ac=m.ac,
                    attack_bonus=m.attack_bonus,
                    damage_dice=m.damage_dice,
                    saving_throws=m.saving_throws.copy(),
                    damage_resistances=m.damage_resistances.copy(),
                    damage_immunities=m.damage_immunities.copy(),
                    damage_vulnerabilities=m.damage_vulnerabilities.copy(),
                    condition_immunities=m.condition_immunities.copy(),
                    abilities=[a.model_copy(deep=True) for a in m.abilities],
                )
            )

        for unit in combatants:
            if not unit.is_player:
                initialize_monster_resources(unit)

        combatants.sort(key=lambda c: c.initiative, reverse=True)
        state.party.combat = CombatState(active=True, encounter_node_id=state.party.current_node, round_num=1, turn_index=0, turn_phase="start_turn", order=combatants)
        from engines.rules.conjurations import enter_combat
        enter_combat(state)
        state.save_party()
        first = combatants[0]
        # Do not perform a recharge check for a fresh encounter: all actions
        # are initially available. Start-of-turn regeneration can occur here.
        first_events = start_monster_turn(first) if not first.is_player else []
        first_events += turn_start(state, first)
        if not first.is_player:
            first_events += trigger_monster_effects(state, first, "on_turn_start")
        if first_events:
            state.save_party()
        return json.dumps(
            {
                "status": "combat_started",
                "order": [
                    {"name": c.name, "initiative": c.initiative, "is_player": c.is_player}
                    for c in combatants
                ],
                "active_turn": first.name,
                "phase": state.party.combat.turn_phase,
                "turn_events": first_events,
            }
        )
    if name == "next_turn":
        combat = state.party.combat
        if combat.pending_reaction:
            return json.dumps({"status": "awaiting_reaction", "window": combat.pending_reaction})
        if not combat.active or not combat.order:
            return json.dumps({"error": "Combat is not active"})

        from engines.rules.conjurations import sync_creatures
        from combat_events import set_turn_phase
        from engines.combat.persistent_effects import pending_effect_events
        sync_creatures(state)
        ending = combat.order[combat.turn_index]
        if combat.turn_phase == "start_turn" and pending_effect_events(combat):
            state.save_party()
            return json.dumps({"status": "awaiting_effect_events", "phase": "start_turn",
                "active_turn": ending.name, "pending_events": pending_effect_events(combat),
                "turn_events": []})
        # A turn has an explicit start, freely interleaved action/move window,
        # and an end boundary. Retrying next_turn cannot tick effects twice.
        if combat.turn_phase == "start_turn":
            set_turn_phase(combat, "active_turn")
        newly_ended = combat.turn_phase != "end_turn"
        transition = set_turn_phase(combat, "end_turn", state=state) if newly_ended else {"turn_events": []}
        end_events = transition["turn_events"]
        if newly_ended and not ending.is_player:
            end_events += trigger_monster_effects(state, ending, "on_turn_end")
        outstanding = pending_effect_events(combat)
        if any(f.action == "trigger_operations" for f in state.party.execution_stack) and state.party.pending is not None:
            state.save_party()
            return json.dumps({"status": "awaiting_player_roll", "request": state.party.pending.model_dump(), "turn_events": end_events})
        if outstanding:
            state.save_party()
            return json.dumps({"status": "awaiting_effect_events", "phase": "end_turn",
                "active_turn": ending.name, "turn_events": end_events,
                "pending_events": outstanding})
        for _ in range(len(combat.order)):
            combat.turn_index += 1
            if combat.turn_index >= len(combat.order):
                combat.turn_index = 0
                combat.round_num += 1
            current = combat.order[combat.turn_index]
            eligible_regenerator = not current.is_player and any(
                a.id == "regeneration" and a.mechanics.get("allow_at_zero", False)
                for a in current.abilities)
            if current.hp > 0 or (current.is_player and not current.dead and not current.stable) or eligible_regenerator:
                combat.turn_phase = "start_turn"
                turn_events = start_monster_turn(current) if not current.is_player else []
                turn_events = end_events + turn_start(state, current) + turn_events
                if not current.is_player:
                    turn_events += trigger_monster_effects(state, current, "on_turn_start")
                if current.is_player and current.hp == 0:
                    turn_events.append({"type": "player_death_save_due", "character": current.name})
                from engines.rules.object_effects import expire_objects
                expire_objects(state)
                # Resolve start-turn events before any actions, movement or a
                # second initiative advance; no duplicate start ticks on retry.
                start_due = pending_effect_events(combat)
                if any(f.action == "trigger_operations" for f in state.party.execution_stack) and state.party.pending is not None:
                    state.save_party()
                    return json.dumps({"status": "awaiting_player_roll", "request": state.party.pending.model_dump(), "turn_events": turn_events})
                if start_due:
                    state.save_party()
                    return json.dumps({"status": "awaiting_effect_events", "phase": "start_turn",
                        "round": combat.round_num, "active_turn": current.name,
                        "turn_events": turn_events, "pending_events": start_due})
                state.save_party()
                return json.dumps(
                    {
                        "round": combat.round_num,
                        "phase": combat.turn_phase,
                        "active_combatant": current.model_dump(),
                        "turn_events": turn_events,
                    }
                )
        return json.dumps({"status": "no_living_combatants"})
    if name == "end_combat":
        if not state.party.combat.active:
            return json.dumps({"error": "No active combat to end"})
        from engines.combat.persistent_effects import pending_effect_events
        if pending_effect_events(state.party.combat):
            return json.dumps({"error": "Resolve pending effect events before ending combat"})
        origin = state.party.combat.encounter_node_id or state.party.current_node
        if origin not in state.party.resolved_encounter_nodes:
            state.party.resolved_encounter_nodes.append(origin)
        from engines.rules.conjurations import sync_creatures
        sync_creatures(state)
        from engines.combat.persistent_effects import expire_caster_effects
        for caster in state.party.combat.order:
            expire_caster_effects(state.party.combat, caster)
        for unit in state.party.combat.order:
            if unit.is_player:
                sheet = next((c for c in state.party.characters if c.name.casefold() == unit.name.casefold()), None)
                if sheet:
                    sheet.hp = unit.hp
                    sheet.ac = unit.ac
                    sheet.speed = unit.speed
                    sheet.conditions = unit.conditions.copy()
                    sheet.effect_state = unit.effect_state.copy()
                    sheet.concentration = unit.concentration.copy() if unit.concentration else None
                    sheet.pending_concentration_dc = unit.pending_concentration_dc
        # Combat rounds are real campaign time, even though the exploration
        # clock is not ticked between turns. Re-anchor effects created during
        # combat using their remaining turn durations.
        seconds = max(1, state.party.combat.round_num) * 6
        state.party.combat = CombatState(active=False)
        state.party.exploration_seconds += seconds
        for character in state.party.characters:
            for effect in character.effect_state.get("active_effects", []):
                if effect.get("expires_at_seconds") is None and effect.get("rounds") is not None:
                    effect["expires_at_seconds"] = state.party.exploration_seconds + effect["rounds"] * 6
        # Expire any exploration-origin effects whose deadline occurred in combat.
        from engines.narrative.exploration_clock import advance_exploration
        elapsed = advance_exploration(state, activity="interact", seconds=0)
        return json.dumps({"status": "combat_ended", "combat_seconds": seconds,
                           "elapsed_seconds": elapsed["elapsed_seconds"], "expired": elapsed["expired"]})
    if name == "player_attack":
        from inventory import InventoryItem, find_item
        from combat_engine import DAMAGE_TYPES
        args_hit = args.get("hit_total")
        amount = args.get("damage")
        if type(args_hit) is not int or type(amount) is not int or amount < 0:
            return json.dumps({"error": "hit_total must be an integer and damage nonnegative"})
        if type(args.get("critical", False)) is not bool:
            return json.dumps({"error": "critical must be boolean"})
        player = next((x for x in state.party.characters
                       if x.matches_name(str(args.get("character_name", "")))), None)
        target = next((x for x in state.party.combat.order
                       if not x.is_player and not x.conjuration_id and x.name.casefold() == str(args.get("monster_name", "")).casefold()), None)
        if player is None or target is None or not state.party.combat.active:
            return json.dumps({"error": "Active combat, a known player and a known monster target are required"})
        original = copy.deepcopy(state.party)
        try:
            weapon = str(args.get("weapon") or "").strip()
            if not weapon:
                equipped = [x for x in player.inventory if x.equipped and
                            (catalog().get(x.name) is None or catalog().get(x.name).category == "weapon")]
                if len(equipped) == 1:
                    weapon = equipped[0].name
            definition = catalog().get(weapon) if weapon else None
            explicit_type = args.get("damage_type")
            damage_type = (explicit_type.casefold() if isinstance(explicit_type, str) else None)
            if not damage_type and definition and definition.damage:
                damage_type = definition.damage.get("damage_type")
            if damage_type is not None and damage_type not in DAMAGE_TYPES:
                raise ValueError("Unknown damage type; provide a standard type or omit it")
            from engines.combat.spell_status import consume_restriction, has_restriction
            combat_player = next((u for u in state.party.combat.order if u.is_player and u.name.casefold() == player.name.casefold()), None)
            disadvantage = bool(combat_player and has_restriction(combat_player, "next_attack_disadvantage"))
            from engines.rules.action_resolution import resolve_attack
            attack_outcome = resolve_attack(state, combat_player or player, target.ac, args_hit, natural=args.get("natural"), check_action=combat_player is not None)
            critical = attack_outcome["critical"] or (args.get("critical", False) and args.get("natural") != 1)
            hit = critical or attack_outcome["hit"]
            if disadvantage:
                consume_restriction(combat_player, "next_attack_disadvantage")
                player.effect_state = copy.deepcopy(combat_player.effect_state)
            from engines.rules.object_effects import weapon_modifiers
            active_weapon_modifiers = weapon_modifiers(player, weapon) if weapon else []
            result = {"status": "resolved", "attacker": player.name, "monster": target.name,
                      "reported_total": args_hit, "hit_total": attack_outcome["total"], "target_ac": target.ac, "hit": hit,
                      "reported_damage": amount, "weapon": weapon or None,
                      "disadvantage_required": disadvantage,
                      "status_modifiers": attack_outcome["status_modifiers"],
                      "weapon_modifiers": active_weapon_modifiers,
                      "weapon_modifier_note": ("Player-reported hit and damage totals must include weapon modifiers; do not apply twice."
                                               if active_weapon_modifiers else None),
                      "honor_system": "Player reported the result using any applicable disadvantage" if disadvantage else None,
                      "damage_type": damage_type, "critical": critical}
            if not hit:
                # Inventory declarations remain authoritative even on a miss.
                if weapon and find_item(player.inventory, weapon) is None:
                    player.inventory.append(InventoryItem(name=definition.name if definition else weapon))
                    result["automatically_added_weapon"] = True
                    state.save_party()
                result["remaining_hp"] = target.hp
                return json.dumps(result)
            # A declared weapon is owned for narrative-first purposes. Record
            # it only after the attack can be resolved, never on an invalid call.
            if weapon and find_item(player.inventory, weapon) is None:
                player.inventory.append(InventoryItem(name=definition.name if definition else weapon))
                result["automatically_added_weapon"] = True
            if amount and damage_type is None and any(a.id == "undead_fortitude" for a in target.abilities) and amount >= target.hp:
                raise ValueError("Damage type needed to resolve Undead Fortitude; declare type= or identify the weapon")
            damage_result = apply_monster_damage(target, amount, damage_type, critical)
            if damage_result["effective_damage"] > 0:
                damage_result["concentration"] = concentration_after_damage(state, target, damage_result["effective_damage"])
                damage_result["triggered_abilities"] = trigger_monster_effects(
                    state, target, "on_zero_hp" if target.hp == 0 else "on_damage",
                    damage_type=damage_type, critical=critical,
                    damage=damage_result["effective_damage"])
                damage_result["remaining_hp"] = target.hp
                damage_result["defeated"] = target.hp == 0
            result["resolution"] = damage_result
            from engines.rules.conjurations import sync_creatures
            sync_creatures(state)
            state.save_party()
            return json.dumps(result)
        except (ValueError, TypeError, KeyError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})
    if name == "damage_monster":
        for unit in state.party.combat.order:
            if not unit.is_player and unit.name.casefold() == args["monster_name"].casefold():
                original = copy.deepcopy(state.party)
                try:
                    result = apply_monster_damage(
                        unit, args["damage"], args.get("damage_type"), args.get("critical", False)
                    )
                    if result["effective_damage"] > 0:
                        result["concentration"] = concentration_after_damage(state, unit, result["effective_damage"])
                        result["triggered_abilities"] = trigger_monster_effects(
                            state, unit, "on_zero_hp" if unit.hp == 0 else "on_damage",
                            damage_type=args.get("damage_type"),
                            critical=args.get("critical", False),
                            damage=result["effective_damage"])
                        result["remaining_hp"] = unit.hp
                        result["defeated"] = unit.hp == 0
                    state.save_party()
                    return json.dumps(result)
                except (ValueError, TypeError, KeyError) as exc:
                    state.party = original
                    return json.dumps({"error": str(exc)})
        return json.dumps({"error": f"Monster '{args['monster_name']}' not found in active combat"})
    if name == "use_monster_ability":
        combat = state.party.combat
        if not combat.active or not combat.order:
            return json.dumps({"error": "Combat is not active"})
        unit = combat.order[combat.turn_index]
        if unit.is_player or unit.name.casefold() != args["monster_name"].casefold():
            return json.dumps({"error": "Only the active monster can use a special action"})
        if any(c in {"incapacitated", "paralyzed", "petrified", "stunned", "unconscious"} for c in unit.conditions):
            return json.dumps({"error": "Incapacitated monster cannot use abilities"})
        if unit.action_used:
            return json.dumps({"error": "Monster action already used this turn"})
        try:
            from engines.rules.action_resolution import preflight_action
            preflight_action(unit)
            result = use_monster_action(unit, args["ability_id"])
        except (ValueError, TypeError) as exc:
            return json.dumps({"error": str(exc)})
        unit.action_used = True
        state.save_party()
        return json.dumps(result)
    if name == "apply_monster_condition":
        for unit in state.party.combat.order:
            if not unit.is_player and unit.name.casefold() == args["monster_name"].casefold():
                try:
                    result = add_monster_condition(unit, args["condition"])
                except (ValueError, TypeError) as exc:
                    return json.dumps({"error": str(exc)})
                state.save_party()
                return json.dumps(result)
        return json.dumps({"error": "Monster not found in active combat"})
    if name == "roll_summoned_attack":
        combat = state.party.combat
        if not combat.active or not combat.order:
            return json.dumps({"error": "An active combat is required"})
        attacker = combat.order[combat.turn_index]
        record = next((c for c in state.party.conjurations
                       if c.id == attacker.conjuration_id), None)
        if record is None or record.control != "directed":
            return json.dumps({"error": "Active turn is not a controlled summoned creature"})
        if not record.command:
            return json.dumps({"status": "dodge", "attacker": attacker.name,
                               "reason": "No player direction; undead Dodges and avoids harm"})
        if attacker.hp <= 0 or attacker.action_used or any(c in attacker.conditions for c in
                {"incapacitated", "paralyzed", "petrified", "stunned", "unconscious"}):
            return json.dumps({"error": "Summoned creature cannot attack this turn"})
        target_name = args.get("target")
        target = next((u for u in combat.order if u.name == target_name), None)
        if target is None or target is attacker:
            return json.dumps({"error": "Attack target must be a known different combatant"})
        attack = next((a for a in record.snapshot.get("attacks", [])
                       if a.get("id") == args.get("attack_id")), None)
        if attack is None or type(attack.get("attack_bonus")) is not int:
            return json.dumps({"error": "Unknown or unsupported catalog monster attack"})
        components = attack.get("damage", [])
        if len(components) != 1 or not isinstance(components[0].get("dice"), str):
            return json.dumps({"status": "dm_adjudication", "reason": "Compound or non-dice monster attack requires manual resolution"})
        # DM controls the summon. Use monster attack stats as published,
        # never model-provided bonuses/dice. HP is applied separately through
        # the normal combat resolution tools after any player reactions.
        from engines.rules.action_resolution import preflight_action, resolve_attack
        preflight_action(attacker)
        d20 = random.randint(1, 20)
        bonus = attack["attack_bonus"]
        status_roll = resolve_attack(state, attacker, target.ac, d20 + bonus, natural=d20)
        hit = status_roll["hit"]
        amount = roll_damage(components[0]["dice"], critical=d20 == 20) if hit else 0
        attacker.action_used = True
        state.save_party()
        return json.dumps({"status": "rolled", "attacker": attacker.name,
                "target": target.name, "catalog_attack": attack["id"],
                "natural": d20, "total": status_roll["total"], "status_modifiers": status_roll["status_modifiers"], "target_ac": target.ac,
                "hit": hit, "critical": d20 == 20, "damage": amount if hit else 0,
                "damage_type": components[0].get("damage_type"),
                "next": "Apply confirmed damage through combat tools after reactions"})
    if name == "roll_monster_attack":
        from engines.combat.spell_status import consume_restriction, has_restriction
        attacker = next((u for u in state.party.combat.order
                         if u.name.casefold() == str(args.get("attacker_name", "")).casefold()), None) if state is not None else None
        from engines.rules.action_resolution import preflight_action, resolve_attack
        preflight_action(attacker)
        disadvantage = bool(attacker and has_restriction(attacker, "next_attack_disadvantage"))
        faces = [random.randint(1, 20) for _ in range(2 if disadvantage else 1)]
        d20 = min(faces)
        if disadvantage:
            consume_restriction(attacker, "next_attack_disadvantage")
            state.save_party()
        status_roll = resolve_attack(state, attacker, args["target_ac"], d20 + args["attack_bonus"], natural=d20)
        total_hit = status_roll["total"]
        hit = status_roll["hit"]
        # SRD critical damage doubles the dice but adds any fixed modifier only once.
        dmg = roll_damage(args["damage_dice"], critical=(d20 == 20)) if hit else 0
        return json.dumps(
            {
                "attacker": args["attacker_name"],
                "natural_roll": d20,
                "disadvantage": disadvantage,
                "rolls": faces,
                "total_attack": total_hit, "status_modifiers": status_roll["status_modifiers"],
                "hit": hit,
                "critical": d20 == 20,
                "damage": dmg,
            }
        )

    return json.dumps({"error": f"Unsupported combat tool: {name}"})
