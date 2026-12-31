"""Common attack and action status boundary for catalog and legacy handlers.

Player-provided attack totals already contain their status dice; the DM rolls
NPC status dice here. Natural 1 and 20 take precedence over numeric AC.
This module does not invent positioning, line of sight, or player dice.
"""
from __future__ import annotations

from engines.rules.status_effects import action_allowed, roll_modifier


def preflight_action(actor, kind="action") -> None:
    """Check persistent restrictions before any action is committed."""
    if actor is None:
        return
    action_allowed(actor, kind)
    if actor.hp <= 0 or any(c in {"incapacitated", "paralyzed", "petrified", "stunned", "unconscious"}
                              for c in actor.conditions):
        raise ValueError("Combatant cannot act while incapacitated or defeated")


def resolve_attack(actor, target_ac: int, total: int, *, natural: int | None = None,
                   check_action: bool = False) -> dict:
    """Resolve a single attack roll through the common StatusEffect contract.

    `total` is the pre-status attack total. Players report the final total,
    including Bane or similar dice; an extra player penalty is never rolled.
    """
    if type(total) is not int or type(target_ac) is not int:
        raise ValueError("Attack total and AC must be integers")
    if natural is not None and (type(natural) is not int or not 1 <= natural <= 20):
        raise ValueError("Natural d20 result must be 1-20")
    if check_action:
        preflight_action(actor)
    adjustment = (roll_modifier(actor, "attack_roll", reported_total=total)
                  if actor is not None else {"total": total, "breakdown": []})
    adjusted = adjustment["total"]
    return {"total": adjusted, "target_ac": target_ac,
            "hit": natural == 20 or (natural != 1 and adjusted >= target_ac),
            "critical": natural == 20,
            "status_modifiers": adjustment["breakdown"],
            "player_report_includes_modifiers": bool(actor and actor.is_player)}
