"""Model tool JSON schemas, independent of execution engines."""

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "request_check",
            "description": "Ask a player for one SRD D20 test. Persists an awaiting-roll request; do not invent their roll or a DC. Use only when a test and DC are established, otherwise ask for GM adjudication. For skill checks, select ability and skill separately.",
            "parameters": {"type": "object", "properties": {
                "actor": {"type": "string"},
                "kind": {"type": "string", "enum": ["ability_check", "saving_throw", "attack_roll"]},
                "ability": {"type": "string", "enum": ["str", "dex", "con", "int", "wis", "cha"]},
                "skill": {"type": "string"}, "dc": {"type": "integer"},
                "target": {"type": "string"}, "description": {"type": "string"},
                "modifier": {"type": "integer"}, "advantage": {"type": "boolean"},
                "disadvantage": {"type": "boolean"}, "expertise": {"type": "boolean"},
                "proficient": {"type": "boolean"}
            }, "required": ["actor", "kind", "ability", "dc"], "additionalProperties": False}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "submit_check",
            "description": "Resolve the persisted player D20 request from the player's reported total. Never roll or invent a player total. Natural d20 value is optional, but needed for attack auto-hit/miss.",
            "parameters": {"type": "object", "properties": {
                "total": {"type": "integer"}, "natural": {"type": "integer", "minimum": 1, "maximum": 20},
                "resolution_id": {"type": "string"}
            }, "required": ["total"], "additionalProperties": False}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "submit_dm_adjudication",
            "description": "Complete ONE persisted spell DM-adjudication request with a short scene-grounded narrative ruling. No arbitrary state changes, new treasures, or unverified discoveries. Use the exact request_id from catalog_action. If facts are unavailable, choose uncertain and ask the GM.",
            "parameters": {"type": "object", "properties": {
                "request_id": {"type": "string"},
                "outcome": {"type": "string", "enum": ["no_effect", "partial", "success", "uncertain"]},
                "summary": {"type": "string", "description": "Concise factual result supported by established adventure state, or uncertainty"}
            }, "required": ["request_id", "outcome", "summary"], "additionalProperties": False}
        }
    },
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
                    "hit_total": {"type": "integer", "description": "Player-reported complete spell attack total, e.g. hit=10; compare against target AC"},
                    "natural": {"type": "integer", "minimum": 1, "maximum": 20, "description": "Optional actual d20 face for natural-1/20 rules"},
                    "damage": {"type": "integer", "minimum": 0, "description": "Optional player-reported damage total; never reroll this number"},
                    "slot_level": {"type": "integer", "minimum": 1, "maximum": 9, "description": "Player-declared slot level; never deducted; supported healing formulas scale automatically"},
                    "healing": {"type": "integer", "minimum": 0, "description": "Optional player-reported total healing for each affected target"},
                    "components_confirmed": {"type": "boolean", "description": "Player confirmed required components, including costly/consumed items; do not invent confirmation"},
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
            "name": "modify_ac",
            "description": "Set or adjust character AC for spells and DM adjudication. Supply exactly one of ac (absolute) or delta (signed). Equipment with JSON catalog ac_bonus is updated automatically by item_action; never double-apply it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "character_name": {"type": "string"},
                    "ac": {"type": "integer", "minimum": 0, "maximum": 100},
                    "delta": {"type": "integer", "minimum": -100, "maximum": 100},
                },
                "required": ["character_name"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modify_inventory",
            "description": "PERSIST a character's inventory change when an item is picked up, gifted, looted, purchased, dropped, transferred or consumed. Use add/remove/use and actual quantities before narrating completion. For transfers call once for each character. Do not call for merely seeing an item. Player-declared homebrew items are accepted.",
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
