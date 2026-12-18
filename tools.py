import json
import random
import re
from typing import Dict
from state_manager import Combatant, CombatState, GameState

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "start_combat",
            "description": "Start combat using player-rolled initiative totals. Automatically rolls initiative for all active room monsters and sorts the turn order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "player_initiatives": {
                        "type": "object",
                        "description": "Mapping of character name to their rolled initiative total, e.g. {'Valen': 14, 'Lyra': 18}",
                        "additionalProperties": {"type": "integer"},
                    }
                },
                "required": ["player_initiatives"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "next_turn",
            "description": "Advance combat to the next living combatant in the initiative order.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "end_combat",
            "description": "End combat once all monsters are defeated or fled.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "damage_monster",
            "description": "Deal damage to a specific monster in combat and check if it is defeated.",
            "parameters": {
                "type": "object",
                "properties": {
                    "monster_name": {"type": "string"},
                    "damage": {
                        "type": "integer",
                        "description": "Positive damage amount to subtract from monster HP.",
                    },
                },
                "required": ["monster_name", "damage"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_hp",
            "description": "Modify a player character's current HP (negative for damage, positive for healing).",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "delta": {"type": "integer"},
                },
                "required": ["character_name", "delta"],
            },
        },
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
                    "action": {"type": "string", "enum": ["add", "remove"]},
                },
                "required": ["character_name", "item", "action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_to_node",
            "description": "Move the party to a connected adventure node ID.",
            "parameters": {
                "type": "object",
                "properties": {"next_node_id": {"type": "string"}},
                "required": ["next_node_id"],
            },
        },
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
                    "damage_dice": {"type": "string"},
                },
                "required": ["attacker_name", "attack_bonus", "target_ac", "damage_dice"],
            },
        },
    },
]


def _roll_dice(notation: str) -> int:
    match = re.match(r"(\d+)d(\d+)([+-]\d+)?", notation.replace(" ", ""))
    if not match:
        return 0
    count, sides, mod = int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
    return sum(random.randint(1, sides) for _ in range(count)) + mod


def execute_tool(name: str, args: dict, state: GameState) -> str:
    if name == "start_combat":
        combatants = []
        player_inits: Dict[str, int] = args["player_initiatives"]

        for char in state.party.characters:
            init_val = player_inits.get(char.name, random.randint(1, 20) + char.dex_mod)
            combatants.append(
                Combatant(
                    name=char.name,
                    initiative=init_val,
                    is_player=True,
                    hp=char.hp,
                    max_hp=char.max_hp,
                    ac=char.ac,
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
                    initiative=random.randint(1, 20) + m.dex_mod,
                    is_player=False,
                    hp=m.hp,
                    max_hp=m.hp,
                    ac=m.ac,
                    attack_bonus=m.attack_bonus,
                    damage_dice=m.damage_dice,
                )
            )

        combatants.sort(key=lambda c: c.initiative, reverse=True)
        state.party.combat = CombatState(active=True, round_num=1, turn_index=0, order=combatants)
        state.save_party()
        first = combatants[0]
        return json.dumps(
            {
                "status": "combat_started",
                "order": [
                    {"name": c.name, "initiative": c.initiative, "is_player": c.is_player}
                    for c in combatants
                ],
                "active_turn": first.name,
            }
        )

    if name == "next_turn":
        combat = state.party.combat
        if not combat.active or not combat.order:
            return json.dumps({"error": "Combat is not active"})

        for _ in range(len(combat.order)):
            combat.turn_index += 1
            if combat.turn_index >= len(combat.order):
                combat.turn_index = 0
                combat.round_num += 1
            current = combat.order[combat.turn_index]
            if current.hp > 0:
                state.save_party()
                return json.dumps(
                    {
                        "round": combat.round_num,
                        "active_combatant": current.model_dump(),
                    }
                )
        return json.dumps({"status": "no_living_combatants"})

    if name == "end_combat":
        state.party.combat = CombatState(active=False)
        state.save_party()
        return json.dumps({"status": "combat_ended"})

    if name == "damage_monster":
        for c in state.party.combat.order:
            if not c.is_player and c.name.lower() == args["monster_name"].lower():
                c.hp = max(0, c.hp - args["damage"])
                defeated = c.hp == 0
                state.save_party()
                return json.dumps(
                    {
                        "monster": c.name,
                        "remaining_hp": c.hp,
                        "defeated": defeated,
                    }
                )
        return json.dumps({"error": f"Monster '{args['monster_name']}' not found in active combat"})

    if name == "update_hp":
        for char in state.party.characters:
            if char.name.lower() == args["character_name"].lower():
                char.hp = max(0, min(char.max_hp, char.hp + args["delta"]))
                for c in state.party.combat.order:
                    if c.is_player and c.name.lower() == char.name.lower():
                        c.hp = char.hp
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
        if state.party.combat.active:
            return json.dumps(
                {"error": "Cannot leave room while combat is active. Call end_combat first."}
            )
        next_id = args["next_node_id"]
        if next_id in state.module.nodes:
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
        return json.dumps(
            {
                "attacker": args["attacker_name"],
                "natural_roll": d20,
                "total_attack": total_hit,
                "hit": hit,
                "damage": dmg,
            }
        )

    return json.dumps({"error": "Unknown tool"})
