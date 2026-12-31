"""Narrative tool implementations; called through the public tool facade."""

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
    if name == "update_environment":
        allowed = {"lighting", "visibility", "terrain", "weather", "hazards", "notes"}
        if not args or any(key not in allowed for key in args):
            return json.dumps({"error": "Specify one or more supported environment fields"})
        for key, value in args.items():
            if key == "hazards":
                if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                    return json.dumps({"error": "hazards must be a list of strings"})
            elif not isinstance(value, str):
                return json.dumps({"error": f"{key} must be a string"})
        from engines.rules.object_effects import refresh_scene_lighting
        for key, value in args.items():
            if key == 'lighting':
                # DM updates the ambient baseline; active spells remain visible.
                state.party.environment.ambient_lighting = value
            else:
                setattr(state.party.environment, key, value)
        refresh_scene_lighting(state.party)
        state.save_party()
        return json.dumps({"status": "ok", "environment": state.party.environment.model_dump()})
    if name == "advance_exploration":
        from engines.narrative.exploration_clock import advance_exploration
        try:
            return json.dumps(advance_exploration(state, **args))
        except (ValueError, TypeError) as exc:
            return json.dumps({"error": str(exc)})
    if name == "move_to_node":
        travel_seconds = args.get("travel_seconds", 60)
        if type(travel_seconds) is not int or not 1 <= travel_seconds <= 86400:
            return json.dumps({"error": "travel_seconds must be 1-86400"})
        next_id = args.get("next_node_id")
        if next_id not in state.module.nodes:
            return json.dumps({"error": f"Node {next_id} does not exist"})
        if next_id == state.party.current_node:
            return json.dumps({"status": "already_here", "current_node": next_id})
        bypass = args.get("bypass_encounter", False)
        if type(bypass) is not bool:
            return json.dumps({"error": "bypass_encounter must be boolean"})
        if state.party.combat.active and not bypass:
            return json.dumps({"error": "Resolve the current combat before leaving or explicitly bypass it", "encounter_node_id": state.party.combat.encounter_node_id})
        current_id = state.party.current_node
        unresolved = (bool(state.active_node.monsters)
                      and current_id not in state.party.resolved_encounter_nodes)
        if unresolved and not bypass:
            return json.dumps({
                "status": "encounter_pending",
                "current_node": current_id,
                "monsters": [m.name for m in state.active_node.monsters],
                "message": "The party has not resolved or explicitly bypassed this encounter. Ask for player initiative if hostilities begin; otherwise negotiate or bypass explicitly before moving."
            })
        if bypass and current_id not in state.party.resolved_encounter_nodes:
            state.party.resolved_encounter_nodes.append(current_id)
        if bypass and state.party.combat.active:
            state.party.combat = CombatState(active=False)
        if next_id in state.module.nodes:
            state.party.current_node = next_id
            # Scene changes are local to the old room. Load public defaults
            # for the destination so smoke, light and hazards do not leak.
            state.party.environment = state.environment_for_node()
            from engines.rules.object_effects import refresh_scene_lighting
            refresh_scene_lighting(state.party)
            from engines.narrative.exploration_clock import advance_exploration
            elapsed = advance_exploration(state, activity="travel", seconds=travel_seconds)
            return json.dumps({"status": "ok", "new_node": state.active_node.model_dump(),
                               "time": elapsed})
        return json.dumps({"error": f"Node {next_id} does not exist"})

    return json.dumps({"error": f"Unsupported narrative tool: {name}"})
