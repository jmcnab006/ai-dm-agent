"""Model tool JSON schemas, independent of execution engines."""

TOOL_DEFINITIONS = [
    {"type": "function", "function": {"name": "reaction_policy",
       "description": "Player predeclares reaction preference in saved character state, or lists/removes policies. This does not grant access to a spell or verify legality.",
       "parameters": {"type": "object", "properties": {
         "operation": {"type": "string", "enum": ["set", "remove", "list"]},
         "character_name": {"type": "string"}, "reaction": {"type": "string"},
         "trigger": {"type": "string", "enum": ["spell_declared", "incoming_attack_hit", "leaves_reach", "incoming_damage"]},
         "mode": {"type": "string", "enum": ["auto", "ask", "manual", "off"]},
         "minimum_spell_level": {"type": "integer", "minimum": 0, "maximum": 9},
         "prevent_hit": {"type": "boolean"}}, "required": ["operation", "character_name"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "reaction_window",
       "description": "BEFORE resolving a spell, confirmed hit or movement, evaluate predeclared reactions. Skips if no policy. Requires DM confirmation of legal trigger, range and visibility. Stores a resumable pause; NEVER execute the originating action until resolved.",
       "parameters": {"type": "object", "properties": {
         "trigger": {"type": "string", "enum": ["spell_declared", "incoming_attack_hit", "leaves_reach", "incoming_damage"]},
         "actor": {"type": "string"}, "target": {"type": "string"},
         "spell_level": {"type": "integer", "minimum": 0, "maximum": 9},
         "attack_total": {"type": "integer"}, "natural": {"type": "integer", "minimum": 1, "maximum": 20}, "confirmed": {"type": "boolean"},
         "action_context": {"type": "string"}}, "required": ["trigger", "actor", "confirmed"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "resolve_reaction_window",
       "description": "Pass, declare a chosen reaction, or finish after its saving throws/effects are resolved. Never invent player dice or assume Counterspell succeeds. The triggering action resumes only after a pass/confirmed continue; cancellation prevents it.",
       "parameters": {"type": "object", "properties": {
         "window_id": {"type": "string"}, "decision": {"type": "string", "enum": ["pass", "use", "finish"]},
         "character": {"type": "string"}, "reaction": {"type": "string"},
         "effect_outcome": {"type": "string", "enum": ["cancel", "continue"]}},
         "required": ["window_id", "decision"], "additionalProperties": False}}},
    {
        "type": "function",
        "function": {
            "name": "conjuration_action",
            "description": "Persist a spell-created SRD monster or noncreature zone/resource, direct a creature (player commands, DM decides monster actions), release or dismiss. Animate Dead and Create Undead use exact catalog monster stat blocks; Conjure spells mostly create zones, not creatures. Player/DM must confirm eligible bodies and placement. No spell slots or materials deducted.",
            "parameters": {
                "type": "object", "properties": {
                    "op": {"type": "string", "enum": ["summon", "create", "direct", "release", "dismiss"]},
                    "actor": {"type": "string"}, "spell": {"type": "string"},
                    "monster_id": {"type": "string", "description": "Exact monster catalog ID: skeleton, zombie or ghoul at base slots"},
                    "count": {"type": "integer", "minimum": 1, "maximum": 3},
                    "slot_level": {"type": "integer", "minimum": 1, "maximum": 9},
                    "confirmed": {"type": "boolean", "description": "True only after the DM/player confirms eligibility, components, casting time, and placement"},
                    "id": {"type": "string", "description": "Persisted conjuration ID for direct/release/dismiss"},
                    "command": {"type": "string"}, "description": {"type": "string"}
                }, "required": ["op", "actor"], "additionalProperties": False
            },
        },
    },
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
            "name": "resolve_effect_event",
            "description": "Acknowledge exactly one due, persisted effect event. For a player save supply their declared player_total. For variable recurring damage supply reported damage. Never infer rolls, target geometry, or damage. Dismiss only after DM confirmation that the effect did not apply.",
            "parameters": {"type": "object", "properties": {
                "event_id": {"type": "string"},
                "target": {"type": "string", "description": "Optional event target verification"},
                "player_total": {"type": "integer", "description": "Player-reported saving throw total"},
                "damage": {"type": "integer", "minimum": 0, "description": "Player/DM-reported per-trigger damage when the catalog did not set an amount"},
                "gate_confirmed": {"type": "boolean", "description": "DM confirms required condition (such as caster out of sight) for a repeated save"},
                "dismiss": {"type": "boolean", "description": "DM confirmed the due effect did not apply to this target"}
            }, "required": ["event_id"], "additionalProperties": False}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "resolve_pending_damage",
            "description": "Apply one persisted due damage event (e.g. Acid Arrow at target end turn) exactly once; the pending ID is emitted by turn advancement. Do not call before it is due.",
            "parameters": {"type": "object", "properties": {
                "target": {"type": "string"}, "event_id": {"type": "string"}
            }, "required": ["target", "event_id"], "additionalProperties": False}
        },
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
                    "area_location": {"type": "string", "description": "DM-confirmed in-scene location for a persistent terrain status"},
                    "areas": {"type": "array", "description": "DM-confirmed area membership, one list of combatant names per area. Overlapping members are damaged once.", "items": {"type": "array", "items": {"type": "string"}}},
                    "area_geometry": {"type": "array", "description": "Optional DM-maintained coordinate geometry instead of areas. All combatants must have known coordinates; each entry is a circle or axis-aligned square with center [x,y] and radius in feet. DM still confirms line of sight and reactions.", "items": {"type": "object", "properties": {"shape": {"type": "string", "enum": ["circle", "square"]}, "center": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "radius": {"type": "number", "minimum": 0}}, "required": ["shape", "center", "radius"], "additionalProperties": False}},
                    "area_damage": {"type": "object", "description": "Shared rolled damage per damage type (e.g. fire/bludgeoning)", "additionalProperties": {"type": "integer", "minimum": 0}},
                    "initial_target": {"type": "string", "description": "Ice Knife's direct attack target, included in areas[0]"},
                    "initial_damage": {"type": "integer", "minimum": 0},
                    "delayed_damage": {"type": "integer", "minimum": 0},
                    "damage_type": {"type": "string", "description": "Chosen Chromatic Orb damage type"},
                    "chain": {"type": "array", "description": "Ordered Chromatic Orb attacks. Supply original d8 faces for every hit.", "items": {"type": "object", "properties": {
                        "target": {"type": "string"}, "hit_total": {"type": "integer"}, "natural": {"type": "integer", "minimum": 1, "maximum": 20},
                        "dice_faces": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 8}},
                        "damage": {"type": "integer", "minimum": 0}}, "required": ["target", "hit_total"], "additionalProperties": False}},
                    "no_more_targets_confirmed": {"type": "boolean", "description": "DM has confirmed no legal next target for a possible orb leap"},
                    "projectiles": {"type": "array", "description": "Ordered per-projectile declarations; one record per ray/dart, including repeated targets. Confirm geometry/reactions first.",
                                    "items": {"type": "object", "properties": {
                                        "target": {"type": "string"},
                                        "hit_total": {"type": "integer", "description": "Player-reported attack total for this ray"},
                                        "natural": {"type": "integer", "minimum": 1, "maximum": 20},
                                        "damage": {"type": "integer", "minimum": 0},
                                        "blocked": {"type": "boolean", "description": "DM-confirmed reaction/defense blocks an automatic dart"}},
                                        "required": ["target"], "additionalProperties": False}},
                    "description": {"type": "string", "description": "Player-described effect for an unregistered ability/spell"},
                    "save_dc": {"type": "integer"},
                    "player_saves": {"type": "object", "additionalProperties": {"type": "integer"}},
                    "hit_total": {"type": "integer", "description": "Player-reported complete spell attack total, e.g. hit=10; compare against target AC"},
                    "natural": {"type": "integer", "minimum": 1, "maximum": 20, "description": "Optional actual d20 face for natural-1/20 rules"},
                    "damage": {"type": "integer", "minimum": 0, "description": "Optional player-reported damage total; never reroll this number"},
                    "slot_level": {"type": "integer", "minimum": 1, "maximum": 9, "description": "Player-declared slot level; never deducted; supported healing formulas scale automatically"},
                    "healing": {"type": "integer", "minimum": 0, "description": "Optional player-reported total healing for each affected target"},
                    "reactions_confirmed": {"type": "boolean", "description": "DM verified spellcasting reaction eligibility including sight/range; only required if predeclared policies match"},
                    "object_name": {"type": "string", "description": "DM-confirmed object or light position descriptor"},
                    "light_positions": {"type": "array", "description": "DM-confirmed light positions [x,y] in feet. Dancing Lights: four separate or one combined point; for movement preserve count.", "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "maxItems": 4},
                    "overlap_light_ids": {"type": "array", "items": {"type": "string"}, "description": "DM-confirmed opposing spell-light IDs overlapping Daylight or Darkness; only eligible spell levels can be dispelled"},
                    "light_action": {"type": "string", "enum": ["move", "end"], "description": "Move Dancing Lights, or end a caster-owned Light/Dancing Lights/Produce Flame/Daylight/Darkness source and recompute its environment/status (no recast)"},
                    "light_id": {"type": "string", "description": "Persisted world-light object ID to move"},
                    "flame_action": {"type": "string", "enum": ["hurl"], "description": "Hurl fire from an active Produce Flame as an action; the light remains"},
                    "item_name": {"type": "string", "description": "Existing owned weapon to enchant"},
                    "item_id": {"type": "string", "description": "Inventory instance ID if multiple matching weapons exist"},
                    "object_confirmed": {"type": "boolean", "description": "DM confirmed light placement or weapon eligibility"},
                    "effect_choice": {"type": "string", "description": "Player-selected skill or damage type for a typed spell modifier; required where the spell calls for a choice."},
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
            "name": "roll_summoned_attack",
            "description": "DM resolves an active, player-directed summoned undead's chosen SRD monster attack. Uses catalog attack stats only, checks target AC, rolls hit/damage, and spends its action. Apply damage separately after reactions. An undirected summon Dodges.",
            "parameters": {"type": "object", "properties": {
                "attack_id": {"type": "string", "description": "Exact ID from the summoned monster's catalog attacks"},
                "target": {"type": "string", "description": "Existing combatant's name"}
            }, "required": ["attack_id", "target"], "additionalProperties": False}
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
            "description": "Close the active turn, queue end-turn effects, and advance only when all effect events are acknowledged; supports retries.",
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
                    "hit_total": {"type": "integer", "description": "Player-reported attack total including sheet bonuses but excluding automatic active status modifiers"},
                    "damage": {"type": "integer", "minimum": 0},
                    "weapon": {"type": "string", "description": "Declared weapon; omit for equipped weapon fallback"},
                    "damage_type": {"type": "string", "description": "Explicit player-declared damage type; omit to use weapon catalog"},
                    "natural": {"type": "integer", "minimum": 1, "maximum": 20, "description": "Optional player-reported natural d20 face"},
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
    {"type": "function", "function": {
        "name": "modify_character",
        "description": "DM-authorized mutable character resources, never inventory. For full-party HP recovery use attribute=hp, operation=restore, targets=all. Report exact result; never narrate success after a tool error.",
        "parameters": {"type": "object", "properties": {
            "attribute": {"type": "string", "enum": ["hp", "temp_hp", "max_hp", "exhaustion"]},
            "operation": {"type": "string", "enum": ["set", "increase", "decrease", "restore"]},
            "targets": {"oneOf": [{"type": "string", "const": "all"}, {"type": "array", "minItems": 1, "items": {"type": "string"}}]},
            "value": {"type": "integer", "minimum": 0},
            "reason": {"type": "string"}},
            "required": ["attribute", "operation", "targets"], "additionalProperties": False}
    }},
    {"type": "function", "function": {
        "name": "take_rest",
        "description": "Complete a declared party short rest (1 hour) or long rest (8 hours), advance exploration time, expire timed spells, recover HP and tracked Hit Dice/features as appropriate. Short-rest healing requires player-declared Hit Dice and healing totals. Never assume a rest from ordinary dialogue.",
        "parameters": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["short", "long"]},
            "targets": {"oneOf": [{"type": "string", "const": "all"}, {"type": "array", "minItems": 1, "items": {"type": "string"}}]},
            "hit_dice": {"type": "array", "items": {"type": "object", "properties": {
                "character": {"type": "string"}, "die": {"type": "string", "enum": ["d4", "d6", "d8", "d10", "d12", "d20"]},
                "count": {"type": "integer", "minimum": 1}, "healing": {"type": "integer", "minimum": 0}},
                "required": ["character", "die", "count", "healing"], "additionalProperties": False}},
            "reason": {"type": "string"}},
            "required": ["kind"], "additionalProperties": False}
    }},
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
            "description": "Only physical items, never HP, hit points, exhaustion, spell slots, AC or Hit Dice; use modify_character for HP. PERSIST a character's inventory change when an item is picked up, gifted, looted, purchased, dropped, transferred or consumed. Use add/remove/use and actual quantities before narrating completion. For transfers call once for each character. Do not call for merely seeing an item. Player-declared homebrew items are accepted.",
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
    {"type": "function", "function": {
        "name": "advance_exploration",
        "description": "Advance saved in-game time for searching (10 minutes), movement/travel (1 minute default), investigating, or time-consuming interactions. Dialogue is free. Use explicit seconds when the DM establishes a different duration. Expires timed exploration spell effects.",
        "parameters": {"type": "object", "properties": {
            "activity": {"type": "string", "enum": ["search", "investigate", "travel", "move", "interact", "dialogue"]},
            "seconds": {"type": "integer", "minimum": 0, "maximum": 86400}},
            "required": ["activity"], "additionalProperties": False}
    }},
    {
        "type": "function",
        "function": {
            "name": "move_to_node",
            "description": "Move to a connected scene only after resolving its current encounter. If players explicitly avoid, negotiate past, or flee an encounter, set bypass_encounter=true; never infer bypass from ordinary travel.",
            "parameters": {
                "type": "object",
                "properties": {"next_node_id": {"type": "string"}, "bypass_encounter": {"type": "boolean", "description": "Only true if the party explicitly avoids or disengages from the encounter."}, "travel_seconds": {"type": "integer", "minimum": 1, "maximum": 86400, "description": "Declared travel duration; defaults to 60 seconds per scene transition."}},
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
                    "operation": {"type": "string", "enum": ["inspect", "equip", "unequip", "attack", "use", "light", "extinguish", "end_modifier"]},
                    "target": {"type": "string"},
                    "confirmed_fired": {"type": "boolean"},
                    "consumed": {"type": "boolean", "description": "Player states that an improvised or unknown item was consumed."},
                    "object_confirmed": {"type": "boolean", "description": "DM confirms torch ignition or extinguishing"},
                    "effect_id": {"type": "string", "description": "Exact equipment modifier instance to end"}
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
            "name": "combat_event", "description": "Resolve structured SRD combat events. Supply damage_type for damage_player so typed defenses and DM-rolled Resistance d4 can apply. Do not invent player rolls, distances, or triggers. Supported operations also include phase (active_turn/end_turn) and move (distance in feet); reactions can interrupt turns.",
            "parameters": {"type": "object", "properties": {
                "operation": {"type": "string", "enum": ["phase", "move", "set_position", "condition", "remove_condition", "save", "concentrate", "concentration_save", "action", "reaction", "multiattack", "strike", "death_save", "damage_player", "spell", "escape_status", "direct_status", "status_movement_complete"]},
                "actor": {"type": "string"}, "target": {"type": "string"}, "phase": {"type": "string", "enum": ["active_turn", "end_turn"]}, "distance": {"type": "integer", "minimum": 1},
                "x": {"type": "number"}, "y": {"type": "number"}, "confirmed": {"type": "boolean", "description": "DM confirms coordinate placement"},
                "difficult_terrain_feet": {"type": "integer", "minimum": 0, "description": "DM-confirmed feet through difficult terrain; each costs one additional foot"}, "condition": {"type": "string"},
                "rounds": {"type": "integer"}, "expires_at": {"type": "string", "enum": ["start", "end"]},
                "source": {"type": "string"}, "save_ability": {"type": "string"}, "save_dc": {"type": "integer"},
                "save_timing": {"type": "string", "enum": ["start", "end"]}, "player_total": {"type": "integer"},
                "effect_id": {"type": "string"}, "direction": {"type": "string", "enum": ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]}, "check_bonus": {"type": "integer"},
                "effect": {"type": "string"}, "duration_rounds": {"type": "integer"},
                "kind": {"type": "string", "enum": ["action", "bonus_action", "reaction"]},
                "declared_action": {"type": "string", "description": "Explicit action such as Dash or Melee Attack when a status restricts action choices"},
                "no_safe_route": {"type": "boolean", "description": "DM-confirmed exception when no safe route exists for forced movement"},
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

# Describe each registered action using its existing schema.
_action_names = ("catalog_action", "modify_character", "take_rest", "item_action")
TOOL_DEFINITIONS.append({"type": "function", "function": {
    "name": "resolve_action", "description": "Resolve a declared mechanical action through the shared action engine.  Never invent player rolls or choices.",
    "parameters": {"type": "object", "properties": {
        "action": {"type": "string", "enum": list(_action_names)},
        "inputs": {"anyOf": [entry["function"]["parameters"] for entry in TOOL_DEFINITIONS if entry["function"]["name"] in _action_names], "description": "Arguments matching the selected action contract."}},
        "required": ["action", "inputs"], "additionalProperties": False}}})

# Only consolidated lifecycle tools are exposed to the model.
_resolution_names = ("submit_check", "submit_dm_adjudication", "resolve_pending_damage", "resolve_reaction_window", "resolve_effect_event")
TOOL_DEFINITIONS.append({"type": "function", "function": {
    "name": "submit_resolution", "description": "Resume a pending action by action_id with only requested inputs, or resolve a mechanical continuation using operation. Never invent player input.",
    "parameters": {"type": "object", "properties": {
        "action_id": {"type": "string"}, "operation": {"type": "string", "enum": list(_resolution_names)},
        "inputs": {"type": "object", "description": "Requested choice fields or continuation arguments. " + str({e["function"]["name"]: e["function"]["parameters"] for e in TOOL_DEFINITIONS if e["function"]["name"] in _resolution_names})}},
        "required": ["inputs"], "additionalProperties": False}}})
TOOL_DEFINITIONS[:] = [e for e in TOOL_DEFINITIONS if e["function"]["name"] not in (*_action_names, *_resolution_names)]
