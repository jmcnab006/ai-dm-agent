"""DM-confirmed area plans, linked spell attacks, and split damage.

These resolvers do no geometry. Every affected combatant is explicitly named,
all player saves are supplied, and defensive reactions are already adjudicated.
"""
from __future__ import annotations

from combat_engine import roll_damage
from combat_events import find_unit, resolve_save, spend_budget
from effect_handlers import MechanicalContext, execute_effects
from engines.rules.action_resolution import preflight_action, resolve_attack


def integer(value, field, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{field} must be an integer >= {minimum}")
    return value


def cast_level(entry, args):
    slot = args.get("slot_level", entry["level"])
    integer(slot, "slot_level", entry["level"])
    if slot > 9:
        raise ValueError("Slot level may not exceed 9")
    return slot


def _apply(state, actor, target, amount, damage_type):
    ctx = MechanicalContext(state=state, actor=actor, target=target, values={"damage": amount})
    execute_effects(ctx, [{"op": "apply_damage", "damage_type": damage_type}])
    return ctx.events


def _finish(state):
    for combatant in state.party.combat.order:
        if combatant.is_player:
            sheet = next((c for c in state.party.characters if c.matches_name(combatant.name)), None)
            if sheet:
                sheet.hp = combatant.hp
    state.save_party()


def _spend(state, actor):
    preflight_action(actor)
    if not actor.is_player:
        combat = state.party.combat
        if combat.order[combat.turn_index] is not actor or actor.hp <= 0 or actor.action_used:
            raise ValueError("Monster must take its turn and have an available action")
        spend_budget(combat, actor, "action")


def resolve_area(state, entry, actor, args, casting):
    """Preflight ALL members of confirmed area geometry before applying damage."""
    spec, = entry["effects"]
    if args.get("targets_confirmed") is not True:
        return {"status": "pending_targeting", "id": entry["id"],
                "reason": "DM must confirm target list, geometries, sight, and reactions."}
    areas = args.get("areas")
    if areas is not None and args.get("area_geometry") is not None:
        raise ValueError("Choose either confirmed areas or positioned area_geometry")
    if areas is None and args.get("area_geometry") is not None:
        from engines.rules.area_targeting import positioned_area_membership
        geometry = args["area_geometry"]
        if not isinstance(geometry, list) or len(geometry) != spec["area_count"]:
            raise ValueError("One geometry record per area is required")
        areas = []
        for shape in geometry:
            if not isinstance(shape, dict) or set(shape) != {"shape", "center", "radius"}:
                raise ValueError("Area geometry requires shape, center and radius")
            areas.append(positioned_area_membership(state.party.combat,
                center=shape["center"], radius=shape["radius"], shape=shape["shape"]))
    if not isinstance(areas, list) or len(areas) != spec["area_count"]:
        raise ValueError(f"Exactly {spec['area_count']} DM-confirmed areas required")
    from engines.rules.area_targeting import resolve_area_membership
    unique_names = resolve_area_membership(state.party.combat, areas, expected_count=spec["area_count"])
    if args.get("targets") is not None and args["targets"] != unique_names:
        raise ValueError("targets must match ordered area-union exactly")
    targets = [find_unit(state.party.combat, name) for name in unique_names]
    player_saves = args.get("player_saves", {})
    if not isinstance(player_saves, dict):
        raise ValueError("player_saves must be a map")
    dc = args.get("save_dc")
    if dc is None:
        sheet = next((c for c in state.party.characters if c.matches_name(actor.name)), None)
        dc = sheet.spell_save_dc if sheet else None
    integer(dc, "save_dc", 1)
    for target in targets:
        if target.is_player and type(player_saves.get(target.name)) is not int:
            raise ValueError(f"Reported saving throw needed for {target.name}")
    initial = spec.get("initial_attack")
    initial_target = None
    initial_hit = None
    if initial:
        if len(areas) != 1 or not areas[0]:
            raise ValueError("Initial attack requires one nonempty area")
        initial_name = args.get("initial_target")
        if initial_name not in areas[0]:
            raise ValueError("Initial target must be in the explosion area")
        initial_target = find_unit(state.party.combat, initial_name)
        hit_total = integer(args.get("hit_total"), "hit_total")
        natural = args.get("natural")
        if natural is not None and not 1 <= integer(natural, "natural") <= 20:
            raise ValueError("natural must be 1-20")
        initial_hit = resolve_attack(state, actor, initial_target.ac, hit_total, natural=natural)["hit"]
        if args.get("initial_damage") is not None:
            integer(args["initial_damage"], "initial_damage")
    elif any(k in args for k in ("hit_total", "initial_damage", "initial_target")):
        raise ValueError("This area effect has no initial attack")
    raw_damage = args.get("area_damage", {})
    if not isinstance(raw_damage, dict) or set(raw_damage) - {x["type"] for x in spec["components"]}:
        raise ValueError("area_damage keys must be listed component types")
    for component, value in raw_damage.items():
        integer(value, f"area_damage.{component}")
    if "slot_level" in args and cast_level(entry, args) != entry["level"] and not spec.get("extra_area_dice_per_slot"):
        raise ValueError("No upcasting configured for this area spell")
    # Prevalidation completed. Shared damage rolled ONCE per component.
    level = cast_level(entry, args)
    damages = {}
    for part in spec["components"]:
        dtype = part["type"]
        dice = part["dice"]
        extra = spec.get("extra_area_dice_per_slot", 0) * (level - entry["level"])
        if extra:
            count, faces = dice.split('d')
            dice = f"{int(count) + extra}d{faces}"
        damages[dtype] = raw_damage.get(dtype, roll_damage(dice) if dtype not in raw_damage else raw_damage[dtype])
    attack_amount = None
    if initial_hit:
        attack_amount = args.get("initial_damage")
        if attack_amount is None:
            attack_amount = roll_damage(initial["dice"], critical=(args.get("natural") == 20))
    _spend(state, actor)
    attack_events = _apply(state, actor, initial_target, attack_amount, initial["type"]) if initial_hit else []
    outcomes = []
    for target in targets:
        save = resolve_save(state, target, spec["save_ability"], dc, player_total=player_saves.get(target.name))
        events = []
        for dtype, damage in damages.items():
            dealt = damage // 2 if save["success"] and spec.get("on_success") == "half" else (0 if save["success"] else damage)
            if dealt:
                events += _apply(state, actor, target, dealt, dtype)
        outcomes.append({"target": target.name, "save": save, "events": events, "remaining_hp": target.hp})
    _finish(state)
    return {"status": "resolved", "id": entry["id"], "area_count": len(areas),
            "affected_count": len(targets), "shared_damage": damages, "attack_hit": initial_hit,
            "attack_events": attack_events, "targets": outcomes, "casting": casting,
            "limits": "DM confirmed geometry, range, reactions, and noncreature object effects."}


def resolve_chain(state, entry, actor, args, casting):
    """Chromatic Orb: every leap requires duplicate d8 faces and a new target."""
    spec, = entry["effects"]
    if args.get("targets_confirmed") is not True:
        return {"status": "pending_targeting", "id": entry["id"],
                "reason": "DM must confirm every distinct target within leap range and reactions."}
    level = cast_level(entry, args)
    dtype = args.get("damage_type")
    if dtype not in spec["damage_types"]:
        raise ValueError("Choose a permitted orb damage_type")
    attacks = args.get("chain")
    if not isinstance(attacks, list) or not 1 <= len(attacks) <= level + 1:
        raise ValueError("Chain must include initial attack and at most slot-level leaps")
    count = spec["dice_count"] + (level - entry["level"])
    targets = []
    decisions = []
    for i, a in enumerate(attacks):
        if not isinstance(a, dict) or set(a) - {"target", "hit_total", "natural", "dice_faces", "damage"}:
            raise ValueError("Invalid chain attack")
        target = find_unit(state.party.combat, a.get("target"))
        if target.name.casefold() in [t.name.casefold() for t in targets]:
            raise ValueError("Orb may target a creature only once per casting")
        total = integer(a.get("hit_total"), "hit_total")
        natural = a.get("natural")
        if natural is not None and not 1 <= integer(natural, "natural") <= 20:
            raise ValueError("natural must be a d20 face")
        hit = resolve_attack(state, actor, target.ac, total, natural=natural)["hit"]
        faces = a.get("dice_faces", [])
        if hit:
            if not isinstance(faces, list) or len(faces) != count or any(type(v) is not int or not 1 <= v <= 8 for v in faces):
                raise ValueError(f"Hit requires {count} original d8 faces for leap eligibility")
        elif faces:
            raise ValueError("Missed orb cannot provide damage dice")
        if not hit and a.get("damage") is not None:
            raise ValueError("Missed orb cannot report damage")
        value = a.get("damage")
        if value is not None:
            integer(value, "damage")
            if hit and natural != 20 and value != sum(faces):
                raise ValueError("Reported damage must match individual d8 faces")
        elif hit:
            value = sum(faces)
            if natural == 20:
                # Extra critical dice don't participate in the orb's leap test.
                value += roll_damage(f"{count}d8")
        matches = hit and len(set(faces)) < len(faces)
        if i > 0 and not decisions[-1]["may_leap"]:
            raise ValueError("Previous orb cannot leap")
        decisions.append({"hit": hit, "may_leap": bool(matches and i < level), "damage": value})
        targets.append(target)
    if decisions[-1]["may_leap"] and args.get("no_more_targets_confirmed") is not True:
        return {"status": "pending_targeting", "id": entry["id"],
                "reason": "Orb can leap again. Supply another target or confirm no eligible target."}
    _spend(state, actor)
    outcomes = []
    for target, info in zip(targets, decisions):
        events = _apply(state, actor, target, info["damage"], dtype) if info["hit"] else []
        outcomes.append({"target": target.name, "hit": info["hit"], "leap_eligible": info["may_leap"],
                         "damage": info["damage"] if info["hit"] else 0, "events": events,
                         "remaining_hp": target.hp})
    _finish(state)
    return {"status": "resolved", "id": entry["id"], "damage_type": dtype,
            "chain": outcomes, "casting": casting, "targeting_adjudicated": True}


def resolve_delayed_attack(state, entry, actor, args, casting):
    """Acid Arrow: impact (including a miss splash) and one queued end-turn hit."""
    spec, = entry["effects"]
    if args.get("targets_confirmed") is not True:
        return {"status": "pending_targeting", "id": entry["id"],
                "reason": "Confirm the acid arrow target, range, and defensive reactions."}
    names = args.get("targets")
    if not isinstance(names, list) or len(names) != 1:
        raise ValueError("Exactly one target required")
    target = find_unit(state.party.combat, names[0])
    total = integer(args.get("hit_total"), "hit_total")
    natural = args.get("natural")
    if natural is not None and not 1 <= integer(natural, "natural") <= 20:
        raise ValueError("natural must be 1-20")
    level = cast_level(entry, args)
    extra = level - entry["level"]
    initial_dice = f"{spec['initial_dice_count'] + extra}d{spec['die']}"
    later_dice = f"{spec['delayed_dice_count'] + extra}d{spec['die']}"
    for field in ("initial_damage", "delayed_damage"):
        if args.get(field) is not None:
            integer(args[field], field)
    hit = resolve_attack(state, actor, target.ac, total, natural=natural)["hit"]
    if not hit and args.get("delayed_damage") is not None:
        raise ValueError("Missed Acid Arrow has no delayed damage")
    initial = args.get("initial_damage")
    if initial is None:
        initial = roll_damage(initial_dice, critical=(hit and natural == 20))
    later = args.get("delayed_damage") if hit else None
    if hit and later is None:
        later = roll_damage(later_dice)
    _spend(state, actor)
    events = _apply(state, actor, target, initial if hit else initial // 2, spec["damage_type"])
    deferred = None
    if hit:
        from engines.combat.persistent_effects import add_effect
        deferred = add_effect(state.party.combat, target, name=entry["name"], source=entry["id"],
                              caster=actor, rounds=1, expires_at="end",
                              triggers=[{"event": "turn_ended", "activation": "automatic",
                                         "conditions": {"always": True}, "usage": {"limit": 1},
                                         "effects": [{"op": "apply_damage", "damage_type": spec["damage_type"], "amount": later}]}])
    _finish(state)
    return {"status": "resolved", "id": entry["id"], "target": target.name, "hit": hit,
            "initial_damage": initial if hit else initial // 2, "immediate_events": events,
            "delayed": deferred, "casting": casting}
