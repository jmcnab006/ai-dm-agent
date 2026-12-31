"""Safe, atomic entrypoint for data-defined SRD spells and monster abilities.

The DM supplies declared targets, verified player save totals and targeting
adjudication. Only approved effect-handler operations are executable; entries
marked 'manual' fail explicitly. This is a rules executor, not a spatial engine.
"""
from __future__ import annotations

from typing import Any
from combat_engine import roll_damage
from combat_events import find_unit, spend_budget
from effect_handlers import EffectContext, execute_effects, validate_effects
from rules_catalog import load_entry, resolve_spell_id
from state_manager import GameState


def _clear_spell_reaction(state, args):
    import hashlib, json
    keys = {hashlib.sha256(json.dumps([phase, args], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            for phase in ("spell_declared", "incoming_attack_hit")}
    combat = state.party.combat
    before = len(combat.reaction_clearances)
    combat.reaction_clearances = [c for c in combat.reaction_clearances if c["key"] not in keys]
    return len(combat.reaction_clearances) != before

def _spell_preflight(state, entry, args, *, trigger="spell_declared", target=None, attack_total=None, natural=None):
    """One deterministic spell-declaration window; resume needs the same payload.

    No extra model request when there is no matching reaction policy. Never
    replay an arbitrary suspended tool call automatically.
    """
    import hashlib
    import json
    from engines.combat.reactions import open_reaction_window
    combat = state.party.combat
    if not combat.active:
        return None
    if combat.pending_reaction:
        return {"status": "awaiting_reaction", "window": combat.pending_reaction}
    key = hashlib.sha256(json.dumps([trigger, args], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    for clearance in list(combat.reaction_clearances):
        if clearance["key"] == key:
            if clearance["result"] == "cancel":
                combat.reaction_clearances.remove(clearance)
                state.save_party()
                return {"status": "countered", "id": entry["id"], "actor": args["actor"]}
            return None
    result = open_reaction_window(
        state, trigger=trigger, actor=args["actor"], target=target, attack_total=attack_total, natural=natural,
        spell_level=entry["level"], confirmed=args.get("reactions_confirmed", False),
        action_context=f"{args['actor']} casts {entry['name']} [{trigger}]", action_key=key)
    if result["status"] in {"no_reaction", "auto_reaction"}:
        return None
    return result

def _resolve_exploration_effects(state, entry, caster, args, casting):
    """Apply safe player-targeted effects against the persistent character sheet."""
    from uuid import uuid4
    from engines.rules.casting import healing_total, caster_modifier
    from state_manager import Combatant
    effects = entry["effects"]
    allowed = {"restore_hp", "grant_temp_hp", "start_persistent_effect", "remove_condition", "stabilize"}
    if any(e["op"] not in allowed for e in effects):
        return {"status": "narrative_adjudication", "id": entry["id"],
                "reason": "Effect needs combat resolution or a DM-managed world target.", "casting": casting}
    names = args.get("targets")
    if not isinstance(names, list) or not names or len(names) > 30 or len({n.casefold() for n in names if isinstance(n, str)}) != len(names):
        raise ValueError("Unique player-character targets are required")
    characters = []
    for name in names:
        if not isinstance(name, str):
            raise ValueError("Invalid target name")
        matching = [c for c in state.party.characters if c.matches_name(name)]
        if len(matching) != 1:
            raise ValueError("Out-of-combat mechanical effects require named player characters")
        characters.append(matching[0])
    if entry.get("mechanics", {}).get("self_only") and (len(characters) != 1 or characters[0] is not caster):
        raise ValueError("Self-only spell requires the caster")
    slots = args.get("slot_level") or entry["level"]
    spec = entry.get("mechanics", {}).get("healing")
    if spec and len(characters) > spec.get("max_targets", 1):
        raise ValueError("Too many healing targets")
    reported = args.get("healing")
    if reported is not None and (type(reported) is not int or reported < 0 or not spec):
        raise ValueError("Invalid declared healing")
    healing = None
    if spec:
        mod = caster_modifier(caster)
        if reported is None and mod is None:
            return {"status": "pending_healing", "id": entry["id"], "casting": casting,
                    "reason": "Report healing or provide spellcasting ability scores"}
        healing, _ = healing_total(spec, level=entry["level"], slot_level=slots, modifier=mod, declared=reported)
    if entry.get("mechanics", {}).get("max_targets") is not None:
        max_count = entry["mechanics"]["max_targets"] + max(0, slots - entry["level"]) * entry["mechanics"].get("extra_targets_per_slot", 0)
        if len(characters) > max_count:
            raise ValueError("Too many targets for declared slot level")
    _validate_effect_choices(effects, args)
    # Preserve instance links for targets in a single concentration casting.
    group = uuid4().hex
    units = {}
    for sheet in [caster, *characters]:
        if sheet.name not in units:
            units[sheet.name] = Combatant(name=sheet.name, initiative=0, is_player=True,
                hp=sheet.hp, max_hp=sheet.max_hp, ac=sheet.ac, speed=sheet.speed,
                conditions=sheet.conditions.copy(), effect_state=__import__('copy').deepcopy(sheet.effect_state),
                concentration=sheet.concentration.copy() if sheet.concentration else None)
    outcomes = []
    for sheet in characters:
        unit = units[sheet.name]
        values = {"concentration_group_id": group, "effect_choice": args.get("effect_choice")}
        if healing is not None:
            values["healing"] = healing
        ctx = EffectContext(state=state, actor=units[caster.name], target=unit, values=values)
        execute_effects(ctx, effects)
        outcomes.append({"target": sheet.name, "events": ctx.events, "remaining_hp": unit.hp})
    for sheet in state.party.characters:
        unit = units.get(sheet.name)
        if unit:
            sheet.hp, sheet.ac, sheet.speed = unit.hp, unit.ac, unit.speed
            sheet.conditions = unit.conditions.copy()
            sheet.effect_state = unit.effect_state.copy()
            sheet.concentration = unit.concentration.copy() if unit.concentration else None
    if entry.get("concentration"):
        caster.pending_concentration_dc = None
    # Expire previous concentration immediately across all beneficiaries.
    from engines.combat.persistent_effects import expire_character_concentration
    expire_character_concentration(state.party)
    from engines.rules.object_effects import synchronize_concentration
    synchronize_concentration(state.party)
    state.save_party()
    return {"status": "resolved", "kind": "spell", "id": entry["id"],
            "actor": caster.name, "targets": outcomes, "casting": casting,
            "exploration_seconds": state.party.exploration_seconds}

def _validate_effect_choices(effects, args):
    """Validate typed player choices before state changes; never infer a choice."""
    for effect in effects:
        if effect.get("op") == "apply_damage" and effect.get("damage_type_choice"):
            if args.get("damage_type") not in effect["damage_type_choice"]:
                raise ValueError("Select an allowed damage_type for this spell")
        if effect.get("op") == "start_persistent_effect" and effect.get("choice_kind"):
            value = args.get("effect_choice")
            kind = effect["choice_kind"]
            if kind in {"resistance", "damage_type_reduction"} and value not in effect.get("choices", []):
                raise ValueError("Select an allowed damage type using effect_choice")
            if kind == "condition" and value not in effect.get("choices", []):
                raise ValueError("Choose an allowed condition via effect_choice")
            if kind == "skill":
                from engines.rules.resolution import SKILLS
                if not isinstance(value, str) or value.strip().casefold().replace("_", " ") not in SKILLS:
                    raise ValueError("Select a recognized skill using effect_choice")
        for field in ("on_success", "on_failure", "effects"):
            _validate_effect_choices(effect.get(field, []), args)


def resolve_catalog_action(state: GameState, args: dict[str, Any]) -> dict[str, Any]:
    """Execute one approved catalog entry, returning individual target events.

    All inputs are validated before spending any action. The tool dispatcher
    snapshots and rolls back the whole party state on all raised errors.
    """
    combat = state.party.combat
    kind = args.get("kind", "spell")
    if kind not in {"spell", "ability"}:
        raise ValueError("kind must be 'spell' or 'ability'")
    key = str(args.get("id", "")).strip()
    actor_name = str(args.get("actor", "")).strip()
    if not actor_name or not key:
        raise ValueError("An actor and declared spell/ability ID are required")
    # Player declarations need not be represented in character data or catalog.
    # Unknown NPC abilities are NOT granted by the narrative fallback.
    player_sheet = next((c for c in state.party.characters
                         if c.matches_name(actor_name)), None)
    if kind == "spell":
        key = resolve_spell_id(key) or key
    try:
        entry = load_entry("spells" if kind == "spell" else "abilities", key)
    except ValueError as exc:
        if "Unknown " not in str(exc) and "Invalid catalog kind or ID" not in str(exc):
            raise
        if player_sheet is None:
            raise ValueError("An unknown NPC ability requires an explicit adventure definition")
        return {"status": "narrative_adjudication", "kind": kind, "id": key,
                "actor": actor_name, "targets": args.get("targets", []),
                "description": args.get("description", ""),
                "reason": "No executable SRD catalog definition; trust player declaration."}
    if kind == "spell" and args.get("light_action") == "end":
        from engines.rules.object_effects import end_light_source
        if player_sheet is None:
            raise ValueError("Only the spellcaster can end their light effect")
        if entry["id"] not in {"light", "dancing_lights", "produce_flame", "daylight", "darkness"}:
            raise ValueError("This spell does not create a tracked light effect")
        return end_light_source(state, caster=player_sheet.name,
                                name=entry["name"], light_id=args.get("light_id"))
    if kind == "spell" and args.get("light_action") is not None:
        from engines.rules.object_effects import change_light
        from engines.rules.action_resolution import preflight_action
        if entry["id"] != "dancing_lights" or args["light_action"] != "move":
            raise ValueError("This spell does not support a movable light action")
        if player_sheet is None:
            raise ValueError("Light controller must be a party member")
        if combat.active:
            actor_unit = find_unit(combat, actor_name)
            preflight_action(actor_unit, "bonus_action")
        # Validate and commit the world mutation before marking a budget spent.
        result = change_light(state, caster=player_sheet.name, light_id=args.get("light_id", ""),
            operation="move", positions=args.get("light_positions"), confirmed=args.get("object_confirmed") is True)
        if combat.active:
            spend_budget(combat, actor_unit, "bonus_action")
            state.save_party()
        return result
    if kind == "spell" and entry["id"] == "produce_flame" and args.get("flame_action") == "hurl":
        from engines.rules.object_effects import game_seconds
        from engines.rules.action_resolution import resolve_attack, preflight_action
        if player_sheet is None or not combat.active or not combat.order:
            return {"status": "narrative_adjudication", "reason": "Throwing flame requires a combat target"}
        if args.get("targets_confirmed") is not True:
            return {"status": "pending_targeting", "reason": "DM confirms creature or object within 60 feet"}
        lights = [l for l in state.party.world_lights if l.caster == player_sheet.name
                  and l.name == "Produce Flame" and
                  (l.expires_at_seconds is None or l.expires_at_seconds > game_seconds(state.party))]
        if len(lights) != 1:
            raise ValueError("No active Produce Flame to throw")
        targets = args.get("targets")
        if not isinstance(targets, list) or len(targets) != 1:
            raise ValueError("Exactly one target is required")
        unit = find_unit(combat, targets[0])
        attacker = find_unit(combat, player_sheet.name)
        preflight_action(attacker, "action")
        attack_total = args.get("hit_total")
        if type(attack_total) is not int:
            return {"status": "pending_attack", "target": unit.name}
        hit = resolve_attack(attacker, unit.ac, attack_total, natural=args.get("natural"))
        if hit["hit"] and type(args.get("damage")) is not int:
            return {"status": "pending_damage", "reason": "Player supplies total fire damage (including cantrip scaling)"}
        if hit["hit"] and args["damage"] < 0:
            raise ValueError("Damage cannot be negative")
        # A hit may trigger Shield and other predeclared reactions.
        paused = _spell_preflight(state, entry, args, trigger="incoming_attack_hit",
                                   target=unit.name, attack_total=hit["total"], natural=args.get("natural")) if hit["hit"] and unit.is_player else None
        if paused is not None:
            return paused
        if hit["hit"]:
            hit["hit"] = hit["total"] >= unit.ac if args.get("natural") != 20 else True
        spend_budget(combat, attacker, "action")
        events = []
        if hit["hit"]:
            ctx = EffectContext(state=state, actor=attacker, target=unit, values={"damage": args["damage"]})
            execute_effects(ctx, [{"op": "apply_damage", "damage_type": "fire"}])
            events = ctx.events
        if unit.is_player:
            sheet = next((c for c in state.party.characters if c.matches_name(unit.name)), None)
            if sheet:
                sheet.hp = unit.hp
        _clear_spell_reaction(state, args)
        state.save_party()
        return {"status": "resolved", "spell": entry["id"], "hit": hit["hit"], "attack": hit,
                "events": events, "light_id": lights[0].id, "flame_remains": True}
    if kind == "spell" and entry["resolution"] == "manual":
        return {"status": "narrative_adjudication", "kind": kind, "id": key,
                "actor": actor_name, "targets": args.get("targets", []),
                "description": args.get("description", entry.get("notes", "")),
                "reason": "Catalog spell requires narrative adjudication.",
                "casting": __import__("engines.rules.casting", fromlist=["casting_requirements"]).casting_requirements(
                    entry, player_sheet, slot_level=args.get("slot_level"),
                    components_confirmed=args.get("components_confirmed", False))}
    if kind == "spell" and len(entry.get("effects", [])) == 1 and entry["effects"][0]["op"] in {"create_light_source", "modify_equipment"}:
        from engines.rules.object_effects import light_source, equipment_modifier
        from engines.rules.casting import casting_requirements
        spec = entry["effects"][0]
        validate_effects([spec])
        if player_sheet is None:
            raise ValueError("Object-bound spell requires a player-character caster")
        if args.get("object_confirmed") is not True:
            raise ValueError("DM must confirm target and spell prerequisites")
        if combat.active:
            paused = _spell_preflight(state, entry, args)
            if paused is not None:
                return paused
            from engines.rules.action_resolution import preflight_action
            actor_unit = find_unit(combat, actor_name)
            preflight_action(actor_unit, "bonus_action" if entry["casting_time"] == "Bonus Action" else "action")
        if spec["op"] == "create_light_source":
            result = light_source(state, caster=player_sheet.name, name=spec["name"],
                object_name=args.get("object_name", ""), bright_ft=spec["bright_ft"],
                dim_ft=spec["dim_ft"], duration_seconds=spec["duration_seconds"],
                concentration=spec.get("concentration", False), confirmed=True,
                kind=spec.get("kind", "light"), spell_level=entry["level"],
                positions=args.get("light_positions"), max_lights=spec.get("max_lights", 1),
                max_move_ft=spec.get("max_move_ft", 0), mobile=spec.get("mobile", False),
                overlap_ids=args.get("overlap_light_ids"))
        else:
            slot = args.get("slot_level", entry["level"])
            if type(slot) is not int or not max(1, entry["level"]) <= slot <= 9:
                if entry["level"] != 0 or slot != 0:
                    raise ValueError("Invalid slot level")
            # The SRD's upcast bonus is data-controlled, not an invented rule.
            bonus = spec.get("attack_bonus", 0)
            if spec["name"] == "Magic Weapon":
                bonus = 1 if slot == 2 else 2 if slot <= 5 else 3
            override = spec.get("damage_die_override")
            if spec["name"] == "Shillelagh":
                override = "d8" if player_sheet.level < 5 else "d10" if player_sheet.level < 11 else "d12" if player_sheet.level < 17 else "2d6"
            result = equipment_modifier(state, caster=player_sheet.name, owner=player_sheet.name,
                item_name=args.get("item_name", ""), item_id=args.get("item_id"),
                source=spec["name"], duration_seconds=spec["duration_seconds"],
                attack_bonus=bonus, damage_bonus=bonus if spec["name"] == "Magic Weapon" else spec.get("damage_bonus", 0),
                extra_damage_dice=spec.get("extra_damage_dice"),
                damage_die_override=override, ability_override=spec.get("ability_override"),
                magic=spec.get("magic", False), ends_if_unequipped=spec.get("ends_if_unequipped", False), confirmed=True)
        _clear_spell_reaction(state, args)
        state.save_party()
        return {**result, "spell": entry["id"], "casting": casting_requirements(entry, player_sheet,
                  slot_level=args.get("slot_level"), components_confirmed=args.get("components_confirmed", False))}
    # A single DM-adjudication effect is intentionally side-effect free. It
    # works in exploration as well as combat; the normal orchestrator loop
    # receives the pending request and asks the model for a bounded decision.
    effects = entry.get("effects", [])
    if kind == "spell" and any(e.get("op") == "dm_adjudication" for e in effects):
        from engines.rules.adjudication import queue_adjudication
        if len(effects) != 1 or effects[0]["op"] != "dm_adjudication":
            raise ValueError("Mixed DM and mechanical effects are not yet supported atomically")
        validate_effects(effects)
        if player_sheet is None and not any(u.name.casefold() == actor_name.casefold()
                                        for u in combat.order):
            raise ValueError("Unknown spellcaster")
        targets = args.get("targets", [])
        if not isinstance(targets, list) or len(targets) > 1 or any(
            not isinstance(t, str) or len(t) > 160 for t in targets):
            raise ValueError("DM-adjudicated spell accepts at most one descriptive target")
        return queue_adjudication(state, entry, actor_name, targets[0] if targets else "", effects[0])
    if kind == "ability" and entry["trigger"] != "on_action" and player_sheet is not None:
        return {"status": "narrative_adjudication", "kind": kind, "id": key,
                "actor": actor_name, "description": args.get("description", ""),
                "reason": "This catalog ability uses a passive trigger; honor the player's described action."}
    if not combat.active or not combat.order:
        if kind == "spell" and player_sheet is not None:
            from engines.rules.casting import casting_requirements
            slot = args.get("slot_level")
            if slot is not None and (type(slot) is not int or not max(1, entry["level"]) <= slot <= 9):
                raise ValueError("Invalid slot level")
            if slot and slot > entry["level"] and entry.get("mechanics", {}).get("executable_base_level_only"):
                return {"status": "narrative_adjudication", "id": key, "reason": "Unsupported upcast"}
            return _resolve_exploration_effects(state, entry, player_sheet, args,
                casting_requirements(entry, player_sheet, slot_level=slot,
                    components_confirmed=args.get("components_confirmed", False)))
        return {"status": "narrative_adjudication", "kind": kind, "id": key,
                "actor": actor_name, "targets": args.get("targets", []),
                "reason": "No combat encounter; this effect needs DM adjudication."}
    actor = find_unit(combat, actor_name)
    # NPC actions still follow their configured abilities and turn budgets.
    if not actor.is_player:
        if kind == "ability" and not any(a.id == key for a in actor.abilities):
            raise ValueError("Monster does not possess this catalog ability")
        if actor is not combat.order[combat.turn_index]:
            raise ValueError("It must be the monster's turn")
        if actor.hp <= 0 or actor.action_used:
            raise ValueError("Monster cannot take this action")
    # Base-level-only graphs must not silently understate an upcast spell.
    # A future slot-scaling engine can replace this guard with data-defined rules.
    slot_level = args.get("slot_level")
    if kind == "spell" and slot_level is not None:
        if type(slot_level) is not int or not max(1, entry["level"]) <= slot_level <= 9:
            raise ValueError("slot_level must be a valid spell slot level")
        if slot_level > entry["level"] and entry.get("mechanics", {}).get("executable_base_level_only"):
            return {"status": "narrative_adjudication", "kind": kind, "id": key,
                    "actor": actor_name, "targets": args.get("targets", []),
                    "reason": "Higher-level spell slot scaling is not executable for this spell."}
    from engines.rules.casting import caster_modifier, casting_requirements, healing_total
    casting = casting_requirements(entry, player_sheet, slot_level=slot_level,
                                   components_confirmed=args.get("components_confirmed", False)) if kind == "spell" else None
    if kind == "spell":
        paused = _spell_preflight(state, entry, args)
        if paused is not None:
            return paused
        # Slow's gesture failure is DM-rolled for either side. This is after
        # reaction preflight, so a suspended action cannot consume its failure
        # roll until it actually resumes. Player spell slots remain honor-based.
        from engines.rules.status_effects import has_restriction
        if (has_restriction(actor, "somatic_failure_25")
                and entry.get("component_details", {}).get("somatic")):
            import random
            die = random.randint(1, 4)
            if die == 1:
                spend_budget(combat, actor, "action")
                _clear_spell_reaction(state, args)
                state.save_party()
                return {"status": "spell_failed", "id": key,
                        "reason": "Slow: somatic component failure", "d4_roll": die,
                        "spell_effects_applied": False,
                        "note": "DM rolled 1d4; result 1 means the spell fails. Spell-slot use remains player-declared."}
    if kind == "spell":
        from engines.rules.action_resolution import preflight_action
        preflight_action(actor)
    if kind == "spell" and len(effects) == 1 and effects[0].get("op") == "projectile_sequence":
        from engines.rules.projectiles import resolve_projectiles
        result = resolve_projectiles(state, entry, actor, player_sheet, args, casting)
        if result.get("status") not in {"pending_attack", "narrative_adjudication"}:
            if _clear_spell_reaction(state, args):
                state.save_party()
        return result
    if kind == "spell" and len(effects) == 1 and effects[0].get("op") in {"area_sequence", "chain_attack", "delayed_attack"}:
        validate_effects(effects)
        from engines.rules.area_and_chain import resolve_area, resolve_chain, resolve_delayed_attack
        result = {"area_sequence": resolve_area, "chain_attack": resolve_chain,
                  "delayed_attack": resolve_delayed_attack}[effects[0]["op"]](state, entry, actor, args, casting)
        if result.get("status") not in {"pending_attack", "narrative_adjudication"}:
            if _clear_spell_reaction(state, args):
                state.save_party()
        return result
    if any(name in args for name in ("areas", "area_damage", "chain", "initial_target", "initial_damage", "delayed_damage")):
        raise ValueError("Spell does not support an area, chain, or delayed attack plan")
    if "projectiles" in args:
        raise ValueError("This catalog entry does not support projectiles")
    if kind == "spell" and any(e.get("op") == "create_status_area" for e in effects):
        if not isinstance(args.get("area_location"), str) or not args["area_location"].strip():
            raise ValueError("DM must confirm the area_location")
    if kind == "spell" and entry.get("mechanics", {}).get("dm_confirmed_area"):
        if args.get("targets_confirmed") is not True:
            return {"status": "target_confirmation_required", "id": entry["id"],
                    "reason": "DM must confirm every affected creature and area geometry before resolving"}
    target_names = args.get("targets")
    if args.get("area_geometry") is not None:
        if kind != "spell" or not entry.get("mechanics", {}).get("dm_confirmed_area"):
            raise ValueError("This catalog entry does not have supported area targeting")
        if target_names is not None:
            raise ValueError("Use either explicit targets or positioned area_geometry")
        from engines.rules.area_targeting import positioned_area_membership
        geometry = args["area_geometry"]
        if not isinstance(geometry, list) or len(geometry) != 1:
            raise ValueError("This spell expects exactly one positioned area")
        shape = geometry[0]
        if not isinstance(shape, dict) or set(shape) != {"shape", "center", "radius"}:
            raise ValueError("Area geometry requires shape, center and radius")
        target_names = positioned_area_membership(combat,
            center=shape["center"], radius=shape["radius"], shape=shape["shape"])
        if entry.get("mechanics", {}).get("exclude_caster_from_targets"):
            target_names = [name for name in target_names if name.casefold() != actor.name.casefold()]
    if not isinstance(target_names, list) or not 1 <= len(target_names) <= 30 or not all(isinstance(t, str) for t in target_names):
        raise ValueError("Supply 1-30 target names")
    if len({t.casefold() for t in target_names}) != len(target_names):
        raise ValueError("Duplicate targets")
    targets = [find_unit(combat, t) for t in target_names]
    if kind == "spell" and entry.get("mechanics", {}).get("exclude_caster_from_targets"):
        if any(t.name.casefold() == actor.name.casefold() for t in targets):
            raise ValueError("This area spell excludes its caster")
    valid_types = entry.get("mechanics", {}).get("target_creature_types") if kind == "spell" else None
    if valid_types:
        for target in targets:
            if not target.creature_type or target.creature_type.casefold() not in valid_types:
                raise ValueError(f"{entry['name']} requires a confirmed eligible creature type")
    if kind == "spell" and "max_targets" in entry.get("mechanics", {}):
        max_count = entry["mechanics"]["max_targets"] + max(0, (slot_level or entry["level"]) - entry["level"]) * entry["mechanics"].get("extra_targets_per_slot", 0)
        if len(targets) > max_count:
            raise ValueError("Too many targets for declared spell level")
    # Self-range spells must never grant their benefits to arbitrary targets.
    if kind == "spell" and entry.get("mechanics", {}).get("self_only") is True and (
        len(target_names) != 1 or target_names[0].casefold() != actor.name.casefold()
    ):
        raise ValueError("Self-range spell requires the caster as the only target")

    player_saves = args.get("player_saves", {})
    if not isinstance(player_saves, dict):
        raise ValueError("player_saves must be a mapping")
    effects = entry["effects"]
    validate_effects(effects)
    _validate_effect_choices(effects, args)
    # Spell attacks use player-reported totals, never a hidden player roll.
    # This gate is generic: any catalog spell with an attack roll and executable
    # effects can use the same hit/miss workflow.
    attack_required = kind == "spell" and entry.get("mechanics", {}).get("attack_roll") == "spell"
    attack_total = args.get("hit_total")
    natural = args.get("natural")
    if attack_required:
        if len(targets) != 1:
            raise ValueError("Spell attack requires exactly one declared target")
        if type(attack_total) is not int:
            return {"status": "pending_attack", "id": key, "actor": actor_name,
                    "target": targets[0].name,
                    "reason": "Supply the player-reported attack total as hit_total."}
        if natural is not None and (type(natural) is not int or not 1 <= natural <= 20):
            raise ValueError("natural must be a d20 face (1-20)")
    elif attack_total is not None:
        raise ValueError("hit_total is only supported for attack-roll spells")
    from engines.rules.action_resolution import resolve_attack, preflight_action
    if kind == "spell" and attack_required:
        preflight_action(actor)
    attack_outcome = (resolve_attack(actor, targets[0].ac, attack_total, natural=natural)
                      if attack_required else None)
    if (kind == "spell" and attack_required and targets[0].is_player
            and attack_outcome["hit"]):
        reaction = _spell_preflight(state, entry, args, trigger="incoming_attack_hit",
                                    target=targets[0].name, attack_total=attack_outcome["total"], natural=natural)
        if reaction is not None:
            return reaction
        # Shield may have increased target AC during the automatic window.
        # Recheck the existing adjusted roll; never roll a second NPC Bane die.
        attack_outcome["target_ac"] = targets[0].ac
        attack_outcome["hit"] = (natural == 20 or
                                 (natural != 1 and attack_outcome["total"] >= targets[0].ac))
    declared_healing = args.get("healing")
    healing_spec = entry.get("mechanics", {}).get("healing") if kind == "spell" else None
    if declared_healing is not None and healing_spec is None:
        raise ValueError("This spell does not accept declared healing")
    if healing_spec is not None and len(targets) > healing_spec.get("max_targets", 1):
        raise ValueError("Too many healing targets")
    declared_damage = args.get("damage")
    if declared_damage is not None and (type(declared_damage) is not int or declared_damage < 0):
        raise ValueError("damage must be a nonnegative integer")
    if declared_damage is not None and not any(effect.get("op") == "set_damage" for effect in effects):
        raise ValueError("This effect graph does not accept a declared damage amount")
    # Some spells use player-resolved special damage dice. Accept the final
    # reported total rather than inventing a complicated or untrusted reroll.
    if (kind == "spell" and entry.get("mechanics", {}).get("declared_damage_required")
            and declared_damage is None and (not attack_required or attack_outcome["hit"])):
        return {"status": "pending_damage", "kind": kind, "id": key,
                "actor": actor_name, "reason": "Player supplies final damage total, including any extra dice."}
    # Strictly disallow unresolved player saving throws BEFORE making changes.
    requires_save = _needs_save(effects)
    if requires_save:
        for target in targets:
            if target.is_player and type(player_saves.get(target.name)) is not int:
                raise ValueError(f"Player saving throw total required for {target.name}")
    dc = args.get("save_dc")
    if kind == "spell" and actor.is_player:
        sheet = next((c for c in state.party.characters if c.name.casefold() == actor.name.casefold()), None)
        if requires_save:
            # A supplied player DC is an honor-system declaration. The sheet
            # is a convenient default, not a limit or an ownership proof.
            if dc is None and sheet:
                dc = sheet.spell_save_dc
    if requires_save and (type(dc) is not int or dc < 1):
        return {"status": "narrative_adjudication", "kind": kind, "id": key,
                "actor": actor.name, "targets": target_names,
                "reason": "A save DC was not supplied; accept the declared outcome or ask only if needed."}
    # Explicit targeting confirmation: 2024 range/cover/line of sight remain
    # human/AI adjudicated, never silently assumed by this subsystem.
    # The DM/player determines targets in theater-of-the-mind play; don't
    # require an additional permission flag before resolving known effects.
    # Many area spells use one damage roll shared among targets. The catalog's
    # leading set_damage step is rolled exactly once before per-target saves.
    shared_damage = None
    targeted_effects = effects
    if effects and effects[0].get("op") == "set_damage" and "dice" in effects[0]:
        dice = effects[0]["dice"]
        if kind == "spell":
            scaling = entry.get("mechanics", {}).get("damage_dice_by_level", {})
            if scaling and player_sheet is not None:
                eligible = [int(level) for level in scaling if int(level) <= player_sheet.level]
                if eligible:
                    dice = scaling[str(max(eligible))]
        if kind == "spell" and slot_level is not None and slot_level > entry["level"]:
            extra = entry.get("mechanics", {}).get("damage_dice_per_slot", 0)
            if extra:
                import re
                match = re.fullmatch(r"(\d+)d(\d+)", dice)
                if match is None:
                    raise ValueError("Unsupported upcast dice")
                dice = f"{int(match[1]) + extra * (slot_level - entry['level'])}d{match[2]}"
        # Never reroll damage supplied by the player.
        from engines.rules.action_resolution import resolve_attack
        will_hit = not attack_required or attack_outcome["hit"]
        shared_damage = (declared_damage if declared_damage is not None else roll_damage(dice)) if will_hit else None
        targeted_effects = effects[1:]
    shared_healing = None
    healing_source = None
    if healing_spec is not None:
        from engines.rules.casting import healing_total, caster_modifier
        mod = caster_modifier(player_sheet, entry.get("casting_stat") or None)
        if declared_healing is None and mod is None:
            return {"status": "pending_healing", "kind": kind, "id": key,
                    "actor": actor_name, "targets": target_names,
                    "reason": "Supply ability_scores and casting stat, or a player-reported healing total." ,
                    "casting": casting}
        shared_healing, healing_source = healing_total(healing_spec, level=entry["level"],
            slot_level=slot_level, modifier=mod, declared=declared_healing)
    if not actor.is_player:
        spend_budget(combat, actor, "action")
    from uuid import uuid4
    cast_group_id = uuid4().hex
    outcomes = []
    for target_index, target in enumerate(targets):
        if attack_required and not attack_outcome["hit"]:
            outcomes.append({"target": target.name, "hit": False, "attack_total": attack_outcome["total"],
                             "status_modifiers": attack_outcome["status_modifiers"],
                             "target_ac": target.ac, "events": [], "remaining_hp": target.hp})
            continue
        values = {"save_dc": dc, "concentration_group_id": cast_group_id,
                  "damage_type": args.get("damage_type"), "effect_choice": args.get("effect_choice"),
                  "first_target": target_index == 0, "area_location": args.get("area_location")}
        if shared_healing is not None:
            values["healing"] = shared_healing
        if shared_damage is not None:
            values["damage"] = shared_damage
        ctx = EffectContext(state=state, actor=actor, target=target,
                            player_saves=player_saves, values=values)
        execute_effects(ctx, targeted_effects)
        outcomes.append({"target": target.name, "hit": True if attack_required else None,
                         "attack_total": attack_outcome["total"] if attack_required else None,
                         "status_modifiers": attack_outcome["status_modifiers"] if attack_required else [],
                         "events": ctx.events,
                         "remaining_hp": target.hp})
    # Persistent character HP is a mirror of the combatant HP while fighting.
    for unit in combat.order:
        if unit.is_player:
            sheet = next((c for c in state.party.characters if c.name.casefold() == unit.name.casefold()), None)
            if sheet:
                sheet.hp = unit.hp
                sheet.ac = unit.ac
                sheet.speed = unit.speed
                sheet.effect_state = unit.effect_state.copy()
                sheet.concentration = unit.concentration.copy() if unit.concentration else None
                sheet.pending_concentration_dc = unit.pending_concentration_dc
                sheet.conditions = unit.conditions.copy()
    if kind == "spell":
        _clear_spell_reaction(state, args)
        from engines.rules.object_effects import synchronize_concentration
        synchronize_concentration(state.party)
    state.save_party()
    return {"kind": kind, "id": key, "actor": actor.name,
            "shared_damage_roll": shared_damage, "shared_healing": shared_healing,
            "healing_source": healing_source, "casting": casting, "targets": outcomes,
            "targeting_adjudicated": True,
            "limits": "Spell slots, components, concentration, geometry and exceptional spell text require DM handling unless modeled separately"}


def _needs_save(effects: list[dict]) -> bool:
    for effect in effects:
        if effect["op"] == "saving_throw":
            return True
        for key in ("effects", "on_success", "on_failure", "on_zero", "on_nonzero"):
            if _needs_save(effect.get(key, [])):
                return True
    return False


def trigger_monster_effects(state: GameState, unit, trigger: str, *,
                            damage_type: str | None = None, critical: bool = False,
                            damage: int = 0) -> list[dict]:
    """Execute reusable passive graphs attached to monster templates.

    This runs AFTER the legacy deterministic damage pipeline. Existing
    undead_fortitude and regeneration handlers are left untouched, preventing
    double invocation. A once-per-encounter trigger is persisted on the unit.
    """
    if unit.is_player:
        return []
    emitted = []
    for ability in unit.abilities:
        mechanics = ability.mechanics
        if ability.id in {"undead_fortitude", "regeneration"} and not mechanics.get("effects"):
            continue
        if mechanics.get("trigger") != trigger:
            continue
        if damage_type and damage_type in mechanics.get("unless_damage_types", []):
            continue
        if critical and mechanics.get("unless_critical"):
            continue
        consumed = unit.effect_state.setdefault("triggered_once", [])
        if mechanics.get("once_per_encounter") and ability.id in consumed:
            continue
        effects = mechanics.get("effects", [])
        validate_effects(effects)
        ctx = EffectContext(state=state, actor=unit, target=unit,
                            values={"last_damage": damage, "damage_type": damage_type,
                                    "critical": critical})
        execute_effects(ctx, effects)
        emitted.append({"ability": ability.id, "trigger": trigger, "events": ctx.events})
        if mechanics.get("once_per_encounter"):
            consumed.append(ability.id)
    return emitted
