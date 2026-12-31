"""Expose only the tools needed for the selected engine context."""
from agent.tool_definitions import TOOL_DEFINITIONS
from tools import NARRATIVE_TOOLS, RULES_TOOLS, COMBAT_TOOLS, REACTION_TOOLS, execute_tool

GROUPS = {"narrative": NARRATIVE_TOOLS | {"reaction_policy"}, "rules": RULES_TOOLS | {"reaction_policy"}, "combat": COMBAT_TOOLS | REACTION_TOOLS}

# Possessions are a cross-cutting state concern. A scene can award an item
# when players open a chest or receive a gift, even if their message contains
# no inventory keyword. Make the two inventory tools available during every
# narrative turn without loading the entire rules or combat tool catalog.
NARRATIVE_INVENTORY_TOOLS = frozenset({"resolve_action", "modify_inventory", "item_action", "conjuration_action", "modify_character", "take_rest"})


class ToolRegistry:
    def __init__(self, definitions=None, executor=execute_tool):
        self.definitions = definitions if definitions is not None else TOOL_DEFINITIONS
        self.executor = executor
        self.by_name = {item["function"]["name"]: item for item in self.definitions}

    def select(self, intent):
        names = set().union(*(GROUPS[e] for e in intent.engines))
        if "narrative" in intent.engines:
            names.update(NARRATIVE_INVENTORY_TOOLS)
        return [entry for name, entry in self.by_name.items() if name in names]

    def execute(self, name, args, state, intent):
        if name not in {entry["function"]["name"] for entry in self.select(intent)}:
            return '{"error": "Tool unavailable in current context"}'
        return self.executor(name, args, state)
