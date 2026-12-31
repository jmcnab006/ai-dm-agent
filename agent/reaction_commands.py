"""Deterministic player chat commands for persisted reaction policies."""
from __future__ import annotations
import shlex
from engines.combat.reactions import set_reaction_policy, list_reaction_policies

TRIGGER_ALIASES = {"spell": "spell_declared", "hit": "incoming_attack_hit",
                   "move": "leaves_reach", "damage": "incoming_damage"}


def run_reaction_command(state, text: str) -> str | None:
    """Commands: /reactions NAME; /reaction NAME REACTION MODE TRIGGER [min=N] [prevent_hit].

    Use quotes for multiword character/reaction names. /reaction remove NAME
    REACTION TRIGGER removes the saved policy.
    """
    if not text.lstrip().lower().startswith(("/reaction ", "/reactions ")):
        return None
    parts = shlex.split(text)
    if parts[0].lower() == "/reactions":
        if len(parts) != 2:
            raise ValueError('Usage: /reactions "Character Name"')
        result = list_reaction_policies(state, parts[1])
        if not result["policies"]:
            return f"{result['character']}: no predeclared reactions."
        lines = [f"{result['character']} reaction preferences:"]
        for policy in result["policies"]:
            lines.append(f"- {policy['reaction']}: {policy['mode']} when {policy['trigger']}")
        return "\n".join(lines)
    removing = len(parts) > 1 and parts[1].lower() == "remove"
    if removing:
        if len(parts) != 5:
            raise ValueError('Usage: /reaction remove NAME REACTION TRIGGER')
        _, _, character, reaction, trigger = parts
        mode = None
        extras = []
    else:
        if len(parts) < 5:
            raise ValueError('Usage: /reaction NAME REACTION auto|ask|manual|off TRIGGER [min=N] [prevent_hit]')
        _, character, reaction, mode, trigger, *extras = parts
    trigger = TRIGGER_ALIASES.get(trigger.lower(), trigger.lower())
    level = None
    prevent = False
    for item in extras:
        if item.startswith("min=") and item[4:].isdigit():
            level = int(item[4:])
        elif item == "prevent_hit":
            prevent = True
        else:
            raise ValueError(f"Unsupported reaction option: {item}")
    result = set_reaction_policy(state, character_name=character, reaction=reaction,
                                 trigger=trigger, mode=mode, minimum_spell_level=level,
                                 prevent_hit=prevent, remove=removing)
    return (f"{result['character']}: {result['reaction']} {result['status']} "
            f"for {result['trigger']}." + (f" Mode: {mode}." if not removing else ""))
