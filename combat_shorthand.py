"""Parse optional player shorthand without bypassing encounter validation.

These slash commands expand into precise natural-language declarations sent to
our AI DM. They never directly mutate state, invent dice rolls, or claim success.
Use shell-like quoting (shlex) for names that include whitespace.
"""

import shlex


def expand_combat_shorthand(message: str) -> str:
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
        return message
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
