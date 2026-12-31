"""Explicit in-game exploration time; no wall-clock timers or dialogue cost."""
from __future__ import annotations

from engines.combat.persistent_effects import remove_effect_stats, expire_character_concentration

# These are defaults for declared activities, not claims about all travel/searches.
DEFAULT_SECONDS = {"search": 600, "investigate": 600, "travel": 60,
                   "move": 60, "interact": 60, "dialogue": 0}


def advance_exploration(state, *, activity: str, seconds: int | None = None) -> dict:
    if state.party.combat.active:
        raise ValueError("Exploration time cannot advance during combat")
    if activity not in DEFAULT_SECONDS:
        raise ValueError("Unsupported exploration activity")
    if seconds is None:
        seconds = DEFAULT_SECONDS[activity]
    if type(seconds) is not int or not 0 <= seconds <= 86400:
        raise ValueError("Exploration advancement must be 0-86400 whole seconds")
    if activity == "dialogue" and seconds != 0:
        raise ValueError("Ordinary dialogue is free; choose interact for time-consuming negotiation")
    # Drop expired spell effects before updating the persistent sheets. The
    # effect instances own their exact reversible stat changes.
    ending = state.party.exploration_seconds + seconds
    expired = []
    for character in state.party.characters:
        active = character.effect_state.get("active_effects", [])
        for effect in list(active):
            expiry = effect.get("expires_at_seconds")
            if expiry is not None and expiry <= ending:
                active.remove(effect)
                remove_effect_stats(character, effect)
                expired.append({"character": character.name, "effect": effect["name"], "id": effect["id"]})
    state.party.exploration_seconds = ending
    # If the last child of a concentration spell expires, free the caster.
    for caster in state.party.characters:
        if not caster.concentration:
            continue
        group = caster.concentration.get("instance_id")
        if group and not any(e.get("concentration") and e.get("group_id") == group
                             for c in state.party.characters for e in c.effect_state.get("active_effects", [])):
            caster.concentration = None
    expire_character_concentration(state.party)
    from engines.rules.object_effects import expire_objects
    objects = expire_objects(state)
    state.save_party()
    return {"status": "ok", **objects, "activity": activity, "advanced_seconds": seconds,
            "elapsed_seconds": ending, "expired": expired}
