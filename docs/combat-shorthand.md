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
