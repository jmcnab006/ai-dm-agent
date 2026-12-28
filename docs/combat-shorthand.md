# Combat shorthand and spell save DC

## Character sheets

Add an optional integer `spell_save_dc` to a spellcaster in `data/party.json`:

```json
{"name":"Lyra","char_class":"Wizard","level":4,"hp":24,"max_hp":24,"ac":12,"speed":30,"spell_save_dc":14,"perception":12,"inventory":[]}
```

This is the **total spell saving throw DC**; it is not an attack bonus. It is optional for noncasters. If omitted and a spell requires a save DC, the AI must ask for it. A conflicting DC supplied in an AI tool call is rejected. When a player casts a supported save-based spell against monsters, monster saves are automatically rolled by the engine. **Player saving throws remain player-reported.**

## Input shorthand

| Input | Meaning |
| --- | --- |
| `/combat` | Show in-app command help |
| `/hit "Zombie 1" 12 slashing` | Confirm 12 slashing damage from a normal hit |
| `/hit "Zombie 1" 17 radiant crit` | Confirm a critical hit; 17 already includes critical dice |
| `/save "Valen" con 14` | Report a player saving throw total of 14 |
| `/init "Valen"=14 "Lyra"=18` | Report player initiative totals |
| `/endturn` | End the current player turn |
| `/cast "Lyra" "Burning Hands" "Zombie 1,Zombie 2" dex 3d6 fire half` | Declare a simple area spell with half damage on a successful save |

Use quotes around names with spaces. The `/cast` shorthand is **not** a complete spell rules parser: the DM must establish target validity, components, range, spell slots, and any exceptional mechanics before resolving the effect. The model still chooses the appropriate tool and the engine validates it. These shortcuts do not modify game state directly.

## Critical hits

Missing `critical` on `damage_monster` is treated as `false`. The flag must be `true` only when explicitly reported as a critical hit. For lethal Undead Fortitude damage, a **damage type** remains mandatory to distinguish radiant damage from other types. A confirmed critical already has extra dice included in its reported damage, so the engine does not double it again.

## Inline attack totals in normal prose

You no longer need `/hit` for ordinary attacks. Examples:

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

The old `/hit` command is still supported, but it has different semantics:
`/hit "Zombie 1" 12 slashing` reports **12 points of confirmed damage**,
whereas `hit=12 damage=7` reports **an attack total of 12** and **7 damage**.
