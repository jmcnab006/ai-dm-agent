import json
import random
import re
from state_manager import GameState

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "update_hp",
            "description": "Modify a character's current HP (negative for damage, positive for healing).",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "delta": {"type": "integer", "description": "Negative to deal damage, positive to heal."}
                },
                "required": ["character_name", "delta"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "modify_inventory",
            "description": "Add or remove an item from a character's inventory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "item": {"type": "string"},
                    "action": {"type": "string", "enum": ["add", "remove"]}
                },
                "required": ["character_name", "item", "action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "move_to_node",
            "description": "Move the party to a connected adventure node ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "next_node_id": {"type": "string"}
                },
                "required": ["next_node_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "roll_monster_attack",
            "description": "Roll a d20 attack and damage for a monster or trap against a target AC.",
            "parameters": {
                "type": "object",
                "properties": {
                    "attacker_name": {"type": "string"},
                    "attack_bonus": {"type": "integer"},
                    "target_ac": {"type": "integer"},
                    "damage_dice": {"type": "string", "description": "Dice notation like 1d6+2"}
                },
                "required": ["attacker_name", "attack_bonus", "target_ac", "damage_dice"]
            }
        }
    }
]


def _roll_dice(notation: str) -> int:
    match = re.match(r"(\d+)d(\d+)([+-]\d+)?", notation.replace(" ", ""))
    if not match:
        return 0
    count, sides, mod = int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
    return sum(random.randint(1, sides) for _ in range(count)) + mod


def execute_tool(name: str, args: dict, state: GameState) -> str:
    if name == "update_hp":
        for char in state.party.characters:
            if char.name.lower() == args["character_name"].lower():
                char.hp = max(0, min(char.max_hp, char.hp + args["delta"]))
                state.save_party()
                return json.dumps({"status": "ok", "character": char.name, "new_hp": char.hp})
        return json.dumps({"error": "Character not found"})

    if name == "modify_inventory":
        for char in state.party.characters:
            if char.name.lower() == args["character_name"].lower():
                if args["action"] == "add":
                    char.inventory.append(args["item"])
                elif args["action"] == "remove" and args["item"] in char.inventory:
                    char.inventory.remove(args["item"])
                state.save_party()
                return json.dumps({"status": "ok", "inventory": char.inventory})
        return json.dumps({"error": "Character not found"})

    if name == "move_to_node":
        next_id = args["next_node_id"]
        if next_id in state.adventure:
            state.party.current_node = next_id
            state.save_party()
            return json.dumps({"status": "ok", "new_node": state.active_node.model_dump()})
        return json.dumps({"error": f"Node {next_id} does not exist"})

    if name == "roll_monster_attack":
        d20 = random.randint(1, 20)
        total_hit = d20 + args["attack_bonus"]
        hit = d20 == 20 or (d20 != 1 and total_hit >= args["target_ac"])
        dmg = _roll_dice(args["damage_dice"]) if hit else 0
        if d20 == 20:
            dmg += _roll_dice(args["damage_dice"])
        return json.dumps({
            "attacker": args["attacker_name"],
            "natural_roll": d20,
            "total_attack": total_hit,
            "hit": hit,
            "damage": dmg
        })

    return json.dumps({"error": "Unknown tool"})

