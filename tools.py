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

NARRATIVE_TOOLS = frozenset({"update_environment", "move_to_node"})
RULES_TOOLS = frozenset({"catalog_action", "update_hp", "modify_inventory", "item_action", "modify_currency", "modify_ac", "request_check", "submit_check", "submit_dm_adjudication"})
COMBAT_TOOLS = frozenset({"combat_event", "start_combat", "next_turn", "end_combat", "player_attack", "damage_monster", "use_monster_ability", "apply_monster_condition", "roll_monster_attack"})


def execute_tool(name: str, args: dict, state) -> str:
    """Dispatch to the owning engine, retaining the original JSON contract."""
    if name in NARRATIVE_TOOLS:
        return narrative_tools.execute_tool(name, args, state)
    if name in RULES_TOOLS:
        return rules_tools.execute_tool(name, args, state)
    if name in COMBAT_TOOLS:
        return combat_tools.execute_tool(name, args, state)
    return json.dumps({"error": f"Unknown tool: {name}"})
