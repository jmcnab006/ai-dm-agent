"""Deterministic, declarative combat effects for SRD 5.2.1 and homebrew.

A catalog entry is a list of bounded operations. Effects run sequentially in
one transaction managed by tools.py. There is no eval, Python expression
language, dynamic import, model-selected module, or arbitrary disk access.

The engine handles declared targets; it DOES NOT infer line of sight, shape,
cover, distance, spell slots, class features, or map geometry. The caller must
verify those before executing a spell. Player saving throws must be provided.
"""
from __future__ import annotations

import copy
import re
from engines.rules.mechanical_context import MechanicalContext
from typing import Any, Callable

from state_manager import Character, Combatant, GameState
from combat_engine import DAMAGE_TYPES, _defense_damage, apply_monster_damage, roll_damage
from combat_events import apply_condition as existing_apply_condition
from combat_events import remove_condition as existing_remove_condition
from combat_events import resolve_save, concentration_after_damage

Effect = dict[str, Any]
Handler = Callable[["MechanicalContext", Effect], Any]
HANDLERS: dict[str, Handler] = {}
MAX_EFFECTS = 80
MAX_DEPTH = 8


def handler(name: str) -> Callable[[Handler], Handler]:
    """Register an explicit effect primitive; refuse accidental duplicates."""
    def register(fn: Handler) -> Handler:
        if name in HANDLERS:
            raise RuntimeError(f"Duplicate effect handler: {name}")
        HANDLERS[name] = fn
        return fn
    return register



def _integer(value: Any, label: str, minimum: int | None = None) -> int:
    if type(value) is not int or (minimum is not None and value < minimum):
        raise ValueError(f"{label} requires an integer" + (f" >= {minimum}" if minimum is not None else ""))
    return value


def _amount(ctx: MechanicalContext, effect: Effect) -> int:
    """Resolve bounded fixed, dice, or contextual amounts without expression evaluation."""
    if "dice" in effect:
        return roll_damage(effect["dice"]) + (_integer(ctx.values.get(effect["add"]), "amount bonus", 0) if "add" in effect else 0)
    value = effect.get("amount", 0)
    if isinstance(value, str):
        if value not in {"damage", "last_damage", "save_dc", "healing", "resource_spent", "class_level"}:
            raise ValueError(f"Unsupported context value: {value}")
        value = ctx.values.get(value)
    return _integer(value, "amount", 0)


def _status(unit: Combatant) -> dict[str, Any]:
    return unit.effect_state


def validate_effects(effects: Any, depth: int = 0) -> None:
    """Fail closed on unknown ops, unknown keys, large sequences and deep graphs."""
    if depth > MAX_DEPTH or not isinstance(effects, list) or len(effects) > MAX_EFFECTS:
        raise ValueError("Effects must be a bounded list")
    for item in effects:
        if not isinstance(item, dict) or item.get("op") not in HANDLERS:
            raise ValueError(f"Unknown effect operation: {item}")
        if "add" in item and (item["op"] != "restore_hp" or "dice" not in item or item["add"] != "class_level"):
            raise ValueError("Invalid contextual amount bonus")
        if "result" in item and item["op"] in {"saving_throw", "dm_adjudication"}:
            if not isinstance(item["result"], str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", item["result"]):
                raise ValueError("Invalid operation result name")
        if "when" in item:
            from engines.rules.mechanical_events import validate_result_condition
            validate_result_condition(item["when"])
        if item["op"] == "branch":
            if set(item) != {"op", "when", "effects"} or not item["effects"]:
                raise ValueError("Invalid conditional branch")
        if item["op"] == "roll_dice":
            if set(item) - {"op", "dice", "result", "when"} or not isinstance(item.get("dice"), str) or not re.fullmatch(r"[1-9]\d?d(?:[2-9]|[1-9]\d{1,2})", item["dice"]) or not isinstance(item.get("result"), str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", item["result"]):
                raise ValueError("Invalid named dice operation")
        if item["op"] == "turn_behavior":
            if set(item) - {"op", "outcome", "direction", "when"} or item.get("outcome") not in {"random_movement", "no_action", "melee_attack", "free_choice"} or (item.get("direction") not in {"north", "east", "south", "west"} if item.get("outcome") == "random_movement" else "direction" in item):
                raise ValueError("Invalid turn behavior")
        if item["op"] == "roll_modifier":
            from engines.rules.status_effects import validate_roll_modifier
            if set(item) not in ({"op", "dice"}, {"op", "value"}):
                raise ValueError("Invalid roll modifier fields")
            validate_roll_modifier({"kind": "attack_roll", **{k: v for k, v in item.items() if k != "op"}})
        elif "dice" in item:
            if not isinstance(item["dice"], str) or not re.fullmatch(r"(?:[1-9]\d?)d(?:[2-9]|[1-9]\d{1,2})(?:[+-]\d+)?", item["dice"]):
                raise ValueError(f"Invalid damage dice: {item['dice']}")
        if item["op"] == "apply_damage" and "damage_type_choice" in item:
            choices = item["damage_type_choice"]
            if (item.get("damage_type") is not None or not isinstance(choices, list)
                    or not choices or len(set(map(str, choices))) != len(choices)
                    or any(x not in DAMAGE_TYPES for x in choices)):
                raise ValueError("Invalid damage type selection contract")
        if item["op"] == "create_light_source":
            if (set(item) - {"op", "name", "bright_ft", "dim_ft", "duration_seconds", "concentration", "kind", "max_lights", "max_move_ft", "mobile"}
                    or not isinstance(item.get("name"), str)
                    or any(type(item.get(k)) is not int or not 0 <= item[k] <= 120 for k in ("bright_ft", "dim_ft"))
                    or type(item.get("duration_seconds")) is not int or not 1 <= item["duration_seconds"] <= 86400
                    or type(item.get("concentration", False)) is not bool
                    or item.get('kind', 'light') not in {'light', 'darkness'}
                    or type(item.get('max_lights', 1)) is not int or not 1 <= item.get('max_lights', 1) <= 4
                    or type(item.get('max_move_ft', 0)) is not int or not 0 <= item.get('max_move_ft', 0) <= 120
                    or type(item.get('mobile', False)) is not bool
                    ):
                raise ValueError("Invalid light source effect")
        if item["op"] == "modify_equipment":
            if (set(item) - {"op", "name", "duration_seconds", "attack_bonus", "damage_bonus",
                             "magic", "extra_damage_dice", "damage_die_override", "ability_override", "ends_if_unequipped"}
                    or item.get("name") not in {"Magic Weapon", "Shillelagh"}
                    or type(item.get("duration_seconds")) is not int or not 1 <= item["duration_seconds"] <= 86400
                    or any(type(item.get(k, 0)) is not int or not -10 <= item.get(k, 0) <= 10
                           for k in ("attack_bonus", "damage_bonus"))
                    or (item.get("extra_damage_dice") is not None and (not isinstance(item.get("extra_damage_dice"), str) or
                        not re.fullmatch(r"[1-9]\d?d(?:[2-9]|[1-9]\d{1,2})", item["extra_damage_dice"])))
                    or item.get("damage_die_override") not in {None, "d8", "d10", "d12", "2d6"}
                    or item.get("ability_override") not in {None, "spellcasting"}):
                raise ValueError("Invalid equipment modifier effect")
        if item["op"] == "start_persistent_effect":
            allowed = {"op", "name", "source", "rounds", "expires_at",
                       "concentration", "ac_bonus", "speed_bonus",
                       "guidance", "capability", "choice_kind", "choices", "resistance",
                       "condition", "restriction", "caster_expiry", "skill_bonus",
                       "dm_note", "ac_formula",
                       "triggers", "restrictions", "escape"}
            if set(item) - allowed:
                raise ValueError("Unknown persistent effect fields")
            if item.get("choice_kind") not in {None, "skill", "resistance", "damage_type_reduction", "condition"}:
                raise ValueError("Unknown persistent effect choice kind")
            if item.get("choice_kind") in {"resistance", "damage_type_reduction"}:
                allowed_types = item.get("choices")
                if not isinstance(allowed_types, list) or not allowed_types or any(x not in DAMAGE_TYPES for x in allowed_types):
                    raise ValueError("Invalid choice damage types")
            if item.get("choice_kind") == "condition" and (not isinstance(item.get("choices"), list) or
                not item["choices"] or any(x not in {"blinded", "deafened", "paralyzed", "poisoned"} for x in item["choices"])):
                raise ValueError("Invalid condition choices")
        if item["op"] == "start_persistent_effect":
            mods = item.get("triggers", [])
            if not isinstance(mods, list) or len(mods) > 8:
                raise ValueError("Invalid status modifier list")
            from engines.rules.mechanical_events import validate_trigger
            for modifier in mods:
                validate_trigger(modifier)
            from engines.rules.status_effects import RESTRICTIONS
            if (not isinstance(item.get("restrictions", []), list) or
                    any(r not in RESTRICTIONS for r in item.get("restrictions", []))):
                raise ValueError("Invalid status restrictions")
            escape = item.get("escape")
            if escape is not None and (not isinstance(escape, dict) or escape.get("kind") != "athletics"
                or escape.get("cost") != "action" or escape.get("dc") != "save_dc"):
                raise ValueError("Invalid status escape contract")
        if item["op"] == "create_status_area":
            if set(item) != {"op", "name", "terrain", "rounds", "concentration"}:
                raise ValueError("Invalid status area definition")
            area = item["terrain"]
            if (not isinstance(area, dict) or area != {"shape": "square", "size_ft": 20,
                "type": "difficult"} or type(item["rounds"]) is not int or item["rounds"] < 1
                or item["concentration"] is not True):
                raise ValueError("Unsupported status area")
        if item["op"] == "projectile_sequence":
            if set(item) - {"op", "count", "count_by_character_level", "extra_per_slot", "dice", "damage_type", "automatic_hit"}:
                raise ValueError("Unknown projectile_sequence fields")
            if type(item.get("count")) is not int or not 1 <= item["count"] <= 30:
                raise ValueError("Projectile count must be between 1 and 30")
            if "dice" not in item:
                raise ValueError("Projectile sequence requires damage dice")
            if item.get("damage_type") not in DAMAGE_TYPES:
                raise ValueError("Invalid projectile damage type")
            if type(item.get("automatic_hit", False)) is not bool:
                raise ValueError("automatic_hit must be boolean")
            if type(item.get("extra_per_slot", 0)) is not int or not 0 <= item.get("extra_per_slot", 0) <= 10:
                raise ValueError("Invalid additional projectiles per slot")
            scaling = item.get("count_by_character_level", {})
            if not isinstance(scaling, dict) or any(k not in {"5", "11", "17"} or type(v) is not int or not 1 <= v <= 30 for k, v in scaling.items()):
                raise ValueError("Invalid cantrip projectile scaling")
        if item["op"] == "area_sequence":
            allowed = {"op", "area_count", "save_ability", "on_success", "components", "initial_attack", "extra_area_dice_per_slot"}
            if set(item) - allowed or type(item.get("area_count")) is not int or not 1 <= item["area_count"] <= 4:
                raise ValueError("Invalid area effect or unsupported area count")
            if item.get("save_ability") not in {"str", "dex", "con", "int", "wis", "cha"} or item.get("on_success") not in {"half", "none"}:
                raise ValueError("Invalid area saving throw rule")
            parts = item.get("components")
            if not isinstance(parts, list) or not 1 <= len(parts) <= 3 or any(not isinstance(part, dict) or set(part) != {"dice", "type"} or part["type"] not in DAMAGE_TYPES or not isinstance(part["dice"], str) for part in parts):
                raise ValueError("Invalid area damage components")
            for part in parts:
                validate_effects([{"op": "set_damage", "dice": part["dice"]}])
            if len({part["type"] for part in parts}) != len(parts):
                raise ValueError("Duplicate area damage component types")
            initial = item.get("initial_attack")
            if initial is not None:
                if not isinstance(initial, dict) or set(initial) != {"dice", "type"} or initial["type"] not in DAMAGE_TYPES:
                    raise ValueError("Invalid initial area attack")
                validate_effects([{"op": "set_damage", "dice": initial["dice"]}])
            extra = item.get("extra_area_dice_per_slot", 0)
            if type(extra) is not int or not 0 <= extra <= 10:
                raise ValueError("Invalid area upcasting")
        if item["op"] == "chain_attack":
            if set(item) != {"op", "dice_count", "die", "damage_types"} or type(item["dice_count"]) is not int or not 1 <= item["dice_count"] <= 20 or item["die"] != 8 or not isinstance(item["damage_types"], list) or not item["damage_types"] or any(t not in DAMAGE_TYPES for t in item["damage_types"]):
                raise ValueError("Invalid chain attack definition")
        if item["op"] == "delayed_attack":
            if set(item) != {"op", "initial_dice_count", "delayed_dice_count", "die", "damage_type"} or item["damage_type"] not in DAMAGE_TYPES or item["die"] != 4 or any(type(item[k]) is not int or not 1 <= item[k] <= 30 for k in ("initial_dice_count", "delayed_dice_count")):
                raise ValueError("Invalid delayed attack definition")
        if item["op"] == "dm_adjudication":
            from engines.rules.adjudication import validate_spec
            validate_spec(item)
        for key in ("effects", "on_success", "on_failure", "on_zero", "on_nonzero"):
            if key in item:
                if item["op"] == "area_sequence" and key == "on_success":
                    continue
                validate_effects(item[key], depth + 1)


def execute_effects(ctx: MechanicalContext, effects: list[Effect]) -> list[dict[str, Any]]:
    """Validate and execute a sequential rule graph; caller owns rollback."""
    validate_effects(effects)
    for effect in effects:
        from engines.rules.mechanical_events import result_matches
        if "when" not in effect or result_matches(effect["when"], ctx.values):
            HANDLERS[effect["op"]](ctx, effect)
    return ctx.events


@handler("branch")
def branch(ctx: MechanicalContext, spec: Effect):
    return execute_effects(ctx, spec["effects"])


@handler("area_sequence")
def area_sequence(ctx: MechanicalContext, spec: Effect):
    raise ValueError("area_sequence requires catalog_action area plan")


@handler("chain_attack")
def chain_attack(ctx: MechanicalContext, spec: Effect):
    raise ValueError("chain_attack requires catalog_action chain plan")


@handler("delayed_attack")
def delayed_attack(ctx: MechanicalContext, spec: Effect):
    raise ValueError("delayed_attack requires catalog_action delayed attack plan")


@handler("projectile_sequence")
def projectile_sequence(ctx: MechanicalContext, spec: Effect):
    """Projectiles require an ordered multi-target request, not a single target context."""
    raise ValueError("projectile_sequence requires catalog_action.projectiles")


@handler("set_damage")
def set_damage(ctx: MechanicalContext, spec: Effect):
    """Set pending damage amount (NOT target HP)."""
    ctx.values["damage"] = _amount(ctx, spec)
    return ctx.emit("set_damage", amount=ctx.values["damage"])


@handler("get_damage")
def get_damage(ctx: MechanicalContext, spec: Effect):
    """Read the pending damage amount for auditing or subsequent effects."""
    return ctx.emit("get_damage", amount=ctx.values.get("damage", 0))


@handler("modify_damage")
def modify_damage(ctx: MechanicalContext, spec: Effect):
    """Modify pending damage with add, multiplier, or floor-half operations."""
    current = _integer(ctx.values.get("damage", 0), "damage", 0)
    mode = spec.get("mode", "add")
    value = spec.get("amount", 0)
    if mode == "add":
        current = max(0, current + _integer(value, "damage modifier"))
    elif mode == "half":
        current //= 2
    elif mode == "double":
        current *= 2
    elif mode == "set":
        current = _integer(value, "damage", 0)
    else:
        raise ValueError("Unsupported damage modifier")
    ctx.values["damage"] = current
    return ctx.emit("modify_damage", amount=current)


@handler("apply_damage")
def apply_damage(ctx: MechanicalContext, spec: Effect):
    """Apply pre-rolled or rolled damage and defenses, synchronizing player HP."""
    amount = _amount(ctx, spec) if ("amount" in spec or "dice" in spec) else _integer(ctx.values.get("damage"), "pending damage", 0)
    if spec.get("scale") == "half":
        amount //= 2
    dtype = spec.get("damage_type")
    if "damage_type_choice" in spec:
        allowed = spec["damage_type_choice"]
        if (not isinstance(allowed, list) or not allowed or
                any(t not in DAMAGE_TYPES for t in allowed) or len(set(allowed)) != len(allowed)):
            raise ValueError("Invalid allowed damage types")
        dtype = ctx.values.get("damage_type")
        if dtype not in allowed:
            raise ValueError("Select a supported damage type")
    if dtype not in DAMAGE_TYPES:
        raise ValueError("apply_damage requires a valid damage_type")
    if ctx.target.is_player:
        # Player resistance/immunity from generic effects is represented in the
        # encounter combatant, so the same defense precedence applies here.
        amount, defense_events = _defense_damage(ctx.target, amount, dtype)
        before = ctx.target.hp
        temporary = _integer(_status(ctx.target).get("temporary_hp", 0), "temporary HP", 0)
        absorbed = min(temporary, amount)
        _status(ctx.target)["temporary_hp"] = temporary - absorbed
        damage = amount - absorbed
        ctx.target.hp = max(0, before - damage)
        if ctx.target.hp == 0:
            ctx.target.conditions = list(dict.fromkeys(ctx.target.conditions + ["unconscious"]))
            ctx.target.concentration = None
        concentration = concentration_after_damage(ctx.state, ctx.target, damage) if damage else None
        if concentration and concentration.get("status") == "broken":
            from engines.combat.persistent_effects import expire_caster_effects
            expire_caster_effects(ctx.state.party.combat, ctx.target)
        result = {"previous_hp": before, "remaining_hp": ctx.target.hp, "damage": damage,
                  "temporary_hp_absorbed": absorbed, "defenses": defense_events,
                  "concentration": concentration}
    else:
        result = apply_monster_damage(ctx.target, amount, dtype, bool(spec.get("critical", False)))
    ctx.values["last_damage"] = result.get("effective_damage", result.get("damage", 0))
    event = ctx.emit("apply_damage", **result)
    if not ctx.target.is_player and ctx.values["last_damage"] > 0:
        from catalog_actions import trigger_monster_effects
        result["triggered_abilities"] = trigger_monster_effects(
            ctx.state, ctx.target,
            "on_zero_hp" if ctx.target.hp == 0 else "on_damage",
            damage_type=dtype, critical=bool(spec.get("critical", False)),
            damage=ctx.values["last_damage"])
        event["remaining_hp"] = ctx.target.hp
        event["defeated"] = ctx.target.hp == 0
    return event


@handler("start_persistent_effect")
def start_persistent_effect(ctx: MechanicalContext, spec: Effect):
    """Register a bounded timed spell effect, without guessing its mechanics.

    Delayed damage and repeat saves generate due events; the caller or player
    must resolve them explicitly. An effect instance is linked to caster
    concentration by ID so concentration replacement expires older effects.
    """
    from engines.combat.persistent_effects import add_effect
    ac_delta = spec.get("ac_bonus", 0)
    if spec.get("ac_formula") == "mage_armor":
        sheet = next((c for c in ctx.state.party.characters if c.matches_name(ctx.target.name)), None)
        if sheet is None or sheet.ability_scores is None:
            raise ValueError("Mage Armor requires a player character with Dexterity ability score")
        from inventory import catalog
        equipped_body_armor = any(
            item.equipped and (catalog().get(item.name) is not None)
            and "base_ac" in (catalog().get(item.name).armor or {})
            for item in sheet.inventory
        )
        if equipped_body_armor:
            raise ValueError("Mage Armor cannot target a creature wearing armor")
        shield_bonus = sum((catalog().get(item.name).armor or {}).get("ac_bonus", 0)
                           for item in sheet.inventory if item.equipped and catalog().get(item.name) is not None)
        formula_ac = 13 + (sheet.ability_scores[1] - 10) // 2 + shield_bonus
        # A more favorable existing AC calculation remains in force; never decrease AC.
        prior_mage_armor = sum(e.get("ac_bonus", 0) for e in ctx.target.effect_state.get("active_effects", [])
                               if e.get("name") == "Mage Armor")
        ac_delta = max(0, formula_ac - (ctx.target.ac - prior_mage_armor))
    elif "ac_formula" in spec:
        raise ValueError("Unknown AC formula")
    result = add_effect(
        ctx.state.party.combat, ctx.target,
        name=spec["name"], source=spec.get("source", "spell"),
        caster=ctx.actor, rounds=spec.get("rounds"),
        expires_at=spec.get("expires_at", "end"),
        concentration=spec.get("concentration", False),
        group_id=ctx.values.get("concentration_group_id"),
        ac_bonus=ac_delta, speed_bonus=spec.get("speed_bonus", 0),
        guidance=spec.get("guidance"), capability=spec.get("capability"),
        choice=ctx.values.get("effect_choice") if spec.get("choice_kind") else None,
        resistance=([ctx.values["effect_choice"]] if spec.get("choice_kind") == "resistance" else spec.get("resistance")),
        condition=(ctx.values.get("effect_choice") if spec.get("choice_kind") == "condition"
                   else spec.get("condition")), restriction=spec.get("restriction"),
        caster_expiry=spec.get("caster_expiry"), skill_bonus=spec.get("skill_bonus", 0),
        dm_note=spec.get("dm_note"), triggers=[{**t, "effects": [{**op, "dc": ctx.values["save_dc"]} if op.get("dc") == "save_dc" else op for op in t["effects"]]} for t in spec.get("triggers", [])],
        restrictions=spec.get("restrictions"),
        escape=({**spec["escape"], "dc": ctx.values["save_dc"]}
                if spec.get("escape") and spec["escape"].get("dc") == "save_dc"
                else spec.get("escape")),
    )
    if result["type"] == "effect_immune":
        return ctx.emit("effect_immune", spell_effect=spec["name"])
    # Exploration effects use real in-game elapsed seconds, not combat turns.
    if not ctx.state.party.combat.active and spec.get("rounds") is not None:
        for current in ctx.target.effect_state.get("active_effects", []):
            if current["id"] == result["id"]:
                current["expires_at_seconds"] = ctx.state.party.exploration_seconds + spec["rounds"] * 6
                break
    return ctx.emit("start_persistent_effect", instance_id=result["id"], spell_effect=spec["name"])




@handler("create_status_area")
def create_status_area(ctx: MechanicalContext, spec: Effect):
    """Create one concentration-owned terrain instance per casting.

    Area location comes from a DM-confirmed named location, not inferred
    coordinates. The caster owns the area even if all creatures save.
    """
    if not ctx.values.get("first_target"):
        return None
    location = ctx.values.get("area_location")
    if not isinstance(location, str) or not location.strip() or len(location) > 200:
        raise ValueError("DM must confirm named area location")
    from engines.combat.persistent_effects import add_effect
    result = add_effect(ctx.state.party.combat, ctx.actor, name=spec["name"],
        source="spell", caster=ctx.actor, concentration=True,
        group_id=ctx.values["concentration_group_id"], rounds=spec["rounds"],
        terrain={**spec["terrain"], "location": location,
                 "scene_id": ctx.state.party.current_node})
    return ctx.emit("create_status_area", instance_id=result["id"], location=location)

@handler("set_condition")
def set_condition(ctx: MechanicalContext, spec: Effect):
    """Replace a target's condition set with provided condition names."""
    names = spec.get("conditions")
    if not isinstance(names, list) or not all(isinstance(x, str) and x for x in names):
        raise ValueError("set_condition requires conditions array")
    from combat_events import apply_condition, remove_condition
    for old in list(ctx.target.conditions):
        remove_condition(ctx.target, old)
    for name in names:
        apply_condition(ctx.target, name)
    return ctx.emit("set_condition", conditions=list(ctx.target.conditions))


@handler("apply_condition")
def apply_condition(ctx: MechanicalContext, spec: Effect):
    """Apply condition, optionally with expiry rounds and repeated saves."""
    name = spec.get("condition")
    if not isinstance(name, str) or not name:
        raise ValueError("condition name required")
    result = existing_apply_condition(ctx.target, name, rounds=spec.get("rounds"),
        expires_at=spec.get("expires_at", "end"), source=spec.get("source", ""),
        save_ability=spec.get("save_ability"), save_dc=spec.get("save_dc"),
        save_timing=spec.get("save_timing", "end"))
    return ctx.emit("apply_condition", **result)


@handler("modify_condition")
def modify_condition(ctx: MechanicalContext, spec: Effect):
    """Update an existing condition's duration or save DC; never create one."""
    name = spec.get("condition")
    if name not in ctx.target.conditions:
        raise ValueError("Condition not present")
    info = ctx.target.timed_conditions.get(name)
    if not info:
        raise ValueError("Condition has no timed metadata")
    for key in ("rounds", "save_dc", "expires_at", "save_timing"):
        if key in spec:
            info[key] = spec[key]
    return ctx.emit("modify_condition", condition=name, metadata=copy.deepcopy(info))


@handler("remove_condition")
def remove_condition(ctx: MechanicalContext, spec: Effect):
    """Remove a condition and its timed metadata."""
    return ctx.emit("remove_condition", **existing_remove_condition(ctx.target, spec["condition"]))


@handler("get_condition")
def get_condition(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_condition", conditions=list(ctx.target.conditions))


@handler("set_advantage")
def set_advantage(ctx: MechanicalContext, spec: Effect):
    """Set an explicitly scoped advantage/disadvantage mode for manual adjudication."""
    mode = spec.get("mode")
    if mode not in {"advantage", "disadvantage", "normal"}:
        raise ValueError("Invalid advantage mode")
    key = spec.get("scope", "attack")
    if key not in {"attack", "save", "check"}:
        raise ValueError("Invalid advantage scope")
    _status(ctx.target).setdefault("advantage", {})[key] = mode
    return ctx.emit("set_advantage", scope=key, mode=mode)


@handler("apply_advantage")
def apply_advantage(ctx: MechanicalContext, spec: Effect):
    """Record advantage for a scope; existing opposing modifier cancels it."""
    spec = {"scope": spec.get("scope", "attack"), "mode": "advantage"}
    existing = _status(ctx.target).get("advantage", {}).get(spec["scope"])
    if existing == "disadvantage":
        spec["mode"] = "normal"
    return set_advantage(ctx, spec)


@handler("modify_advantage")
def modify_advantage(ctx: MechanicalContext, spec: Effect):
    """Change advantage state using mode and scope (not a numeric bonus)."""
    return set_advantage(ctx, spec)


@handler("remove_advantage")
def remove_advantage(ctx: MechanicalContext, spec: Effect):
    scope = spec.get("scope", "attack")
    _status(ctx.target).setdefault("advantage", {}).pop(scope, None)
    return ctx.emit("remove_advantage", scope=scope)


@handler("set_movement")
def set_movement(ctx: MechanicalContext, spec: Effect):
    """Set tracked movement remaining; distances are supplied, never inferred."""
    feet = _integer(spec.get("feet"), "feet", 0)
    _status(ctx.target)["movement_remaining"] = feet
    return ctx.emit("set_movement", remaining_feet=feet)


@handler("apply_movement")
def apply_movement(ctx: MechanicalContext, spec: Effect):
    """Spend a declared movement distance; do not invent a grid position."""
    feet = _integer(spec.get("feet"), "feet", 0)
    remaining = _integer(_status(ctx.target).get("movement_remaining", 0), "movement", 0)
    if feet > remaining:
        raise ValueError("Insufficient remaining movement")
    _status(ctx.target)["movement_remaining"] = remaining - feet
    return ctx.emit("apply_movement", spent_feet=feet, remaining_feet=remaining-feet)


@handler("modify_movement")
def modify_movement(ctx: MechanicalContext, spec: Effect):
    """Add/subtract a movement allowance, clamping at zero."""
    delta = _integer(spec.get("feet"), "feet")
    new = max(0, _status(ctx.target).get("movement_remaining", 0) + delta)
    _status(ctx.target)["movement_remaining"] = new
    return ctx.emit("modify_movement", remaining_feet=new)


@handler("remove_movement")
def remove_movement(ctx: MechanicalContext, spec: Effect):
    """Clear the tracked movement allowance."""
    _status(ctx.target).pop("movement_remaining", None)
    return ctx.emit("remove_movement")


@handler("get_movement")
def get_movement(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_movement", remaining_feet=_status(ctx.target).get("movement_remaining"))


@handler("set_effect")
def set_effect(ctx: MechanicalContext, spec: Effect):
    """Set a named status payload; no arbitrary handler execution."""
    key = spec.get("id")
    if not isinstance(key, str) or not key or len(key) > 80:
        raise ValueError("effect ID required")
    payload = spec.get("value", True)
    if not isinstance(payload, (dict, str, int, float, bool, list, type(None))):
        raise ValueError("Invalid effect payload")
    _status(ctx.target).setdefault("effects", {})[key] = copy.deepcopy(payload)
    return ctx.emit("set_effect", id=key)


@handler("apply_effect")
def apply_effect(ctx: MechanicalContext, spec: Effect):
    """Evaluate a nested, bounded sequence of approved effects."""
    nested = spec.get("effects", [])
    validate_effects(nested, ctx.depth+1)
    ctx.depth += 1
    try:
        for child in nested:
            execute_effects(ctx, [child])
    finally:
        ctx.depth -= 1
    return ctx.emit("apply_effect", count=len(nested))


@handler("modify_effect")
def modify_effect(ctx: MechanicalContext, spec: Effect):
    key = spec.get("id")
    effects = _status(ctx.target).setdefault("effects", {})
    if key not in effects:
        raise ValueError("Effect not present")
    effects[key] = copy.deepcopy(spec.get("value"))
    return ctx.emit("modify_effect", id=key)


@handler("remove_effect")
def remove_effect(ctx: MechanicalContext, spec: Effect):
    key = spec.get("id")
    _status(ctx.target).setdefault("effects", {}).pop(key, None)
    return ctx.emit("remove_effect", id=key)


@handler("get_effect")
def get_effect(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_effect", effects=copy.deepcopy(_status(ctx.target).get("effects", {})))


@handler("stabilize")
def stabilize(ctx: MechanicalContext, spec: Effect):
    if ctx.target.hp != 0:
        raise ValueError("Stabilize requires a creature at exactly zero HP")
    if "dead" in ctx.target.conditions:
        raise ValueError("Cannot stabilize a dead creature")
    ctx.target.stable = True
    if "stable" not in ctx.target.conditions:
        ctx.target.conditions.append("stable")
    return ctx.emit("stabilize", stable=True)


@handler("restore_hp")
def restore_hp(ctx: MechanicalContext, spec: Effect):
    amount = _amount(ctx, spec)
    from engines.combat.spell_status import has_restriction
    if has_restriction(ctx.target, "no_healing"):
        return ctx.emit("restore_hp_blocked", amount=amount, reason="no_healing")
    before = ctx.target.hp
    ctx.target.hp = min(ctx.target.max_hp, ctx.target.hp + amount)
    if ctx.target.hp > 0 and "unconscious" in ctx.target.conditions:
        existing_remove_condition(ctx.target, "unconscious")
    return ctx.emit("restore_hp", restored=ctx.target.hp-before, remaining_hp=ctx.target.hp)


@handler("set_hp")
def set_hp(ctx: MechanicalContext, spec: Effect):
    ctx.target.hp = min(ctx.target.max_hp, _integer(spec.get("amount"), "HP", 0))
    return ctx.emit("set_hp", remaining_hp=ctx.target.hp)


@handler("grant_temp_hp")
def grant_temp_hp(ctx: MechanicalContext, spec: Effect):
    amount = _amount(ctx, spec)
    current = max(_status(ctx.target).get("temporary_hp", 0), getattr(ctx.target, "temp_hp", 0))
    _status(ctx.target)["temporary_hp"] = max(current, amount)
    if isinstance(ctx.target, Character):
        ctx.target.temp_hp = _status(ctx.target)["temporary_hp"]
    return ctx.emit("grant_temp_hp", temporary_hp=_status(ctx.target)["temporary_hp"])


@handler("saving_throw")
def saving_throw(ctx: MechanicalContext, spec: Effect):
    """Roll monster save, require player's reported roll, run result branch."""
    ability = spec.get("ability")
    if ability not in {"str", "dex", "con", "int", "wis", "cha"}:
        raise ValueError("Unknown save ability")
    dc = spec.get("dc", ctx.values.get("save_dc"))
    if isinstance(dc, dict):
        # The only accepted arithmetic form is a literal base plus one
        # whitelisted event value. Never evaluate user-provided expressions.
        bonus_key = dc.get("add")
        if bonus_key not in {"last_damage", "damage"}:
            raise ValueError("Unsupported save DC reference")
        dc = _integer(dc.get("base"), "base DC", 0) + _integer(ctx.values.get(bonus_key), bonus_key, 0)
    dc = _integer(dc, "save DC", 1)
    total = ctx.player_saves.get(ctx.target.name)
    auto_fail_type = spec.get("auto_fail_creature_type")
    if auto_fail_type is not None and (not isinstance(auto_fail_type, str) or auto_fail_type != "Plant"):
        raise ValueError("Unsupported creature-type auto-fail")
    if auto_fail_type and ctx.target.creature_type.casefold() == auto_fail_type.casefold():
        result = {"ability": ability, "dc": dc, "total": None, "success": False,
                  "auto_fail": True, "reason": "creature_type"}
    else:
        result = resolve_save(ctx.state, ctx.target, ability, dc, player_total=total)
    ctx.values[spec.get("result", "save_success")] = result["success"]
    ctx.emit("saving_throw", **result)
    nested = spec.get("on_success", []) if result["success"] else spec.get("on_failure", [])
    for child in nested:
        execute_effects(ctx, [child])
    return result


@handler("conditional")
def conditional(ctx: MechanicalContext, spec: Effect):
    """Evaluate a finite list of permitted condition predicates."""
    kind = spec.get("test")
    if kind == "target_hp_zero":
        passed = ctx.target.hp == 0
    elif kind == "target_has_condition":
        passed = spec.get("condition") in ctx.target.conditions
    elif kind == "damage_type_is":
        passed = ctx.values.get("damage_type") == spec.get("damage_type")
    elif kind == "critical":
        passed = ctx.values.get("critical", False) is True
    else:
        raise ValueError(f"Unknown conditional test: {kind}")
    branch = spec.get("on_success", []) if passed else spec.get("on_failure", [])
    for child in branch:
        execute_effects(ctx, [child])
    return ctx.emit("conditional", test=kind, passed=passed)


@handler("modify_resource")
def modify_resource(ctx: MechanicalContext, spec: Effect):
    """Change named encounter resource; never let it become negative."""
    key = spec.get("id")
    if not isinstance(key, str) or not key:
        raise ValueError("Resource id required")
    delta = _integer(spec.get("amount"), "resource amount")
    resources = _status(ctx.target).setdefault("resources", {})
    after = _integer(resources.get(key, 0), "resource", 0) + delta
    if after < 0:
        raise ValueError("Insufficient resource")
    resources[key] = after
    return ctx.emit("modify_resource", id=key, remaining=after)


@handler("set_resource")
def set_resource(ctx: MechanicalContext, spec: Effect):
    key = spec.get("id")
    if not isinstance(key, str) or not key:
        raise ValueError("Resource id required")
    amount = _integer(spec.get("amount"), "resource", 0)
    _status(ctx.target).setdefault("resources", {})[key] = amount
    return ctx.emit("set_resource", id=key, remaining=amount)


@handler("get_resource")
def get_resource(ctx: MechanicalContext, spec: Effect):
    key = spec.get("id")
    return ctx.emit("get_resource", id=key, remaining=_status(ctx.target).get("resources", {}).get(key))


# Defensive status primitives are separate from numerical damage operations.
# They update only the encounter snapshot, never overwrite the source monster
# template in the adventure or SRD catalog.
def _defense_list(ctx: MechanicalContext, key: str) -> list[str]:
    return getattr(ctx.target, key)


def _damage_type(spec: Effect) -> str:
    dtype = spec.get("damage_type")
    if dtype not in DAMAGE_TYPES:
        raise ValueError("A recognized damage_type is required")
    return dtype


@handler("apply_resistance")
def apply_resistance(ctx: MechanicalContext, spec: Effect):
    dtype = _damage_type(spec)
    if dtype not in ctx.target.damage_resistances:
        ctx.target.damage_resistances.append(dtype)
    return ctx.emit("apply_resistance", damage_type=dtype)


@handler("remove_resistance")
def remove_resistance(ctx: MechanicalContext, spec: Effect):
    dtype = _damage_type(spec)
    if dtype in ctx.target.damage_resistances:
        ctx.target.damage_resistances.remove(dtype)
    return ctx.emit("remove_resistance", damage_type=dtype)


@handler("set_resistance")
def set_resistance(ctx: MechanicalContext, spec: Effect):
    types = spec.get("damage_types")
    if not isinstance(types, list) or any(t not in DAMAGE_TYPES for t in types):
        raise ValueError("Valid damage_types list required")
    ctx.target.damage_resistances = list(dict.fromkeys(types))
    return ctx.emit("set_resistance", damage_types=ctx.target.damage_resistances)


@handler("get_resistance")
def get_resistance(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_resistance", damage_types=list(ctx.target.damage_resistances))


@handler("apply_immunity")
def apply_immunity(ctx: MechanicalContext, spec: Effect):
    dtype = _damage_type(spec)
    if dtype not in ctx.target.damage_immunities:
        ctx.target.damage_immunities.append(dtype)
    return ctx.emit("apply_immunity", damage_type=dtype)


@handler("remove_immunity")
def remove_immunity(ctx: MechanicalContext, spec: Effect):
    dtype = _damage_type(spec)
    if dtype in ctx.target.damage_immunities:
        ctx.target.damage_immunities.remove(dtype)
    return ctx.emit("remove_immunity", damage_type=dtype)


@handler("set_immunity")
def set_immunity(ctx: MechanicalContext, spec: Effect):
    types = spec.get("damage_types")
    if not isinstance(types, list) or any(t not in DAMAGE_TYPES for t in types):
        raise ValueError("Valid damage_types list required")
    ctx.target.damage_immunities = list(dict.fromkeys(types))
    return ctx.emit("set_immunity", damage_types=ctx.target.damage_immunities)


@handler("get_immunity")
def get_immunity(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_immunity", damage_types=list(ctx.target.damage_immunities))


@handler("apply_vulnerability")
def apply_vulnerability(ctx: MechanicalContext, spec: Effect):
    dtype = _damage_type(spec)
    if dtype not in ctx.target.damage_vulnerabilities:
        ctx.target.damage_vulnerabilities.append(dtype)
    return ctx.emit("apply_vulnerability", damage_type=dtype)


@handler("remove_vulnerability")
def remove_vulnerability(ctx: MechanicalContext, spec: Effect):
    dtype = _damage_type(spec)
    if dtype in ctx.target.damage_vulnerabilities:
        ctx.target.damage_vulnerabilities.remove(dtype)
    return ctx.emit("remove_vulnerability", damage_type=dtype)


@handler("set_vulnerability")
def set_vulnerability(ctx: MechanicalContext, spec: Effect):
    types = spec.get("damage_types")
    if not isinstance(types, list) or any(t not in DAMAGE_TYPES for t in types):
        raise ValueError("Valid damage_types list required")
    ctx.target.damage_vulnerabilities = list(dict.fromkeys(types))
    return ctx.emit("set_vulnerability", damage_types=ctx.target.damage_vulnerabilities)


@handler("get_vulnerability")
def get_vulnerability(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_vulnerability", damage_types=list(ctx.target.damage_vulnerabilities))


@handler("set_armor_class")
def set_armor_class(ctx: MechanicalContext, spec: Effect):
    ctx.target.ac = _integer(spec.get("amount"), "armor class", 0)
    return ctx.emit("set_armor_class", ac=ctx.target.ac)


@handler("modify_armor_class")
def modify_armor_class(ctx: MechanicalContext, spec: Effect):
    ctx.target.ac = max(0, ctx.target.ac + _integer(spec.get("amount"), "AC modifier"))
    return ctx.emit("modify_armor_class", ac=ctx.target.ac)


@handler("get_armor_class")
def get_armor_class(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_armor_class", ac=ctx.target.ac)


@handler("get_advantage")
def get_advantage(ctx: MechanicalContext, spec: Effect):
    scope = spec.get("scope", "attack")
    if scope not in {"attack", "save", "check"}:
        raise ValueError("Invalid advantage scope")
    return ctx.emit("get_advantage", scope=scope,
                    mode=_status(ctx.target).get("advantage", {}).get(scope, "normal"))


@handler("get_hp")
def get_hp(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_hp", hp=ctx.target.hp, max_hp=ctx.target.max_hp,
                    temporary_hp=_status(ctx.target).get("temporary_hp", 0))


@handler("set_speed")
def set_speed(ctx: MechanicalContext, spec: Effect):
    """Change encounter base speed in feet; persists until explicitly reset."""
    ctx.target.speed = _integer(spec.get("feet"), "speed", 0)
    _status(ctx.target)["movement_remaining"] = min(
        _status(ctx.target).get("movement_remaining", ctx.target.speed), ctx.target.speed)
    return ctx.emit("set_speed", speed_feet=ctx.target.speed)


@handler("get_speed")
def get_speed(ctx: MechanicalContext, spec: Effect):
    return ctx.emit("get_speed", speed_feet=ctx.target.speed)


@handler("dm_adjudication")
def dm_adjudication(ctx: MechanicalContext, spec: Effect):
    """Emit a bounded request. No LLM call or world mutation inside effects."""
    from engines.rules.adjudication import validate_spec
    validate_spec(spec)
    return ctx.emit("dm_adjudication", category=spec["category"],
                    instruction=spec["instruction"], status="requires_dm_adjudication")


@handler("create_light_source")
def create_light_source(ctx: MechanicalContext, spec: Effect):
    from engines.rules.object_effects import light_source
    result = light_source(ctx.state, caster=ctx.actor.name, name=spec["name"],
        object_name=ctx.values["object_name"], bright_ft=spec["bright_ft"],
        dim_ft=spec["dim_ft"], duration_seconds=spec["duration_seconds"],
        concentration=spec.get("concentration", False), confirmed=ctx.values["object_confirmed"])
    return ctx.emit("create_light_source", **result)


@handler("modify_equipment")
def modify_equipment(ctx: MechanicalContext, spec: Effect):
    from engines.rules.object_effects import equipment_modifier
    result = equipment_modifier(ctx.state, caster=ctx.actor.name, owner=ctx.actor.name,
        item_name=ctx.values["item_name"], item_id=ctx.values.get("item_id"),
        source=spec["name"], duration_seconds=spec["duration_seconds"],
        attack_bonus=spec.get("attack_bonus", 0), damage_bonus=spec.get("damage_bonus", 0),
        magic=spec.get("magic", False), extra_damage_dice=spec.get("extra_damage_dice"),
        damage_die_override=spec.get("damage_die_override"),
        ability_override=spec.get("ability_override"),
        ends_if_unequipped=spec.get("ends_if_unequipped", False),
        confirmed=ctx.values["object_confirmed"])
    return ctx.emit("modify_equipment", **result)


@handler("roll_modifier")
def event_roll_modifier(ctx: MechanicalContext, effect: Effect):
    import random
    dice = effect.get("dice")
    rolls = []
    if dice:
        count, sides = dice.lstrip("+-").split("d")
        rolls = [random.randint(1, int(sides)) for _ in range(int(count))]
        change = sum(rolls) * (-1 if dice.startswith("-") else 1)
    else:
        change = effect["value"]
    ctx.events.append({"source_id": ctx.source["id"], "name": ctx.source["name"],
                       "delta": change, "dice": dice, "rolls": rolls,
                       "die": sum(rolls) if rolls else None, "player_applies": False})


@handler("grant_advantage")
def event_advantage(ctx: MechanicalContext, effect: Effect):
    ctx.events.append({"op": effect["op"]})


@handler("grant_disadvantage")
def event_disadvantage(ctx: MechanicalContext, effect: Effect):
    ctx.events.append({"op": effect["op"]})


@handler("roll_dice")
def roll_dice(ctx: MechanicalContext, spec: Effect):
    value = roll_damage(spec["dice"])
    ctx.values[spec["result"]] = value
    ctx.emit("dice_rolled", result=spec["result"], dice=spec["dice"], value=value)


@handler("turn_behavior")
def turn_behavior(ctx: MechanicalContext, spec: Effect):
    behavior = {"effect_id": ctx.source["id"],
                "token": ctx.target.effect_state.get("current_turn_token"),
                "outcome": spec["outcome"], "direction": spec.get("direction")}
    ctx.target.effect_state["turn_behavior"] = behavior
    ctx.emit("turn_behavior", target=ctx.target.name, **behavior)


@handler("expire_effect")
def expire_effect(ctx: MechanicalContext, spec: Effect):
    from engines.combat.persistent_effects import expire_effect_instance
    ended = expire_effect_instance(ctx.state, ctx.target, ctx.source["id"])
    if ended:
        ctx.emit("effect_expired", effect=ended, target=ctx.target.name, reason="trigger")
