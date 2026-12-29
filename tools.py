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
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "catalog_action",
            "description": "Resolve known SRD spell/ability effects; unregistered player abilities/spells are accepted for narrative adjudication. Character spell DC is a default, not a permission gate. Monster saves are automated; players report their own rolls.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["spell", "ability"]},
                    "id": {"type": "string"},
                    "actor": {"type": "string"},
                    "targets": {"type": "array", "items": {"type": "string"}},
                    "targets_confirmed": {"type": "boolean"},
                    "description": {"type": "string", "description": "Player-described effect for an unregistered ability/spell"},
                    "save_dc": {"type": "integer"},
                    "player_saves": {"type": "object", "additionalProperties": {"type": "integer"}},
                },
                "required": ["kind", "id", "actor"],
                "additionalProperties": False,
            },
        },
    },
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
            "name": "player_attack",
            "description": "Resolve a player-reported attack TOTAL (hit=) and damage (damage=). Compare against monster AC before applying damage. Do not roll player dice. Weapon properties come from the item catalog or the sole equipped weapon; custom weapons remain narrative. Never call damage_monster again for this attack.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "monster_name": {"type": "string"},
                    "hit_total": {"type": "integer", "description": "Complete player-reported attack roll, including modifiers"},
                    "damage": {"type": "integer", "minimum": 0},
                    "weapon": {"type": "string", "description": "Declared weapon; omit for equipped weapon fallback"},
                    "damage_type": {"type": "string", "description": "Explicit player-declared damage type; omit to use weapon catalog"},
                    "critical": {"type": "boolean", "description": "Only true for an explicitly declared critical; defaults false"}
                },
                "required": ["character_name", "monster_name", "hit_total", "damage"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "damage_monster",
            "description": "Deal pre-rolled damage to a monster, resolving defenses and Undead Fortitude. Critical defaults to false unless explicitly reported; include damage_type for lethal Fortitude hits.",
            "parameters": {
                "type": "object",
                "properties": {
                    "monster_name": {"type": "string"},
                    "damage": {
                        "type": "integer", "minimum": 0,
                        "description": "Pre-defense damage amount, including critical dice if appropriate.",
                    },
                    "damage_type": {"type": "string", "description": "5e damage type, e.g. slashing, radiant, or poison."},
                    "critical": {"type": "boolean", "description": "True only if player explicitly reports a critical hit; omitted means false."},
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
            "description": "Record declared possessions; accept invented or homebrew items by name. Standard SRD mechanics are looked up when known.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "item": {"type": "string"},
                    "action": {"type": "string", "enum": ["add", "remove", "use"]},
                    "quantity": {"type": "integer", "minimum": 1, "description": "Items or charges; defaults to 1."},
                },
                "required": ["character_name", "item", "action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_to_node",
            "description": "Move to a connected scene only after resolving its current encounter. If players explicitly avoid, negotiate past, or flee an encounter, set bypass_encounter=true; never infer bypass from ordinary travel.",
            "parameters": {
                "type": "object",
                "properties": {"next_node_id": {"type": "string"}, "bypass_encounter": {"type": "boolean", "description": "Only true if the party explicitly avoids or disengages from the encounter."}},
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
            "name": "item_action",
            "description": "Accept player-declared item possession/use, automatically record missing items, use SRD mechanics when available, and otherwise return narrative adjudication. Only deduct ammunition when explicitly confirmed.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "item": {"type": "string"},
                    "item_id": {"type": "string"},
                    "operation": {"type": "string", "enum": ["inspect", "equip", "unequip", "attack", "use"]},
                    "target": {"type": "string"},
                    "confirmed_fired": {"type": "boolean"},
                    "consumed": {"type": "boolean", "description": "Player states that an improvised or unknown item was consumed."}
                },
                "required": ["character_name", "item", "operation"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "use_monster_ability",
            "description": "Use a declared special monster action on the active monster's turn. Handles recharge/limited uses, rolls monster damage, and reports any player saving throw required; does not roll for players or apply damage.",
            "parameters": {"type": "object", "properties": {
                "monster_name": {"type": "string"}, "ability_id": {"type": "string"},
            }, "required": ["monster_name", "ability_id"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "apply_monster_condition",
            "description": "Track a named monster condition unless the monster is immune. Does not automate condition duration/effects.",
            "parameters": {"type": "object", "properties": {
                "monster_name": {"type": "string"}, "condition": {"type": "string"},
            }, "required": ["monster_name", "condition"]},
        },
    },
    {
        "type": "function", "function": {
            "name": "combat_event", "description": "Resolve structured SRD combat events. Do not invent player rolls, distances, or triggers. Supported operations: condition, remove_condition, save, concentrate, concentration_save, action, reaction, multiattack, strike, death_save, damage_player.",
            "parameters": {"type": "object", "properties": {
                "operation": {"type": "string", "enum": ["condition", "remove_condition", "save", "concentrate", "concentration_save", "action", "reaction", "multiattack", "strike", "death_save", "damage_player", "spell"]},
                "actor": {"type": "string"}, "target": {"type": "string"}, "condition": {"type": "string"},
                "rounds": {"type": "integer"}, "expires_at": {"type": "string", "enum": ["start", "end"]},
                "source": {"type": "string"}, "save_ability": {"type": "string"}, "save_dc": {"type": "integer"},
                "save_timing": {"type": "string", "enum": ["start", "end"]}, "player_total": {"type": "integer"},
                "effect": {"type": "string"}, "duration_rounds": {"type": "integer"},
                "kind": {"type": "string", "enum": ["action", "bonus_action", "reaction"]},
                "reaction": {"type": "string"}, "trigger": {"type": "string"},
                "ability_id": {"type": "string"},
                "spell": {"type": "string"}, "targets": {"type": "array", "items": {"type": "string"}},
                "damage_dice": {"type": "string"}, "damage_type": {"type": "string"},
                "half_on_success": {"type": "boolean"}, "condition_on_failure": {"type": "string"},
                "concentration_rounds": {"type": "integer"}, "player_saves": {"type": "object", "additionalProperties": {"type": "integer"}},
                "advantage": {"type": "boolean"}, "disadvantage": {"type": "boolean"},
                "within_five_feet": {"type": "boolean"},
                "roll": {"type": "integer"}, "damage": {"type": "integer"}
            }, "required": ["operation", "actor"], "additionalProperties": False}
        }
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
    actor = find_unit(combat, args["actor"])
    target = find_unit(combat, args["target"]) if "target" in args else actor
    if operation == "condition":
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


def execute_tool(name: str, args: dict, state: GameState) -> str:
    if name == "catalog_action":
        original = state.party.model_copy(deep=True)
        try:
            return json.dumps(resolve_catalog_action(state, args))
        except (KeyError, ValueError, TypeError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})
    if name == "combat_event":
        # Validate all inputs against a temporary copy before changing the
        # persistent encounter; malformed tool calls must not corrupt a save.
        original = state.party.model_copy(deep=True)
        try:
            return json.dumps(_combat_event(args, state))
        except (KeyError, ValueError, TypeError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})
    # Build an initiative roster from party sheets and current-room monsters. Missing player initiative totals are silently rolled here, even though the DM prompt asks players to roll. Duplicate monster names get numeric suffixes.
    if name == "start_combat":
        if state.party.combat.active:
            return json.dumps({"error": "Combat is already active", "encounter_node_id": state.party.combat.encounter_node_id})
        if not state.active_node.monsters:
            return json.dumps({"error": "No monsters are listed in the current room; do not start an empty encounter", "current_node": state.party.current_node})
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
                    speed=char.speed,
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
        state.party.combat = CombatState(active=True, encounter_node_id=state.party.current_node, round_num=1, turn_index=0, order=combatants)
        state.save_party()
        first = combatants[0]
        # Do not perform a recharge check for a fresh encounter: all actions
        # are initially available. Start-of-turn regeneration can occur here.
        first_events = start_monster_turn(first) if not first.is_player else []
        first_events += turn_start(state.party.combat, first)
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
                "turn_events": first_events,
            }
        )

    # Advance the circular initiative pointer, skip combatants at zero HP, and increment the round when wrapping. A completely defeated roster produces no_living_combatants.
    if name == "next_turn":
        combat = state.party.combat
        if not combat.active or not combat.order:
            return json.dumps({"error": "Combat is not active"})

        ending = combat.order[combat.turn_index]
        end_events = turn_end(ending)
        if not ending.is_player:
            end_events += trigger_monster_effects(state, ending, "on_turn_end")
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
                turn_events = start_monster_turn(current) if not current.is_player else []
                turn_events = end_events + turn_start(combat, current) + turn_events
                if not current.is_player:
                    turn_events += trigger_monster_effects(state, current, "on_turn_start")
                if current.is_player and current.hp == 0:
                    turn_events.append({"type": "player_death_save_due", "character": current.name})
                state.save_party()
                return json.dumps(
                    {
                        "round": combat.round_num,
                        "active_combatant": current.model_dump(),
                        "turn_events": turn_events,
                    }
                )
        return json.dumps({"status": "no_living_combatants"})

    # Reset combat to its initial inactive state. The model is responsible for deciding when all foes are gone; this branch does not independently verify victory.
    if name == "end_combat":
        if not state.party.combat.active:
            return json.dumps({"error": "No active combat to end"})
        origin = state.party.combat.encounter_node_id or state.party.current_node
        if origin not in state.party.resolved_encounter_nodes:
            state.party.resolved_encounter_nodes.append(origin)
        state.party.combat = CombatState(active=False)
        state.save_party()
        return json.dumps({"status": "combat_ended"})

    # Player attack totals are authoritative declarations, but not automatic
    # hits. Compare the reported total to monster AC and apply reported damage
    # through the same defense/trigger pipeline as damage_monster. Do not
    # consume player abilities or reject homebrew weapons absent from the sheet.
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
                       if x.name.casefold() == str(args.get("character_name", "")).casefold()), None)
        target = next((x for x in state.party.combat.order
                       if not x.is_player and x.name.casefold() == str(args.get("monster_name", "")).casefold()), None)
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
            critical = args.get("critical", False)
            hit = critical or args_hit >= target.ac
            result = {"status": "resolved", "attacker": player.name, "monster": target.name,
                      "hit_total": args_hit, "target_ac": target.ac, "hit": hit,
                      "reported_damage": amount, "weapon": weapon or None,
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
                damage_result["concentration"] = concentration_after_damage(target, damage_result["effective_damage"])
                damage_result["triggered_abilities"] = trigger_monster_effects(
                    state, target, "on_zero_hp" if target.hp == 0 else "on_damage",
                    damage_type=damage_type, critical=critical,
                    damage=damage_result["effective_damage"])
                damage_result["remaining_hp"] = target.hp
                damage_result["defeated"] = target.hp == 0
            result["resolution"] = damage_result
            state.save_party()
            return json.dumps(result)
        except (ValueError, TypeError, KeyError) as exc:
            state.party = original
            return json.dumps({"error": str(exc)})

    # Route monster damage through the deterministic rules engine rather than
    # directly subtracting HP. A failed validation never modifies saved state.
    if name == "damage_monster":
        for unit in state.party.combat.order:
            if not unit.is_player and unit.name.casefold() == args["monster_name"].casefold():
                original = copy.deepcopy(state.party)
                try:
                    result = apply_monster_damage(
                        unit, args["damage"], args.get("damage_type"), args.get("critical", False)
                    )
                    if result["effective_damage"] > 0:
                        result["concentration"] = concentration_after_damage(unit, result["effective_damage"])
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

    # Limited-use and rechargeable monster actions are only legal on that
    # creature's turn. The outcome requests any needed player saving throw.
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

    # Apply signed damage/healing to a party character, clamp within 0..max_hp and mirror HP into the active combat copy to keep the HUD consistent.
    if name == "update_hp":
        for char in state.party.characters:
            if char.name.lower() == args["character_name"].lower():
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
                state.save_party()
                return json.dumps({"status": "ok", "character": char.name, "new_hp": char.hp,
                                   "concentration": concentration})
        return json.dumps({"error": "Character not found"})

    # All inventory entries are structured objects. Never silently rewrite
    # standard catalog properties into character sheets.
    if name == "modify_inventory":
        character = next((c for c in state.party.characters
                          if c.name.casefold() == str(args.get("character_name", "")).casefold()), None)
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
            state.save_party()
            return json.dumps({"status": "ok", **result})
        except (ValueError, TypeError) as exc:
            return json.dumps({"error": str(exc)})

    # Snapshot ensures a failure in a chained item effect never consumes
    # a potion or leaves a half-applied HP change behind.
    if name == "item_action":
        snapshot = state.party.model_copy(deep=True)
        try:
            return json.dumps({"status": "ok", **resolve_item_action(state, args)})
        except (ValueError, TypeError, KeyError) as exc:
            state.party = snapshot
            return json.dumps({"error": str(exc)})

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
            state.save_party()
            return json.dumps({"status": "ok", "new_node": state.active_node.model_dump()})
        return json.dumps({"error": f"Node {next_id} does not exist"})

    # Roll a monster attack against supplied AC, honoring natural 1 miss and natural 20 hit. Critical hits roll damage twice; the returned damage does not itself modify target HP.
    if name == "roll_monster_attack":
        d20 = random.randint(1, 20)
        total_hit = d20 + args["attack_bonus"]
        hit = d20 == 20 or (d20 != 1 and total_hit >= args["target_ac"])
        # SRD critical damage doubles the dice but adds any fixed modifier only once.
        dmg = roll_damage(args["damage_dice"], critical=(d20 == 20)) if hit else 0
        return json.dumps(
            {
                "attacker": args["attacker_name"],
                "natural_roll": d20,
                "total_attack": total_hit,
                "hit": hit,
                "critical": d20 == 20,
                "damage": dmg,
            }
        )

    return json.dumps({"error": "Unknown tool"})
