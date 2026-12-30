"""Translate player-reported inline dice totals into structured DM declarations.

Players speak naturally and supply optional ``key=value`` totals.  This
module does not execute actions or enforce player permissions; the DM and
combat engine decide how to resolve the declared results.
"""

# Inline totals are declarations embedded in otherwise ordinary player prose.
# A number after hit= is the COMPLETE attack roll, not damage or a d20 face.
# Parsing never rolls dice or changes state, and it does not attempt to parse
# arbitrary combat prose without both numbers.
import re

_INLINE_ROLL = re.compile(
    r'(?<![\w])(?P<key>initiative|init|save)\s*=\s*(?P<value>[+-]?\d+)(?![\w])', re.I
)
_INLINE_TOTAL = re.compile(r'(?<![\w])(?P<key>hit|damage)\s*=\s*(?P<value>[+-]?\d+)(?![\w])', re.I)
_INLINE_TYPE = re.compile(r'(?<![\w])(?:type|damage_type)\s*=\s*(?P<value>[a-z]+)(?![\w])', re.I)
_INLINE_CRIT = re.compile(r'(?<!\w)(?:crit|critical)\s*=\s*(?:true|yes|1)(?!\w)|(?<!\w)(?:critical hit|crit)(?![\w=])', re.I)
# Cast declarations are resolved against versioned spell metadata, not
# against hardcoded spell names. Non-catalog spells remain narrative-first.
_INLINE_SPELL_CAST = re.compile(r'\b(?:cast|casts|casting)\b', re.I)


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
    found = list(_INLINE_TOTAL.finditer(message))
    roll_fields = list(_INLINE_ROLL.finditer(message))
    if not found and roll_fields:
        if len(roll_fields) != 1:
            raise ValueError("Report one initiative or saving throw result per declaration")
        roll = roll_fields[0]
        key = roll.group("key").casefold()
        total = int(roll.group("value"))
        if key in {"initiative", "init"}:
            return (f"{message}\n[INLINE PLAYER INITIATIVE: reported_total={total}. "
                    "Use this as the player's total initiative; do not roll for them. "
                    "Start combat with player-reported initiative totals when needed.]")
        before = message[:roll.start()]
        abilities = [m.group(0).casefold() for m in re.finditer(
            r'\b(?:str|dex|con|int|wis|cha|strength|dexterity|constitution|intelligence|wisdom|charisma)\b', before, re.I
        )]
        ability = abilities[-1] if abilities else None
        return (f"{message}\n[INLINE PLAYER SAVE: ability={ability!r}; "
                f"reported_total={total}. This is a player-reported saving "
                "throw total; do not reroll. If the saving throw ability or "
                "character is unclear, ask for that information.]")
    if not found:
        return message
    if roll_fields:
        raise ValueError("Separate the attack from initiative or saving throw totals")
    numbers = {}
    for match in found:
        key = match.group('key').casefold()
        if key in numbers:
            raise ValueError(f"Multiple {key}= values; describe one attack at a time")
        numbers[key] = int(match.group('value'))
    # Only attack-roll weapon declarations use the paired hit= / damage= rule.
    # Spell hit/save requirements live with each spell's catalog definition.
    if _INLINE_SPELL_CAST.search(message):
        if 'damage' in numbers and numbers['damage'] < 0:
            raise ValueError('Damage must be nonnegative')
        from rules_catalog import find_spell_in_text
        spell = find_spell_in_text(message)
        if spell is None:
            return (f"{message}\n[INLINE PLAYER SPELL: no unambiguous catalog spell "
                    f"matched; reported_damage={numbers.get('damage')!r}; "
                    f"reported_attack_total={numbers.get('hit')!r}. "
                    "Honor the declared spell. Do not assume an attack roll "
                    "or saving throw and do not use player_attack.]")
        mechanics = spell['mechanics']
        attack = mechanics['attack_roll']
        save = mechanics['saving_throw']
        dtype_match = _INLINE_TYPE.search(message)
        dtype = (dtype_match.group('value').casefold() if dtype_match
                 else mechanics.get('damage_type'))
        target = None
        if state is not None:
            monsters = [c.name for c in state.party.combat.order if not c.is_player]
            target = _find_named_entity(message, monsters)
            if target is None and len(monsters) == 1:
                target = monsters[0]
        # Metadata governs the mechanical expectations. A player can still
        # describe an exception without the engine policing their story.
        outcome = (f"{message}\n[INLINE PLAYER SPELL: spell={spell['name']!r}; "
                   f"spell_id={spell['id']!r}; monster_target={target!r}; "
                   f"reported_total_damage={numbers.get('damage')!r}; "
                   f"reported_attack_total={numbers.get('hit')!r}; "
                   f"damage_type={dtype!r}; "
                   f"attack_roll_required={str(attack == 'spell').lower()}; "
                   f"saving_throw_required={str(save not in ('none', 'situational')).lower()}; "
                   f"save_ability={save!r}; "
                   f"automatic_hit={str(mechanics.get('automatic_hit', False)).lower()}; "
                   f"resolution={spell['resolution']!r}. "
                   "Use spell catalog mechanics and player-provided totals; "
                   "never reroll player dice or treat this as a weapon attack. "
                   "For executable catalog spell attacks, call catalog_action with hit_total "
                   "and damage when reported; it compares AC and applies damage once. "
                   "For catalog save effects, use catalog_action with save DC. "
                   "If damage was reported for an automatic "
                   "effect with one clear target, apply it once with its catalog "
                   "damage type through damage_monster, after checking special "
                   "defenses; do not apply damage a second time. "
                   "For a multi-projectile or manual spell, adjudicate declared "
                   "target allocation and exceptional effects narratively. "
                   "Do NOT use player_attack for this spell.]")
        return outcome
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
    # Match the formal name as well as the gameplay shorthand, but always
    # return the canonical short identifier used by tools and combat state.
    spoken_attacker = _find_named_entity(
        message, [alias for c in characters for alias in {c.name, c.full_name}]
    )
    actor = next((c for c in characters if c.matches_name(spoken_attacker)), None) if spoken_attacker else None
    attacker = actor.name if actor else None
    # Remove matched attacker text so names shared by a player and monster do not
    # incorrectly designate the player as the target.
    target_text = message
    if spoken_attacker:
        target_text = re.sub(r'(?<!\w)' + re.escape(spoken_attacker) + r'(?!\w)', '', message, count=1, flags=re.I)
    monsters = [c.name for c in combatants if not c.is_player]
    target = _find_named_entity(target_text, monsters)
    # A single hostile participant removes ambiguity from 'a zombie', but
    # multiple zombies must be distinguished before changing state.
    if target is None and len(monsters) == 1 and re.search(r'\b(?:attack|attacks|hit|hits|strike|strikes|stab|stabs)\b', message, re.I):
        target = monsters[0]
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
