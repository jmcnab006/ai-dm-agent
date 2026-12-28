"""Parse optional player shorthand without bypassing encounter validation.

These slash commands expand into precise natural-language declarations sent to
our AI DM. They never directly mutate state, invent dice rolls, or claim success.
Use shell-like quoting (shlex) for names that include whitespace.
"""

import shlex


def expand_combat_shorthand(message: str, state=None) -> str:
    """Return a structured player declaration, or leave ordinary prose alone.

    /hit TARGET DAMAGE TYPE [crit]
    /save CHARACTER ABILITY TOTAL
    /init NAME=TOTAL [NAME=TOTAL ...]  (quote names with spaces)
    /endturn
    /cast CASTER SPELL TARGETS SAVE_ABILITY DAMAGE_DICE DAMAGE_TYPE [half]
      TARGETS is a comma-separated list (quote when containing spaces).

    The /cast shorthand provides declared spell parameters, but the model and
    engine still must validate eligibility and spell effects. Its damage dice
    must be explicitly supplied rather than guessed from a spell name.
    """
    if not message.strip().startswith("/"):
        return expand_inline_combat(message, state)
    try:
        parts = shlex.split(message)
    except ValueError as exc:
        raise ValueError(f"Unbalanced quotes: {exc}") from exc
    if not parts:
        return message
    command, *args = parts
    command = command.casefold()
    if command == "/hit":
        if len(args) not in {3, 4} or (len(args) == 4 and args[3].casefold() not in {"crit", "critical"}):
            raise ValueError('Usage: /hit "Zombie 1" 12 slashing [crit]')
        target, value, dtype = args[:3]
        if not value.isdecimal():
            raise ValueError("Damage must be a nonnegative integer")
        critical = len(args) == 4
        return (f"Player reports a confirmed hit against {target!r}, {int(value)} "
                f"damage of type {dtype.casefold()}, critical={str(critical).lower()}. "
                "Use damage_monster; do not roll another attack or double damage.")
    if command == "/save":
        if len(args) != 3 or args[1].casefold() not in {"str", "dex", "con", "int", "wis", "cha"}:
            raise ValueError('Usage: /save "Valen" dex 16')
        try:
            total = int(args[2])
        except ValueError as exc:
            raise ValueError("Save total must be an integer") from exc
        return (f"Player reports {args[0]!r} {args[1].casefold().upper()} "
                f"saving throw TOTAL {total}; use this result, do not roll for player.")
    if command == "/init":
        if not args:
            raise ValueError('Usage: /init "Valen"=14 "Lyra"=18')
        results = []
        for arg in args:
            name, sep, value = arg.rpartition("=")
            if not sep or not name.strip():
                raise ValueError('Usage: /init "Valen"=14 "Lyra"=18')
            try:
                total = int(value)
            except ValueError as exc:
                raise ValueError("Initiative totals must be integers") from exc
            results.append(f"{name.strip()!r}: {total}")
        return "Player-reported initiative totals (do not roll for players): " + ", ".join(results)
    if command == "/endturn":
        if args:
            raise ValueError("Usage: /endturn")
        return "The player ends their turn; proceed with the next combatant using next_turn."
    if command == "/cast":
        if len(args) not in {6, 7} or (len(args) == 7 and args[6].casefold() != "half"):
            raise ValueError('Usage: /cast "Lyra" "Burning Hands" "Zombie 1,Zombie 2" dex 3d6 fire [half]')
        caster, spell, target_text, ability, dice, damage_type = args[:6]
        if ability.casefold() not in {"str", "dex", "con", "int", "wis", "cha"}:
            raise ValueError("Save ability must be str, dex, con, int, wis, or cha")
        targets = [name.strip() for name in target_text.split(",")]
        if not all(targets):
            raise ValueError("One or more spell targets are blank")
        return (f"Player declares {caster!r} casts {spell!r}, targets={targets!r}, "
                f"save_ability={ability.casefold()}, damage_dice={dice!r}, "
                f"damage_type={damage_type.casefold()!r}, half_on_success={str(len(args)==7).lower()}. "
                "Use the character's spell_save_dc and roll monster saves via combat_event spell. "
                "Confirm range, resources and spell-specific rules; no player saves invented.")
    return message


# Inline totals are declarations embedded in otherwise ordinary player prose.
# A number after hit= is the COMPLETE attack roll, not damage or a d20 face.
# Parsing never rolls dice or changes state, and it does not attempt to parse
# arbitrary combat prose without both numbers.
import re

_INLINE_TOTAL = re.compile(r'(?<![\w])(?P<key>hit|damage)\s*=\s*(?P<value>[+-]?\d+)(?![\w])', re.I)
_INLINE_TYPE = re.compile(r'(?<![\w])(?:type|damage_type)\s*=\s*(?P<value>[a-z]+)(?![\w])', re.I)
_INLINE_CRIT = re.compile(r'(?<!\w)(?:crit|critical)\s*=\s*(?:true|yes|1)(?!\w)|(?<!\w)(?:critical hit|crit)(?![\w=])', re.I)


def _find_named_entity(text: str, names: list[str]) -> str | None:
    """Match a roster name as whole words, preferring the longest name.

    This handles 'Zombie 1' before 'Zombie' and leaves synonyms, pronouns,
    and ambiguous unnamed targets to the conversational DM.
    """
    for name in sorted(names, key=len, reverse=True):
        if re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text, re.I):
            return name
    return None


def _declared_weapon(text: str, inventory: list) -> str | None:
    """Resolve an explicitly named item or the sole equipped weapon.

    Name matching uses the catalog, so a declared standard weapon may be
    accepted even if absent from the sheet. It does not guess the weapon when
    multiple equipped entries exist.
    """
    from inventory import catalog
    definitions = catalog()
    # 'with her dagger' and 'using a longsword' are supported, as are
    # direct matches of a listed inventory item in narrative prose.
    explicit = re.search(r'\b(?:with|using|wielding)\s+(?:(?:his|her|their|my|a|an|the)\s+)?([a-z][\w\s\-\']*?)\s*(?=\s+(?:hit\s*=|damage\s*=)|[,.!?;]|$)', text, re.I)
    if explicit:
        candidate = explicit.group(1).strip()
        # Remove generic fillers at the end without corrupting multiword names.
        candidate = re.sub(r'\s+(?:and|then)$', '', candidate, flags=re.I)
        if candidate:
            return candidate
    for entry in sorted(inventory, key=lambda x: len(x.name), reverse=True):
        if re.search(r'(?<!\w)' + re.escape(entry.name) + r'(?!\w)', text, re.I):
            return entry.name
    equipped = [x for x in inventory if x.equipped and
                (definitions.get(x.name) is None or definitions.get(x.name).category == "weapon")]
    if len(equipped) == 1:
        return equipped[0].name
    return None


def expand_inline_combat(message: str, state=None) -> str:
    """Expand `Lyra attacks Zombie 1 ... hit=12 damage=7` into a tool request.

    A complete attack declaration must give both hit and damage exactly once.
    The system never treats hit=12 as twelve damage. Explicit weapon damage
    type wins; otherwise use catalog data. The DM receives both the original
    story text and a precise, optional tool call for deterministic resolution.
    """
    if message.lstrip().startswith('/'):
        return message
    found = list(_INLINE_TOTAL.finditer(message))
    if not found:
        return message
    numbers = {}
    for match in found:
        key = match.group('key').casefold()
        if key in numbers:
            raise ValueError(f"Multiple {key}= values; describe one attack at a time")
        numbers[key] = int(match.group('value'))
    if set(numbers) != {'hit', 'damage'}:
        raise ValueError('Inline attack requires both hit=TOTAL and damage=AMOUNT')
    if numbers['damage'] < 0:
        raise ValueError('Damage must be nonnegative')
    if state is None:
        return (f"{message}\n[Player-reported attack: hit_total={numbers['hit']}, "
                f"damage={numbers['damage']}, critical={str(bool(_INLINE_CRIT.search(message))).lower()}. "
                "This is an attack-roll TOTAL, not automatically a hit; compare to target AC. "
                "Use player_attack to resolve without rerolling.]")

    characters = state.party.characters
    combatants = state.party.combat.order
    attacker = _find_named_entity(message, [c.name for c in characters])
    # Remove matched attacker text so names shared by a player and monster do not
    # incorrectly designate the player as the target.
    target_text = message
    if attacker:
        target_text = re.sub(r'(?<!\w)' + re.escape(attacker) + r'(?!\w)', '', message, count=1, flags=re.I)
    monsters = [c.name for c in combatants if not c.is_player]
    target = _find_named_entity(target_text, monsters)
    # A single hostile participant removes ambiguity from 'a zombie', but
    # multiple zombies must be distinguished before changing state.
    if target is None and len(monsters) == 1 and re.search(r'\b(?:attack|attacks|hit|hits|strike|strikes|stab|stabs)\b', message, re.I):
        target = monsters[0]
    actor = next((c for c in characters if c.name == attacker), None)
    weapon = _declared_weapon(message, actor.inventory) if actor else None
    from inventory import catalog
    definition = catalog().get(weapon) if weapon else None
    dtype = _INLINE_TYPE.search(message)
    damage_type = dtype.group('value').casefold() if dtype else (
        definition.damage.get('damage_type') if definition and definition.damage else None
    )
    critical = bool(_INLINE_CRIT.search(message))
    statement = (f"{message}\n[INLINE PLAYER ATTACK: attacker={attacker!r}; "
                 f"monster_target={target!r}; weapon={weapon!r}; "
                 f"attack_total={numbers['hit']}; damage={numbers['damage']}; "
                 f"damage_type={damage_type!r}; critical={str(critical).lower()}. "
                 "hit= is the complete attack roll, NOT a confirmed hit. "
                 "Call player_attack with these fields exactly; it compares target AC, "
                 "resolves defenses, and records damage on success. "
                 "Do not roll for the player or call damage_monster separately. "
                 "If attacker or target is unresolved, ask for identification instead.]")
    return statement
