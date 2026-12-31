"""Persistent, pre-declared reaction policies and non-speculative interrupt windows.

This module never guesses line of sight, ranges, spells known, or player rolls.
Windows must be opened *before* the triggering action mutates combat state.
"""
from __future__ import annotations

from uuid import uuid4
from state_manager import ReactionPolicy

TRIGGERS = frozenset({"spell_declared", "incoming_attack_hit", "leaves_reach", "incoming_damage"})
MODES = frozenset({"auto", "ask", "manual", "off"})


def find_character(state, name):
    found = [c for c in state.party.characters if c.matches_name(name)]
    if len(found) != 1:
        raise ValueError(f"Expected one player character named {name!r}")
    return found[0]


def set_reaction_policy(state, *, character_name, reaction, trigger=None,
                        mode=None, minimum_spell_level=None, prevent_hit=False, remove=False):
    """Replace one policy atomically and persist it; allow custom named reactions."""
    char = find_character(state, character_name)
    if not isinstance(reaction, str) or not reaction.strip():
        raise ValueError("Reaction name is required")
    if trigger not in TRIGGERS:
        raise ValueError("Valid trigger is required")
    if not remove and mode not in MODES:
        raise ValueError("Valid reaction mode is required")
    if minimum_spell_level is not None and (type(minimum_spell_level) is not int or not 0 <= minimum_spell_level <= 9):
        raise ValueError("Spell level must be 0 to 9")
    candidate = [p for p in char.reaction_policies
                 if not (p.reaction.casefold() == reaction.strip().casefold() and p.trigger == trigger)]
    if not remove:
        candidate.append(ReactionPolicy(reaction=reaction, trigger=trigger, mode=mode,
                                        minimum_spell_level=minimum_spell_level,
                                        prevent_hit=prevent_hit))
    char.reaction_policies = candidate
    state.save_party()
    return {"status": "removed" if remove else "configured", "character": char.name,
            "reaction": reaction.strip(), "trigger": trigger,
            "policies": [p.model_dump(exclude_none=True) for p in candidate]}


def list_reaction_policies(state, character_name):
    c = find_character(state, character_name)
    return {"character": c.name, "policies": [p.model_dump(exclude_none=True) for p in c.reaction_policies]}


def _reactor_unit(combat, character):
    return next((u for u in combat.order if u.is_player and u.name.casefold() == character.name.casefold()), None)


def open_reaction_window(state, *, trigger, actor, target=None, spell_level=None,
                         attack_total=None, natural=None, confirmed=False, action_context=None, action_key=None):
    """Only matching pre-declared policies create a pause; ignore off/manual ones.

    confirmed means the DM verified trigger, range, visibility and permission.
    `action_context` is an opaque summary for safe later continuation; no tool
    arguments are executed or trusted here.
    """
    combat = state.party.combat
    if not combat.active or not combat.order:
        raise ValueError("Combat is not active")
    if combat.pending_reaction:
        raise ValueError("A reaction is pending; resolve it first")
    if trigger not in TRIGGERS or not isinstance(actor, str) or not actor.strip():
        raise ValueError("Invalid reaction window trigger or actor")
    if spell_level is not None and (type(spell_level) is not int or not 0 <= spell_level <= 9):
        raise ValueError("Invalid declared spell level")
    if attack_total is not None and type(attack_total) is not int:
        raise ValueError("Attack total must be an integer")
    if natural is not None and (type(natural) is not int or not 1 <= natural <= 20):
        raise ValueError("Natural attack die must be 1-20")
    if action_context is not None and (not isinstance(action_context, str) or len(action_context) > 500):
        raise ValueError("Action context must be a concise string")
    candidates = []
    for char in state.party.characters:
        unit = _reactor_unit(combat, char)
        from engines.rules.status_effects import has_restriction
        if unit and has_restriction(unit, "no_reactions"):
            continue
        if not unit or unit.reaction_used or unit.hp <= 0 or set(unit.conditions) & {
            "incapacitated", "paralyzed", "petrified", "stunned", "unconscious"}:
            continue
        for policy in char.reaction_policies:
            if trigger == "spell_declared" and char.matches_name(actor):
                continue
            # Default player policy is adversarial spell countering. A player
            # does not interrupt an ally's cast unless they manually choose to.
            if trigger == "spell_declared" and any(c.matches_name(actor) for c in state.party.characters):
                continue
            if policy.trigger != trigger or policy.mode in {"off", "manual"}:
                continue
            if trigger == "leaves_reach" and policy.reaction.casefold() in {"opportunity attack", "opportunity_attack"}:
                from engines.combat.spell_status import has_restriction
                if has_restriction(unit, "no_opportunity_attacks"):
                    continue
            if target and trigger in {"incoming_attack_hit", "incoming_damage"} and not char.matches_name(target):
                continue
            if policy.minimum_spell_level is not None and (spell_level is None or spell_level < policy.minimum_spell_level):
                continue
            if (policy.mode == "auto" and policy.reaction.casefold() == "shield"
                    and policy.prevent_hit and trigger == "incoming_attack_hit"
                    and attack_total is not None and (natural == 20 or not unit.ac <= attack_total < unit.ac + 5)):
                continue
            candidates.append((char, unit, policy))
    if not candidates:
        return {"status": "no_reaction", "reason": "No eligible pre-declared reaction"}
    if not confirmed:
        return {"status": "confirmation_required", "reason": "DM must confirm range, visibility and reaction trigger"}
    # Only automatable Shield is executed. Any ambiguity is downgraded to ask.
    for char, unit, policy in candidates:
        if (policy.mode == "auto" and policy.reaction.casefold() == "shield"
                and trigger == "incoming_attack_hit" and policy.prevent_hit
                and natural != 20 and attack_total is not None and unit.ac <= attack_total < unit.ac + 5
                and not unit.effect_state.get("reaction_shield_ac_bonus")):
            unit.reaction_used = True
            unit.ac += 5
            unit.effect_state["reaction_shield_ac_bonus"] = 5
            state.save_party()
            return {"status": "auto_reaction", "reactor": char.name, "reaction": "Shield",
                    "ac": unit.ac, "outcome": "attack_blocked",
                    "note": "Shield AC bonus expires at the start of reactor's next turn; spell slot on honor system"}
    # An 'auto' policy for unsupported abilities becomes an explicit question.
    choices = [{"character": c.name, "reaction": p.reaction, "mode": p.mode}
               for c, _, p in candidates]
    window = {"id": str(uuid4()), "status": "awaiting_decision", "trigger": trigger,
              "actor": actor, "target": target, "spell_level": spell_level,
              "action_context": action_context, "action_key": action_key, "choices": choices,
              "round": combat.round_num, "turn_index": combat.turn_index}
    combat.pending_reaction = window
    state.save_party()
    return {"status": "reaction_prompt", "window": window}


def resolve_reaction_window(state, *, window_id, decision, character=None,
                            reaction=None, effect_outcome=None):
    """Persist a choice. 'use' waits for an explicit outcome before resumption."""
    combat = state.party.combat
    window = combat.pending_reaction
    if not window or window.get("id") != window_id:
        raise ValueError("No matching pending reaction window")
    if decision == "pass":
        if window.get("action_key"):
            combat.reaction_clearances.append({"key": window["action_key"], "result": "continue"})
            combat.reaction_clearances = combat.reaction_clearances[-12:]
        combat.pending_reaction = None
        state.save_party()
        return {"status": "resumed", "decision": "pass", "action_context": window.get("action_context")}
    if decision == "use":
        if window["status"] != "awaiting_decision":
            raise ValueError("Reaction already declared; finish its effect")
        if not character or not reaction:
            raise ValueError("Select character and reaction")
        if not any(x["character"].casefold() == character.casefold()
                   and x["reaction"].casefold() == reaction.casefold() for x in window["choices"]):
            raise ValueError("Reaction is not a pending eligible choice")
        unit = next((u for u in combat.order if u.is_player and u.name.casefold() == character.casefold()), None)
        if unit is None or unit.reaction_used:
            raise ValueError("Reaction is no longer available")
        unit.reaction_used = True
        window["status"] = "awaiting_effect_result"
        window["selected"] = {"character": character, "reaction": reaction}
        state.save_party()
        return {"status": "awaiting_effect_result", "reaction": reaction,
                "note": "Resolve reaction mechanics and player/monster rolls before resuming original action"}
    if decision == "finish":
        if window["status"] != "awaiting_effect_result" or effect_outcome not in {"cancel", "continue"}:
            raise ValueError("Finish requires a declared reaction and confirmed cancel/continue outcome")
        if window.get("action_key"):
            combat.reaction_clearances.append({"key": window["action_key"], "result": effect_outcome})
            combat.reaction_clearances = combat.reaction_clearances[-12:]
        combat.pending_reaction = None
        state.save_party()
        return {"status": "cancelled" if effect_outcome == "cancel" else "resumed",
                "reaction": window["selected"], "action_context": window.get("action_context"),
                "note": "Original action was not executed by the window; continue only if not cancelled"}
    raise ValueError("Invalid decision; use pass, use, or finish")
