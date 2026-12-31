"""Structured combat event and dice operations."""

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
    turn_start, turn_end, spend_budget, take_reaction, set_turn_phase, spend_movement,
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

def _roll_dice(notation: str) -> int:
    match = re.match(r"(\d+)d(\d+)([+-]\d+)?", notation.replace(" ", ""))
    if not match:
        return 0
    count, sides, mod = int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
    return sum(random.randint(1, sides) for _ in range(count)) + mod


# Execute a single model-requested tool against the mutable campaign snapshot.
# Dispatch is name-based; each branch returns a JSON-encoded result/error for
# the assistant's next turn. Mutating branches call save_party() to persist HP,
# inventory, room and initiative changes; roll_monster_attack is informational
# and requires a separate update_hp call to apply damage to player state.
# Args: name must match TOOL_DEFINITIONS; args contains model-supplied values;
# state is the live GameState. Returns JSON text, not a Python result object.
# Limitations: inputs are not universally range-checked; damage/initiative may
# be model-controlled, and only some gameplay constraints are enforced here.
def _combat_event(args: dict, state: GameState) -> dict:
    """Dispatch explicit player-reported and deterministic encounter events.

    Engine state is snapshotted before action, restored on errors, and saved
    only after successful resolution. This prevents partial turn or resource
    consumption when invalid arguments are supplied by the model.
    """
    combat = state.party.combat
    if not combat.active or not combat.order:
        raise ValueError("Combat is not active")
    operation = args["operation"]
    if combat.pending_reaction and operation not in {"save", "concentration_save"}:
        raise ValueError("Pending reaction window must be resolved before continuing the action")
    actor = find_unit(combat, args["actor"])
    target = find_unit(combat, args["target"]) if "target" in args else actor
    if operation == "phase":
        if actor is not combat.order[combat.turn_index]:
            raise ValueError("Only the active combatant may change turn phase")
        result = set_turn_phase(combat, args["phase"])
    elif operation == "move":
        result = spend_movement(combat, actor, args["distance"])
    elif operation == "condition":
        result = apply_condition(target, args["condition"], rounds=args.get("rounds"),
            expires_at=args.get("expires_at", "end"), source=args.get("source", ""),
            save_ability=args.get("save_ability"), save_dc=args.get("save_dc"),
            save_timing=args.get("save_timing", "end"))
    elif operation == "remove_condition":
        result = remove_condition(target, args["condition"])
    elif operation == "save":
        result = resolve_save(target, args["save_ability"], args["save_dc"],
            player_total=args.get("player_total"), end_condition=args.get("condition"))
    elif operation == "concentrate":
        result = begin_concentration(actor, args["effect"], args.get("duration_rounds"))
    elif operation == "concentration_save":
        result = submit_concentration_save(actor, args["player_total"])
    elif operation == "action":
        result = spend_budget(combat, actor, args["kind"])
    elif operation == "reaction":
        result = take_reaction(combat, actor, args["trigger"], args["reaction"])
    elif operation == "multiattack":
        result = begin_multiattack(combat, actor, args["ability_id"])
    elif operation == "strike":
        result = next_multiattack_strike(combat, actor, target,
            advantage=args.get("advantage", False), disadvantage=args.get("disadvantage", False),
            within_five_feet=args.get("within_five_feet", False))
    elif operation == "spell":
        # The character sheet provides the default DC, but the player may
        # declare a different total without a permission check.
        spell_dc = args.get("save_dc")
        if actor.is_player and args.get("save_ability") is not None:
            sheet = next((c for c in state.party.characters
                          if c.name.casefold() == actor.name.casefold()), None)
            if spell_dc is None and sheet:
                spell_dc = sheet.spell_save_dc
        result = resolve_spell(combat, actor, spell=args["spell"], targets=args["targets"],
            damage_dice=args.get("damage_dice"), damage_type=args.get("damage_type"),
            save_ability=args.get("save_ability"), save_dc=spell_dc,
            player_saves=args.get("player_saves"), half_on_success=args.get("half_on_success", False),
            condition_on_failure=args.get("condition_on_failure"),
            concentration_rounds=args.get("concentration_rounds"))
        for unit in combat.order:
            if unit.is_player:
                sheet = next((c for c in state.party.characters if c.name.casefold() == unit.name.casefold()), None)
                if sheet:
                    sheet.hp = unit.hp
    elif operation == "death_save":
        result = death_save(actor, args["roll"])
        if result.get("status") == "revived":
            character = next((c for c in state.party.characters if c.name.casefold() == actor.name.casefold()), None)
            if character:
                character.hp = 1
    elif operation == "damage_player":
        if not target.is_player or type(args.get("damage")) is not int or args["damage"] < 0:
            raise ValueError("damage_player requires a player target and nonnegative damage")
        damage = args["damage"]
        target.hp = max(0, target.hp - damage)
        if target.hp == 0:
            target.conditions = list(dict.fromkeys(target.conditions + ["unconscious"]))
            target.concentration = None
        check = concentration_after_damage(target, damage)
        character = next((c for c in state.party.characters if c.name.casefold() == target.name.casefold()), None)
        if character:
            character.hp = target.hp
        result = {"target": target.name, "remaining_hp": target.hp, "concentration": check}
    else:
        raise ValueError(f"Unsupported combat event operation: {operation}")
    state.save_party()
    return result
