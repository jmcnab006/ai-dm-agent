"""Apply explicit in-line draw/stow declarations to player equipment state.

This is bookkeeping, not a permission check: unfamiliar items can be added by
inventory.resolve_item_action, exactly like a player's other item declarations.
A parsed sentence changes equipment once; the DM receives a record of the
applied change and must not repeat the inventory tool operation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from inventory import resolve_item_action


# Find actions only after an explicit character name. No first-person guesses or
# speculative pronoun resolution; the narrative DM handles ambiguous input.
_VERB = re.compile(r"\b(?P<verb>draws?|equips?|stows?|unequips?|sheathes?|sheaths?)\b", re.I)
_ITEM = re.compile(
    r"\s+(?:(?:his|her|their|my|a|an|the)\s+)?"
    r"(?P<item>[\w][\w' -]*?)"
    r"(?=\s+(?:and|then|to|before|after|while)\b|\s*[.,;!?]|\s+hit\s*=|\s+damage\s*=|$)",
    re.I,
)
_NON_ITEMS = {'attention', 'breath', 'conclusion', 'line', 'picture', 'map'}


@dataclass(frozen=True)
class EquipmentDeclaration:
    character_name: str
    item_name: str
    operation: str


def parse_inline_equipment(message: str, state) -> EquipmentDeclaration | None:
    """Read one unambiguous character + verb + item declaration from prose.

    Examples: 'Lyra draws her dagger', 'Valen stows his longsword'.
    Ignore slash commands, general storytelling and ambiguous multiple actions.
    """
    if not message or message.lstrip().startswith('/'):
        return None
    # Multiple equipment verbs may refer to different items or ordering.
    # Leave compound updates to the AI instead of applying only half.
    if len(list(_VERB.finditer(message))) > 1:
        return None
    characters = state.party.characters
    matches = []
    for character in characters:
        # Require the actor's name immediately before the action, optionally
        # separated by an adverb (e.g. 'Lyra quickly draws her dagger').
        names = {character.name, character.full_name}
        actor = re.compile(
            r'(?<!\w)(?:' + '|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True))
            + r')\s+(?:(?:quickly|slowly|carefully)\s+)?', re.I
        )
        for prefix in actor.finditer(message):
            verb = _VERB.match(message, prefix.end())
            if not verb:
                continue
            obj = _ITEM.match(message, verb.end())
            if not obj:
                continue
            item = obj.group('item').strip()
            if not item or item.casefold() in _NON_ITEMS:
                continue
            operation = 'unequip' if verb.group('verb').casefold().startswith(('stow', 'unequip', 'sheath')) else 'equip'
            matches.append(EquipmentDeclaration(character.name, item, operation))
    # No guessing in a compound declaration; let the DM clarify it.
    return matches[0] if len(matches) == 1 else None


def apply_inline_equipment(message: str, state) -> str | None:
    """Apply the declared equipment change and return text for the DM prompt.

    Returns None when no safe action can be parsed. The inventory service
    handles automatic registration of an unlisted player-declared item and
    persists the changed state through GameState.save_party().
    """
    declaration = parse_inline_equipment(message, state)
    if declaration is None:
        return None
    result = resolve_item_action(state, {
        'operation': declaration.operation,
        'character_name': declaration.character_name,
        'item': declaration.item_name,
    })
    return (f'[EQUIPMENT ALREADY UPDATED: {declaration.character_name!r} '
            f'{declaration.operation} {declaration.item_name!r}; '
            f'equipped={str(result["equipped"]).lower()}. '
            'Do not call item_action again for this equipment change.]')
