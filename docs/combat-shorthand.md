# Combat shorthand and spell save DC

## Character sheets

Add an optional integer `spell_save_dc` to a spellcaster in `data/party.json`:

```json
{"name":"Lyra","class":"Wizard","level":4,"hp":24,"max_hp":24,"ac":12,"speed":30,"spell_save_dc":14,"perception":12,"inventory":[]}
```

This is the **total spell saving throw DC**; it is not an attack bonus. It is optional for noncasters. If omitted and a spell requires a save DC, the AI must ask for it. A conflicting DC supplied in an AI tool call is rejected. When a player casts a supported save-based spell against monsters, monster saves are automatically rolled by the engine. **Player saving throws remain player-reported.**

## Inline roll declarations

Use ordinary narration with `key=value` totals. There are no slash combat
shortcuts; the AI Dungeon Master accepts your natural-language declarations.

| Input | Meaning |
| --- | --- |
| `Lyra attacks Zombie 1 with her dagger hit=12 damage=7` | Player attack-roll TOTAL 12 and reported damage 7 |
| `Valen swings at Zombie 1 hit=20 damage=14 crit` | Critical attack; damage already includes extra dice |
| `Lyra initiative=14` | Player-reported initiative total 14 |
| `Valen con save=16` | Player-reported Constitution saving throw total 16 |
| `Lyra casts Magic Missile at Zombie 1 damage=11` | Spell declaration; catalog decides whether a roll is needed |
| `I end my turn` | Ordinary narration; DM advances combat when appropriate |

Attack, save, and initiative totals are player declarations, not dice rolled by
the AI. For monster rolls, saving throw requirements, and spell damage, use the
available rules catalog and deterministic engine. You can also report roll
results in ordinary English without any shorthand.

## Critical hits

Missing `critical` on `damage_monster` is treated as `false`. The flag must be `true` only when explicitly reported as a critical hit. For lethal Undead Fortitude damage, a **damage type** remains mandatory to distinguish radiant damage from other types. A confirmed critical already has extra dice included in its reported damage, so the engine does not double it again.

## Inline attack totals in normal prose

Enter reported attack totals directly in the narration. Examples:

```text
Lyra attacks a zombie with her dagger hit=12 damage=7
Lyra attacks Zombie 1 hit=12 damage=7
Valen attacks Zombie 1 hit=20 damage=13 crit
Lyra attacks Zombie 1 using a magic dagger hit=14 damage=6 type=force
```

`hit=` is a **complete attack-roll total**, compared with monster AC by the
`player_attack` tool. `damage=` is reported damage, applied only when the
attack hits. Missing `crit` means false. A stated critical does not cause
Python to reroll the player's damage.

Weapon damage type is taken from the explicitly named SRD item. Without a
weapon in the sentence, a single equipped item supplies the default. Explicit
`type=...` takes precedence, and unknown improvised items are accepted as
narrative possessions. If multiple weapons are equipped, the DM must not guess
which weapon was used. Multiple monsters need an identifiable target name.
