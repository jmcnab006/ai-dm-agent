"""Typed, catalog-sourced statuses. No implicit grants from narrative text."""

def active_effects(unit):
    return unit.effect_state.get("active_effects", [])


def has_restriction(unit, restriction):
    return any(effect.get("restriction") == restriction for effect in active_effects(unit))


def skill_effects(unit, *, skill, inside_aura=False):
    """Expose player-rolled and constant skill bonuses; DM verifies aura membership."""
    if not isinstance(skill, str):
        raise ValueError("skill must be a string")
    wanted = skill.casefold().replace("_", " ")
    result = []
    for effect in active_effects(unit):
        if effect.get("capability") == "skill_check_d4" and str(effect.get("choice", "")).casefold() == wanted:
            result.append({"dice": "1d4", "source": effect["name"], "player_reports_roll": False})
        if inside_aura and effect.get("capability") == "pass_without_trace_aura_30ft" and wanted == "stealth":
            result.append({"bonus": effect.get("skill_bonus", 0), "source": effect["name"]})
    return result


def consume_restriction(unit, name):
    """Use a one-attack rider only on an attack that actually starts."""
    from engines.combat.persistent_effects import remove_effect_stats
    for effect in list(active_effects(unit)):
        if effect.get("restriction") == name:
            active_effects(unit).remove(effect)
            remove_effect_stats(unit, effect)
            return effect["name"]
    return None


def capabilities(unit):
    """Expose typed capabilities for DM ruling and future skill/movement hooks."""
    return [{"capability": effect["capability"], "choice": effect.get("choice"),
             "skill_bonus": effect.get("skill_bonus", 0), "note": effect.get("dm_note")}
            for effect in active_effects(unit) if effect.get("capability")]
