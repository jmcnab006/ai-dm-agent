"""Advisory SRD casting requirements and reproducible healing formulas.

The player's declared spell slot and access to components are trusted. This
module exposes missing information to the DM; it never spends slots or items.
"""
from __future__ import annotations

import re
from typing import Any
from combat_engine import roll_damage

CLASS_ABILITY = {
    "bard": "cha", "cleric": "wis", "druid": "wis", "paladin": "cha",
    "ranger": "wis", "sorcerer": "cha", "warlock": "cha", "wizard": "int",
}
ABILITY_INDEX = {"str": 0, "dex": 1, "con": 2, "int": 3, "wis": 4, "cha": 5}
FOCUS_NAMES = ("arcane focus", "druidic focus", "holy symbol", "component pouch")


def caster_modifier(sheet: Any, override: str | None = None) -> int | None:
    """Never fabricate a modifier when the sheet has no ability scores."""
    if sheet is None or sheet.ability_scores is None:
        return None
    ability = override or sheet.spellcasting_ability or CLASS_ABILITY.get(sheet.class_name.casefold())
    if ability not in ABILITY_INDEX:
        return None
    return (sheet.ability_scores[ABILITY_INDEX[ability]] - 10) // 2


def casting_requirements(entry: dict, sheet: Any, *, slot_level: int | None = None,
                         components_confirmed: bool = False) -> dict:
    """Provide non-authorizing component/slot information for one declaration.

    An accessible focus/pouch may stand in for no-cost, unconsumed M; it never
    replaces V/S or costly/consumed materials. Even with a focus, the caster
    must satisfy somatic requirements normally; the engine does not invent
    hand availability or silence status.
    """
    details = entry.get("component_details") or {}
    components = entry.get("components", "")
    material = bool(details.get("material", False))
    material_text = details.get("material_text", "")
    costly = details.get("material_cost_gp") is not None
    consumed = bool(details.get("material_consumed", False))
    # Fail safely if imported metadata omits the numerical cost but text says
    # a gp price or consumption. Do not mistake freely replaceable components.
    if material and material_text:
        costly = costly or bool(re.search(r"\b[\d,]+\s*(?:\+\s*)?GP\b", material_text, re.I))
        consumed = consumed or bool(re.search(r"\bconsum(?:e|es|ed)\b", material_text, re.I))
    inventory = getattr(sheet, "inventory", ()) if sheet else ()
    owned = {re.sub(r"[^a-z0-9]", "", i.name.casefold()) for i in inventory}
    focus = any(re.sub(r"[^a-z0-9]", "", name) in owned for name in FOCUS_NAMES)
    # "holy symbol" and arcane focus are class-limited in the SRD; without
    # detailed class/focus checks we report it as a candidate, not clearance.
    needs_confirmation = material and (costly or consumed or not focus)
    return {
        "declared_slot_level": slot_level,
        "slot_tracking": "player_declaration",
        "components": components,
        "verbal": bool(details.get("verbal", "V" in components.split(","))),
        "somatic": bool(details.get("somatic", "S" in components.split(","))),
        "material": material,
        "material_text": material_text,
        "material_cost_gp": details.get("material_cost_gp"),
        "material_consumed": consumed,
        "focus_or_pouch_candidate": focus,
        "components_confirmed": components_confirmed,
        "needs_component_confirmation": bool(needs_confirmation and not components_confirmed),
        "note": "Player confirms components, suitable focus, hands, speech, and slots; no resources were deducted.",
    }


def healing_total(spec: dict, *, level: int, slot_level: int | None,
                  modifier: int | None, declared: int | None = None) -> tuple[int, str]:
    """One roll shared across targets; use reported player total when supplied."""
    if declared is not None:
        if type(declared) is not int or declared < 0:
            raise ValueError("healing must be a nonnegative integer")
        return declared, "declared"
    if modifier is None:
        raise ValueError("Spellcasting ability scores or player-declared healing total required")
    if spec.get("kind") != "dice_plus_modifier":
        raise ValueError("Unsupported healing formula")
    slot = slot_level if slot_level is not None else level
    count = spec["base_dice"] + (slot - level) * spec.get("per_slot_dice", 0)
    size = spec["die_size"]
    if type(count) is not int or not 1 <= count <= 99 or type(size) is not int or not 2 <= size <= 100:
        raise ValueError("Invalid healing dice")
    return max(0, roll_damage(f"{count}d{size}") + modifier), "rolled"
