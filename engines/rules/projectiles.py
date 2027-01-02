"""Atomic, catalog-driven projectile allocation for combat spells.

This module does not resolve geometry, line of sight, range or reactions. The
DM must explicitly confirm a chosen allocation. Each projectile is its own
attack and damage instance, including attacks aimed at the same combatant.
"""
from __future__ import annotations

from combat_engine import roll_damage
from combat_events import find_unit, spend_budget
from effect_handlers import MechanicalContext, execute_effects


def _strict_int(value, name, minimum=None):
    if type(value) is not int or (minimum is not None and value < minimum):
        raise ValueError(f"{name} must be an integer" + (f" >= {minimum}" if minimum is not None else ""))
    return value


def projectile_count(spec: dict, entry: dict, caster, slot_level: int | None) -> int:
    count = _strict_int(spec.get("count"), "projectile count", 1)
    if entry["level"] == 0:
        level = caster.level if caster is not None else None
        if level is None:
            raise ValueError("Caster level is required for cantrip beam count")
        for threshold, number in sorted(((int(k), v) for k, v in spec.get("count_by_character_level", {}).items())):
            if level >= threshold:
                count = _strict_int(number, "scaled projectile count", 1)
    else:
        actual = slot_level if slot_level is not None else entry["level"]
        count += (actual - entry["level"]) * _strict_int(spec.get("extra_per_slot", 0), "extra_per_slot", 0)
    if not 1 <= count <= 30:
        raise ValueError("Unsupported projectile count")
    return count


def resolve_projectiles(state, entry: dict, actor, caster, args: dict, casting=None) -> dict:
    """Prevalidate all projectiles before any attack or HP change.

    Roll totals and damage totals are reported by players. The engine may
    roll unspecified damage; it never rolls a player's attack. For simultaneous
    magic darts each projectile keeps a separate damage event, though defenses
    and reactions must already have been adjudicated by the DM.
    """
    combat = state.party.combat
    spec, = entry["effects"]
    from effect_handlers import validate_effects
    validate_effects(entry["effects"])
    slots = args.get("slot_level")
    if slots is not None:
        _strict_int(slots, "slot_level", 1)
        if entry["level"] == 0 or not entry["level"] <= slots <= 9:
            raise ValueError("Invalid spell slot level")
    expected = projectile_count(spec, entry, caster, slots)
    if args.get("targets_confirmed") is not True:
        return {"status": "pending_targeting", "id": entry["id"], "projectile_count": expected,
                "reason": "DM must confirm targets, range, line of sight and any reactions before resolution."}
    if not actor.is_player:
        if combat.order[combat.turn_index] is not actor or actor.hp <= 0 or actor.action_used:
            raise ValueError("Monster cannot cast outside its active action")
    projectiles = args.get("projectiles")
    if not isinstance(projectiles, list) or len(projectiles) != expected:
        raise ValueError(f"Exactly {expected} projectile records are required")
    automatic = spec.get("automatic_hit", False)
    resolved = []
    for idx, record in enumerate(projectiles, 1):
        if not isinstance(record, dict) or not record or set(record) - {"target", "hit_total", "natural", "damage", "blocked"}:
            raise ValueError(f"Invalid projectile {idx} fields")
        name = record.get("target")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Every projectile must name its target")
        unit = find_unit(combat, name)
        if automatic:
            if "hit_total" in record or "natural" in record:
                raise ValueError("Automatic projectiles cannot report attack rolls")
        elif type(record.get("hit_total")) is not int:
            raise ValueError(f"Projectile {idx} requires player-reported hit_total")
        nat = record.get("natural")
        if nat is not None and (type(nat) is not int or not 1 <= nat <= 20):
            raise ValueError("natural must be a d20 face 1-20")
        if "damage" in record:
            _strict_int(record["damage"], "projectile damage", 0)
        if "blocked" in record and type(record["blocked"]) is not bool:
            raise ValueError("blocked must be boolean")
        if "blocked" in record and not automatic:
            raise ValueError("blocked override is only available for automatic-hit projectiles")
        resolved.append((unit, record))
    from engines.rules.action_resolution import preflight_action, resolve_attack
    preflight_action(actor)
    # Optional legacy target list must agree with the exact allocation, but a
    # repeated target does not become a duplicate error.
    listed = args.get("targets")
    if listed is not None and (not isinstance(listed, list) or listed != [r[1]["target"] for r in resolved]):
        raise ValueError("targets must match the ordered projectile allocation")
    if not actor.is_player:
        spend_budget(combat, actor, "action")
    results = []
    for idx, (target, record) in enumerate(resolved, 1):
        total = record.get("hit_total")
        natural = record.get("natural")
        blocked = record.get("blocked", False)
        outcome = None if automatic else resolve_attack(state, actor, target.ac, total, natural=natural)
        hit = not blocked and (automatic or outcome["hit"])
        damage = None
        events = []
        if hit:
            # A reported total is authoritative; otherwise roll independently
            # for each projectile. Natural 20 doubles dice, not flat bonuses.
            if "damage" in record:
                damage = record["damage"]
            else:
                damage = roll_damage(spec["dice"], critical=(natural == 20 and not automatic))
            ctx = MechanicalContext(state=state, actor=actor, target=target, values={"damage": damage})
            execute_effects(ctx, [{"op": "apply_damage", "damage_type": spec["damage_type"],
                                   "critical": (natural == 20 and not automatic)}])
            events = ctx.events
        results.append({"index": idx, "target": target.name, "hit": hit,
                        "attack_total": total, "target_ac": target.ac,
                        "status_modifiers": outcome["status_modifiers"] if outcome else [],
                        "blocked": blocked, "rolled_damage": damage,
                        "remaining_hp": target.hp, "events": events})
    for unit in combat.order:
        if unit.is_player:
            sheet = next((c for c in state.party.characters if c.matches_name(unit.name)), None)
            if sheet:
                sheet.hp = unit.hp
    state.save_party()
    return {"status": "resolved", "kind": "spell", "id": entry["id"],
            "actor": actor.name, "projectile_count": expected, "projectiles": results,
            "casting": casting, "targeting_adjudicated": True,
            "limits": "DM confirms range, sight, area geometry and reactions; slot consumption remains player-declared"}
