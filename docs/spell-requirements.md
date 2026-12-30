# Data-driven spell attack and save requirements (SRD 5.2.1)

The `rules/srd_5_2_1/spells/*.json` catalog is the authority for spell
attack/save requirements. `combat_shorthand.py` knows how to recognize a cast
statement and find a catalog name; it does **not** contain spell-name branches.

Each spell declares a `mechanics` object:

```json
{
  "attack_roll": "none",
  "saving_throw": "none",
  "automatic_hit": true,
  "damage_type": "force"
}
```

- `attack_roll`: `none`, `spell`, or `situational`.
- `saving_throw`: `none`, an ability (`str`, `dex`, `con`, `int`, `wis`, `cha`), or `situational`.
- `automatic_hit`: true only for spells whose damaging effect hits without an attack roll or save; not synonymous with merely having `attack_roll: none`.
- `damage_type`: optional primary damage type, not a replacement for full effect definitions. Multiple-component spells need richer effect graphs.
- A `resolution: manual` entry remains a **reference**, not executable automation. Its metadata tells the DM what roll to request without claiming to resolve unusual spell mechanics.

For example, Magic Missile defines three base darts, `1d4+1` Force damage
per dart, and an additional dart per slot level above first. Neither rolls
nor saves are required. Split targets and exceptional defenses (such as Shield)
still need DM adjudication; the executor does not yet automate dart allocation.

For a saving-throw spell like Fireball, the `saving_throw` value is `dex`.
For Scorching Ray, `attack_roll` is `spell`, and the DM resolves individual rays.

Inline inputs include:

```text
Lyra casts Magic Missile at Zombie 1 damage=11
Lyra casts Fireball at Zombie 1 damage=24
Lyra casts Scorching Ray at Zombie 1 hit=16 damage=8
```

The parser accepts player-reported totals and emits an annotation for the DM;
it does not roll for players or mutate HP itself. Damage must be applied **once**,
using the catalog effect handler when appropriate or a confirmed damage tool.
When a player has already reported damage for a save-based spell, do not
silently reroll the declared damage via `catalog_action`.

Only known spells are classified. An invented or homebrew spell uses the
narrative fallback; the DM can accept the declared effect without implying it
has official SRD mechanics. Add the spell to a custom catalog to describe its
actual requirements. Check ruleset/edition when writing new entries.

The metadata is intentionally a first-pass classification of the supplied
spell catalog, not a complete implementation of spell components, upcasting,
areas, targeting, concentration, or contingent secondary saves.

SRD source: https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf
