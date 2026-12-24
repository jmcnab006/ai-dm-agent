# Model-callable actions that enforce and persist selected game mechanics.
# TOOL_DEFINITIONS is the OpenAI Chat Completions JSON tool schema; execute_tool
# is the local dispatcher implementing the same names and argument contracts.
# This separation prevents the model from editing party.json directly, but the
# dispatcher currently trusts some model-supplied values without validation.
import json
import random
import re
from typing import Dict
from state_manager import Combatant, CombatState, GameState

# Public tool catalog exposed on every DM model request. Descriptions guide
# model selection; parameters are JSON-schema shapes, not Python validators.
# When adding an operation, update this catalog AND execute_tool below; keep
# parameter names in sync or the model will request unsupported arguments.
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
            "description": "Add, remove, or use items. Inventory stores Item, Item (N), or Item (remaining/max). quantity is a positive number of items or uses; use consumes one by default. Charged items retain an empty (0/max) entry.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "item": {"type": "string"},
                    "action": {"type": "string", "enum": ["add", "remove", "use"]},
                    "quantity": {"type": "integer", "minimum": 1, "description": "Number of items or charges; defaults to 1. For charged items, remove discards whole kits while use spends charges."},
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
    {
        "type": "function",
        "function": {
            "name": "update_environment",
            "description": "Record player-observable scene changes: lighting, visibility, terrain, weather, hazards, or notes. Do not disclose hidden DM secrets.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lighting": {"type": "string"},
                    "visibility": {"type": "string"},
                    "terrain": {"type": "string"},
                    "weather": {"type": "string"},
                    "hazards": {"type": "array", "items": {"type": "string"}},
                    "notes": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modify_currency",
            "description": "Adjust a character's coins for a confirmed payment, reward, or exchange. Amount is signed; the tool rejects negative balances.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "denomination": {"type": "string", "enum": ["pp", "gp", "ep", "sp", "cp"]},
                    "amount": {"type": "integer"},
                },
                "required": ["character_name", "denomination", "amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modify_valuable",
            "description": "Add, remove, or appraise a distinct gem, piece of jewelry, or art object. Use a unique valuable_id to remove or appraise existing entries. value_gp is per item; omitted values remain unknown.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "action": {"type": "string", "enum": ["add", "remove", "appraise"]},
                    "valuable_id": {"type": "string"},
                    "name": {"type": "string"},
                    "quantity": {"type": "integer", "minimum": 1},
                    "value_gp": {"type": "number", "minimum": 0},
                    "description": {"type": "string"},
                },
                "required": ["character_name", "action"],
            },
        },
    },
]


# Evaluate simple tabletop dice notation such as 2d6+3 or 1d8-1.
# Strip whitespace, parse the first matching dice expression, sum uniform
# randint rolls and apply the optional integer modifier. Unsupported notation
# returns zero (rather than raising), and re.match does not require consuming
# trailing text. It is not a general dice expression evaluator or parser.
# Args: notation is a dice string; returns the rolled integer total.
def _roll_dice(notation: str) -> int:
    match = re.match(r"(\d+)d(\d+)([+-]\d+)?", notation.replace(" ", ""))
    if not match:
        return 0
    count, sides, mod = int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
    return sum(random.randint(1, sides) for _ in range(count)) + mod


# Parse inventory text without changing the character's list-of-strings schema.
# A trailing numeric suffix means quantity; a slash suffix means remaining uses
# and capacity. Parentheses elsewhere in names are treated as literal text.
# Examples: "Rations (8)", "Healer's Kit (7/10)", "Greatsword".
_INVENTORY_SUFFIX = re.compile(r"^(?P<name>.+?)\s*\((?P<count>\d+)(?:/(?P<maximum>\d+))?\)$")


def _parse_inventory_entry(entry: str) -> tuple[str, int, int | None]:
    """Return (base name, current count, capacity or None) for one entry.

    A plain item represents a quantity of one. Existing entries are expected
    to be valid; malformed or zero-count stacks raise ValueError rather than
    being silently changed. A charged item may have zero remaining uses.
    """
    if not isinstance(entry, str) or not entry.strip():
        raise ValueError("Inventory item name must be a non-empty string")
    text = entry.strip()
    match = _INVENTORY_SUFFIX.fullmatch(text)
    if not match:
        return text, 1, None
    name = match.group("name").strip()
    count = int(match.group("count"))
    maximum = int(match.group("maximum")) if match.group("maximum") else None
    if not name or (maximum is None and count < 1) or (maximum is not None and (maximum < 1 or count > maximum)):
        raise ValueError(f"Invalid inventory quantity: {entry}")
    return name, count, maximum


def _format_inventory_entry(name: str, count: int, maximum: int | None) -> str:
    """Serialize inventory counts without attaching (1) to ordinary items."""
    if maximum is not None:
        return f"{name} ({count}/{maximum})"
    return name if count == 1 else f"{name} ({count})"


def _change_inventory(inventory: list[str], item: str, action: str, quantity: int = 1) -> dict:
    """Safely mutate an inventory list and return a structured result.

    Atomicity: validate the operation and available counts before assignment.
    For charged items, `use` spends charges, `remove` removes the physical item,
    and `add` refills charges (up to its fixed maximum). Noncharged stacks treat
    `use` like `remove`. New charged entries can be added with `Item (N/M)`.
    Requests must not include a stack suffix; supply `quantity` separately.
    """
    if action not in {"add", "remove", "use"}:
        return {"error": "action must be add, remove, or use"}
    if type(quantity) is not int or quantity < 1:
        return {"error": "quantity must be a positive integer"}
    try:
        requested_name, initial_count, initial_max = _parse_inventory_entry(item)
        if not isinstance(item, str) or not item.strip():
            return {"error": "item must be a non-empty string"}
        # Only 'add' accepts a charged-item notation for initial creation.
        if initial_max is None and _INVENTORY_SUFFIX.fullmatch(item.strip()):
            return {"error": "Pass the item name without (N); use quantity instead"}
        if initial_max is not None and (action != "add" or quantity != 1):
            return {"error": "Charged-item notation is only allowed for add with quantity=1"}
        parsed = [_parse_inventory_entry(value) for value in inventory]
    except ValueError as exc:
        return {"error": str(exc)}

    matches = [i for i, (name, _, _) in enumerate(parsed)
               if name.casefold() == requested_name.casefold()]
    if len(matches) > 1:
        return {"error": "Ambiguous duplicate inventory entries; consolidate the item first"}
    if not matches:
        if action != "add":
            return {"error": f"Item '{requested_name}' not found"}
        if initial_max is not None:
            if initial_count > initial_max:
                return {"error": "Remaining uses exceed item capacity"}
            inventory.append(_format_inventory_entry(requested_name, initial_count, initial_max))
        else:
            inventory.append(_format_inventory_entry(requested_name, quantity, None))
        return {"status": "ok", "item": inventory[-1], "inventory": inventory}

    index = matches[0]
    name, current, maximum = parsed[index]
    if maximum is not None:
        if initial_max is not None and initial_max != maximum:
            return {"error": "Item already exists with a different maximum charge count"}
        if action == "add":
            if current + quantity > maximum:
                return {"error": "Cannot exceed maximum charges", "available_capacity": maximum - current}
            current += quantity
        elif action == "use":
            if quantity > current:
                return {"error": "Insufficient remaining uses", "available": current}
            current -= quantity
        else:
            if quantity != 1:
                return {"error": "A charged entry represents one item; remove quantity must be 1"}
            del inventory[index]
            return {"status": "ok", "item": name, "inventory": inventory}
    else:
        if initial_max is not None:
            return {"error": "Existing item is not charge-tracked"}
        if action == "add":
            current += quantity
        else:
            if quantity > current:
                return {"error": "Insufficient item quantity", "available": current}
            current -= quantity
            if current == 0:
                del inventory[index]
                return {"status": "ok", "item": name, "inventory": inventory}
    updated = _format_inventory_entry(name, current, maximum)
    inventory[index] = updated
    return {"status": "ok", "item": updated, "inventory": inventory}


# Execute a single model-requested tool against the mutable campaign snapshot.
# Dispatch is name-based; each branch returns a JSON-encoded result/error for
# the assistant's next turn. Mutating branches call save_party() to persist HP,
# inventory, room and initiative changes; roll_monster_attack is informational
# and requires a separate update_hp call to apply damage to player state.
# Args: name must match TOOL_DEFINITIONS; args contains model-supplied values;
# state is the live GameState. Returns JSON text, not a Python result object.
# Limitations: inputs are not universally range-checked; damage/initiative may
# be model-controlled, and only some gameplay constraints are enforced here.
def execute_tool(name: str, args: dict, state: GameState) -> str:
    # Build an initiative roster from party sheets and current-room monsters. Missing player initiative totals are silently rolled here, even though the DM prompt asks players to roll. Duplicate monster names get numeric suffixes.
    if name == "start_combat":
        combatants = []
        player_inits: Dict[str, int] = args["player_initiatives"]

        for char in state.party.characters:
            # Prefer the roll supplied by the players; only use the sheet
            # initiative bonus for compatibility with incomplete input.
            init_val = player_inits.get(char.name, random.randint(1, 20) + char.initiative_bonus)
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

    # Advance the circular initiative pointer, skip combatants at zero HP, and increment the round when wrapping. A completely defeated roster produces no_living_combatants.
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

    # Reset combat to its initial inactive state. The model is responsible for deciding when all foes are gone; this branch does not independently verify victory.
    if name == "end_combat":
        state.party.combat = CombatState(active=False)
        state.save_party()
        return json.dumps({"status": "combat_ended"})

    # Find a current non-player combatant by case-insensitive display name. Clamp its remaining HP at zero. Negative damage is not rejected here and can increase HP.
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

    # Apply signed damage/healing to a party character, clamp within 0..max_hp and mirror HP into the active combat copy to keep the HUD consistent.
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

    # The in-memory inventory remains List[str]; parse and modify quantity or
    # charge suffixes deterministically rather than asking the model to rewrite
    # strings. Failed requests do not save or alter inventory state.
    if name == "modify_inventory":
        character = next((c for c in state.party.characters
                          if c.name.casefold() == str(args.get("character_name", "")).casefold()), None)
        if character is None:
            return json.dumps({"error": "Character not found"})
        result = _change_inventory(
            character.inventory,
            args.get("item"),
            args.get("action"),
            args.get("quantity", 1),
        )
        if result.get("status") == "ok":
            state.save_party()
        return json.dumps(result)

    # Change location only when combat is inactive and the requested node exists. Current code does not check whether the node is reachable through an exit from the current room.
    # Persist explicitly observed environmental changes across model turns.
    # Missing arguments leave existing values untouched; [] clears hazards.
    # Reject unexpected keys rather than permitting arbitrary state mutation.
    # Coin updates are all-or-nothing and never implicitly change denominations.
    if name == "modify_currency":
        character = next((c for c in state.party.characters if c.name.casefold() == str(args.get("character_name", "")).casefold()), None)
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

    # Treasure uses stable IDs so identical-looking objects remain independent.
    # Adding an item with no appraisal stores an unknown value rather than zero.
    if name == "modify_valuable":
        from state_manager import Valuable
        character = next((c for c in state.party.characters if c.name.casefold() == str(args.get("character_name", "")).casefold()), None)
        if character is None:
            return json.dumps({"error": "Character not found"})
        action = args.get("action")
        quantity = args.get("quantity", 1)
        if type(quantity) is not int or quantity < 1:
            return json.dumps({"error": "quantity must be a positive integer"})
        if action == "add":
            try:
                item = Valuable(name=args.get("name", ""), quantity=quantity,
                                value_gp=args.get("value_gp"), description=args.get("description", ""))
            except (ValueError, TypeError) as exc:
                return json.dumps({"error": str(exc)})
            character.valuables.append(item)
            state.save_party()
            return json.dumps({"status": "ok", "valuable": item.model_dump()})
        if action not in {"remove", "appraise"}:
            return json.dumps({"error": "action must be add, remove, or appraise"})
        valuable_id = args.get("valuable_id")
        item = next((v for v in character.valuables if v.id == valuable_id), None)
        if item is None:
            return json.dumps({"error": "Valuable ID not found; use the ID from the character sheet"})
        if action == "remove":
            if quantity > item.quantity:
                return json.dumps({"error": "Insufficient valuable quantity", "available": item.quantity})
            item.quantity -= quantity
            if item.quantity == 0:
                character.valuables.remove(item)
        else:
            value = args.get("value_gp")
            if type(value) not in {int, float} or value < 0:
                return json.dumps({"error": "appraise requires a nonnegative value_gp"})
            item.value_gp = value
        state.save_party()
        return json.dumps({"status": "ok", "valuable_id": valuable_id, "valuables": [v.model_dump() for v in character.valuables]})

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
        for key, value in args.items():
            setattr(state.party.environment, key, value)
        state.save_party()
        return json.dumps({"status": "ok", "environment": state.party.environment.model_dump()})

    if name == "move_to_node":
        if state.party.combat.active:
            return json.dumps(
                {"error": "Cannot leave room while combat is active. Call end_combat first."}
            )
        next_id = args["next_node_id"]
        if next_id in state.module.nodes:
            state.party.current_node = next_id
            # Scene changes are local to the old room. Load public defaults
            # for the destination so smoke, light and hazards do not leak.
            state.party.environment = state.environment_for_node()
            state.save_party()
            return json.dumps({"status": "ok", "new_node": state.active_node.model_dump()})
        return json.dumps({"error": f"Node {next_id} does not exist"})

    # Roll a monster attack against supplied AC, honoring natural 1 miss and natural 20 hit. Critical hits roll damage twice; the returned damage does not itself modify target HP.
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
