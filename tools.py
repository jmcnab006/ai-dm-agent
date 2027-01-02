"""Compatibility facade for AI-DM-Agent model tool definitions and dispatch.

Implementation lives in the narrative, rules, and combat engines. Existing
imports of ``tools.execute_tool`` remain supported during the transition.
"""
import json
import random  # Shared module; legacy tests patch tools.random.randint.
from agent.tool_definitions import TOOL_DEFINITIONS
from engines.narrative import tool_handlers as narrative_tools
from engines.rules import tool_handlers as rules_tools
from engines.combat import tool_handlers as combat_tools

NARRATIVE_TOOLS = frozenset({"update_environment", "move_to_node", "advance_exploration"})
RULES_TOOLS = frozenset({"resolve_action", "catalog_action", "resolve_effect_event", "conjuration_action", "update_hp", "modify_character", "take_rest", "modify_inventory", "item_action", "modify_currency", "modify_ac", "request_check", "submit_check", "submit_dm_adjudication"})
REACTION_TOOLS = frozenset({"reaction_policy", "reaction_window", "resolve_reaction_window"})
COMBAT_TOOLS = frozenset({"combat_event", "start_combat", "next_turn", "end_combat", "player_attack", "damage_monster", "use_monster_ability", "apply_monster_condition", "roll_monster_attack", "roll_summoned_attack"})


def execute_tool(name: str, args: dict, state) -> str:
    """Run engine commands through the shared action transaction."""
    from engines.rules.action_engine import dispatch_action
    return dispatch_action(state, lambda: _dispatch(name, args, state))


def _dispatch(name: str, args: dict, state) -> str:
    """Route a command to its owning engine."""
    if any(f.action == "trigger_operations" for f in getattr(getattr(state, "party", None), "execution_stack", [])) and name not in {"submit_resolution", "submit_check", "submit_dm_adjudication"}:
        return json.dumps({"error": "Resolve the pending mechanical operation first"})
    if name == "submit_resolution":
        from engines.rules.action_engine import submit_resolution
        try:
            return json.dumps(submit_resolution(state, **args))
        except (ValueError, TypeError, KeyError) as exc:
            return json.dumps({"error": str(exc)})
    if name in REACTION_TOOLS:
        from engines.combat.reactions import (set_reaction_policy, list_reaction_policies,
            open_reaction_window, resolve_reaction_window)
        try:
            if name == "reaction_policy":
                if args.get("operation") == "list":
                    result = list_reaction_policies(state, args["character_name"])
                else:
                    result = set_reaction_policy(state, character_name=args["character_name"],
                        reaction=args["reaction"], trigger=args["trigger"],
                        mode=args.get("mode"), minimum_spell_level=args.get("minimum_spell_level"),
                        prevent_hit=args.get("prevent_hit", False),
                        remove=args.get("operation") == "remove")
            elif name == "reaction_window":
                result = open_reaction_window(state, **args)
            else:
                result = resolve_reaction_window(state, **args)
            return json.dumps(result)
        except (ValueError, TypeError, KeyError) as exc:
            return json.dumps({"error": str(exc)})
    if state is not None and getattr(getattr(getattr(state, "party", None), "combat", None), "pending_reaction", None) and name in {"catalog_action", "player_attack", "use_monster_ability", "roll_monster_attack", "damage_monster", "end_combat"}:
        return json.dumps({"error": "Pending reaction window must resolve before action continues", "window_id": state.party.combat.pending_reaction["id"]})
    if name in NARRATIVE_TOOLS:
        return narrative_tools.execute_tool(name, args, state)
    if name in RULES_TOOLS:
        return rules_tools.execute_tool(name, args, state)
    if name in COMBAT_TOOLS:
        return combat_tools.execute_tool(name, args, state)
    return json.dumps({"error": f"Unknown tool: {name}"})
