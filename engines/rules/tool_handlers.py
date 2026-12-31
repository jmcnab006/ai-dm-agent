"""Rules tool implementations; called through the public tool facade."""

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
    if name in {"request_check", "submit_check"}:
        from engines.rules.resolution import D20Request, request_check, submit_check
        try:
            if name == "request_check":
                return json.dumps(request_check(state, D20Request.model_validate(args)))
            return json.dumps(submit_check(state, **args))
        except (ValueError, TypeError, KeyError) as exc:
            return json.dumps({"error": str(exc)})
    if name == "submit_dm_adjudication":
        from engines.rules.adjudication import submit_adjudication
        try:
            return json.dumps(submit_adjudication(state, **args))
        except (ValueError, TypeError, KeyError) as exc:
            return json.dumps({"error": str(exc)})
    if name == "conjuration_action":
        from engines.rules.conjurations import execute_conjuration
        snapshot = state.party.model_copy(deep=True)
        try:
            result = execute_conjuration(state, args)
            state.save_party()
            return json.dumps(result)
        except (ValueError, TypeError, KeyError) as exc:
            state.party = snapshot
            return json.dumps({"error": str(exc)})
    if name == "resolve_effect_event":
        from engines.combat.persistent_effects import resolve_effect_event
        original = state.party.model_copy(deep=True)
        try:
            return json.dumps(resolve_effect_event(
                state, args["event_id"], target_name=args.get("target"),
                player_total=args.get("player_total"), damage=args.get("damage"),
                dismiss=args.get("dismiss", False), gate_confirmed=args.get("gate_confirmed")))
        except (ValueError, KeyError, TypeError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})
    if name == "resolve_pending_damage":
        from engines.combat.persistent_effects import resolve_pending_damage
        original = state.party.model_copy(deep=True)
        try:
            return json.dumps(resolve_pending_damage(state, args["target"], args["event_id"]))
        except (ValueError, KeyError, TypeError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})
    if name == "catalog_action":
        original = state.party.model_copy(deep=True)
        try:
            return json.dumps(resolve_catalog_action(state, args))
        except (KeyError, ValueError, TypeError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})
    if name == "update_hp":
        for char in state.party.characters:
            if char.matches_name(args["character_name"]):
                char.hp = max(0, min(char.max_hp, char.hp + args["delta"]))
                concentration = None
                for c in state.party.combat.order:
                    if c.is_player and c.name.lower() == char.name.lower():
                        previous_hp = c.hp
                        c.hp = char.hp
                        if c.hp == 0:
                            apply_condition(c, "unconscious")
                        elif previous_hp == 0 and c.hp > 0:
                            remove_condition(c, "unconscious")
                            c.death_successes = 0
                            c.death_failures = 0
                            c.stable = False
                        if args["delta"] < 0:
                            concentration = concentration_after_damage(c, -args["delta"])
                if not state.party.combat.active and char.concentration and args["delta"] < 0:
                    if char.hp == 0:
                        char.concentration = None
                        char.pending_concentration_dc = None
                        from engines.combat.persistent_effects import expire_character_concentration
                        expire_character_concentration(state.party)
                        concentration = {"status": "broken", "reason": "zero_hp"}
                    else:
                        char.pending_concentration_dc = min(30, max(10, (-args["delta"]) // 2))
                        concentration = {"status": "pending_player_save", "dc": char.pending_concentration_dc, "ability": "con"}
                elif state.party.combat.active:
                    player = next((u for u in state.party.combat.order if u.is_player and u.name.casefold() == char.name.casefold()), None)
                    if player:
                        char.concentration = player.concentration.copy() if player.concentration else None
                        char.pending_concentration_dc = player.pending_concentration_dc
                        if concentration and concentration.get("status") == "broken":
                            from engines.combat.persistent_effects import expire_caster_effects
                            expire_caster_effects(state.party.combat, player)
                            for unit in state.party.combat.order:
                                if unit.is_player:
                                    sheet = next((c for c in state.party.characters if c.name.casefold() == unit.name.casefold()), None)
                                    if sheet:
                                        sheet.ac = unit.ac
                                        sheet.speed = unit.speed
                                        sheet.effect_state = unit.effect_state.copy()
                state.save_party()
                return json.dumps({"status": "ok", "character": char.name, "new_hp": char.hp,
                                   "concentration": concentration})
        return json.dumps({"error": "Character not found"})
    if name == "modify_ac":
        from ac_manager import change_character_ac
        character = next((c for c in state.party.characters
                          if c.matches_name(str(args.get("character_name", "")))), None)
        if character is None:
            return json.dumps({"error": "Character not found"})
        try:
            return json.dumps(change_character_ac(state, character,
                                                  ac=args.get("ac"), delta=args.get("delta")))
        except (ValueError, TypeError) as exc:
            return json.dumps({"error": str(exc)})
    if name == "modify_inventory":
        character = next((c for c in state.party.characters
                          if c.matches_name(str(args.get("character_name", "")))), None)
        if character is None:
            return json.dumps({"error": "Character not found"})
        try:
            declared_item = args.get("item", "")
            action = args.get("action", "")
            if action == "use" and not any(x.name.casefold() == str(declared_item).casefold()
                                           for x in character.inventory):
                # Player asserts the item existed, but it need not be kept
                # after a completed use. Preserve the declaration in result.
                from inventory import InventoryItem
                character.inventory.append(InventoryItem(name=declared_item))
            result = change_inventory(character.inventory, declared_item,
                                      action, args.get("quantity", 1))
            if hasattr(state.party, "world_lights"):
                from engines.rules.object_effects import expire_objects
                result.update(expire_objects(state))
            state.save_party()
            return json.dumps({"status": "ok", **result})
        except (ValueError, TypeError) as exc:
            return json.dumps({"error": str(exc)})
    if name == "item_action":
        snapshot = state.party.model_copy(deep=True)
        try:
            return json.dumps({"status": "ok", **resolve_item_action(state, args)})
        except (ValueError, TypeError, KeyError) as exc:
            state.party = snapshot
            return json.dumps({"error": str(exc)})
    if name == "modify_currency":
        character = next((c for c in state.party.characters if c.matches_name(str(args.get("character_name", "")))), None)
        if character is None:
            return json.dumps({"error": "Character not found"})
        denomination = args.get("denomination")
        amount = args.get("amount")
        if denomination not in {"pp", "gp", "ep", "sp", "cp"} or type(amount) is not int:
            return json.dumps({"error": "Expected a valid denomination and integer amount"})
        balance = getattr(character.currency, denomination)
        if balance + amount < 0:
            return json.dumps({"error": "Insufficient currency", "available": balance})
        setattr(character.currency, denomination, balance + amount)
        state.save_party()
        return json.dumps({"status": "ok", "character": character.name, "currency": character.currency.model_dump()})

    return json.dumps({"error": f"Unsupported rules tool: {name}"})
