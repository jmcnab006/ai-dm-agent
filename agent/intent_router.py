"""Deterministic, conservative engine/phase selection from state and player text.

Intent classification is a *context hint*, not an authority for changing state.
A complex declaration may legitimately require more than one engine.
"""
from engines.rules.adjudication import AdjudicationRequest
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Intent:
    engines: frozenset[str]
    phase: str


class IntentRouter:
    """Prefer explicit state over speculative keyword classification."""

    def route(self, message: str, state) -> Intent:
        text = message.casefold()
        combat = state.party.combat
        if combat.active:
            active = combat.order[combat.turn_index] if combat.order else None
            phase = "monster_turn" if active is not None and not active.is_player else "player_turn"
            return Intent(frozenset({"narrative", "rules", "combat"}), phase)

        engines = {"narrative"}
        if state.party.pending_for(AdjudicationRequest) is not None:
            engines.add("rules")
        # Searching, checks and saves use the shared rules resolver in any phase.
        if re.search(r"\b(?:check|checks|search|searches|investigate|investigates|inspect|inspects|perception|stealth|athletics|acrobatics|persuasion|insight|save|saving throw)\b", text):
            engines.add("rules")
        if re.search(r"\b(?:attack|attacks|strike|strikes|initiative|combat|fight|cast|casts|spell|shoot|saving throw)\b|(?<!\w)(?:init|hit|damage|save)\s*=", text):
            engines.update({"rules", "combat"})
        # A player may describe taking or giving objects without ever using
        # the word "inventory". Include rules instructions for such actions;
        # actual item names and quantities still come from the player's words
        # and catalog, never from this routing vocabulary.
        if re.search(
            r"\b(?:item|items|equip|stow|draw|draws|weapon|ability|check|save|heal|potion|"
            r"inventory|gold|currency|use|search|inspect|examine|describe|what is|"
            r"take|takes|took|taken|taking|grab|grabs|grabbed|pick|picks|picked|"
            r"pickup|collect|collects|collected|loot|loots|looted|receive|receives|"
            r"received|obtain|obtains|buy|buys|bought|purchase|purchases|"
            r"drop|drops|dropped|discard|discards|give|gives|gave|hand|hands|"
            r"carry|carries|carried|stash|stashes|sell|sells|sold)\b",
            text,
        ):
            engines.add("rules")
        # A pending encounter requires combat tools even when the player's
        # wording is ordinary travel or social negotiation.
        node = getattr(state, "active_node", None)
        if node is not None and node.monsters and state.party.current_node not in state.party.resolved_encounter_nodes:
            engines.add("combat")
        phase = "initiative" if "combat" in engines and re.search(r"\b(?:initiative)\b|(?<!\w)init\s*=", text) else "exploration"
        if re.search(r"\b(?:talk|speak|negotiate|persuade|convince|ask|conversation)\b", text):
            phase = "dialogue" if "combat" not in engines else phase
        return Intent(frozenset(engines), phase)
