# Canonical JSON spell schema (v1)

`rules/schema/spell.schema.json` is the canonical, **JSON-only** contract for
spell entries. The engine consumes JSON and never needs to understand an XML
source. Future importers must map their data into this contract and identify
its ruleset and provenance in `source`.

## Field groups

| Group | Fields |
| --- | --- |
| Identity | `schema_version`, `id`, `name`, `aliases`, `level`, `school`, `classes`, `tags` |
| Casting | `ritual`, `casting_time`, `casting_time_detail`, `range`, `components`, `component_details`, `duration`, `concentration`, `requires_spell_slot` |
| Reference | `description`, `higher_levels`, `rolls`, `notes`, `references`, `source` |
| Targets | `targeting` (type, count, shape, area/range sizes, sight, line of effect) |
| Mechanics | `mechanics` (attack/save, auto-hit, damage/healing, projectiles, defenses, conditions, concentration, etc.) |
| Runtime | `resolution`, `effects`, `upcast`, `variants`, `casting_stat`, `attack_bonus`, `save_dc`, `availability` |

Only `id`, `name`, and `level` are strictly required in the *schema*; every
optional field has a defined default. The runtime may require additional
fields for reliable spell execution (for example, attack/save metadata), and
`validate_spell` maintains engine-level consistency checks. **A default is
not proof that a spell possesses the corresponding trait.** In particular,
blank description means *not documented*, not permission to invent rules.

The JSON Schema standard treats `default` as an annotation. At runtime,
`spell_schema.normalize_spell_entry(entry)` fills missing optional fields
recursively, **without altering stored files or changing explicitly specified
nonempty values**. Legacy `mechanics` keys and executable `effects` are kept.

## Example (simplified; illustrative, not imported)

```json
{
  "schema_version": 1,
  "id": "example_arcane_dart",
  "name": "Example Arcane Dart",
  "level": 1,
  "school": "Evocation",
  "classes": ["Wizard"],
  "ritual": false,
  "casting_time": "1 action",
  "range": "60 feet",
  "components": "V, S",
  "component_details": {
    "verbal": true,
    "somatic": true,
    "material": false,
    "material_text": "",
    "material_cost_gp": null,
    "material_consumed": false
  },
  "duration": "Instantaneous",
  "concentration": false,
  "description": "One magical dart strikes a target you can see.",
  "higher_levels": "",
  "rolls": ["1d4+1"],
  "targeting": {"type": "creature", "count": 1, "requires_sight": true},
  "mechanics": {
    "attack_roll": "none",
    "saving_throw": "none",
    "automatic_hit": true,
    "damage_type": "force",
    "damage_dice": "1d4+1"
  },
  "resolution": "manual",
  "effects": [],
  "source": {"ruleset": "homebrew", "origin": "author"}
}
```

For real spells, use authoritative content from the applicable ruleset and
respect licensing. The existing `rules/srd_5_2_1/spells/*.json` remain the
source for SRD 5.2.1 mechanics. Do not mix older Player's Handbook text and
newer 2024 SRD mechanics silently.

## Source mapping (future work only)

A future Fight Club converter can populate `name`, `classes`, `level`,
`school`, `ritual`, `casting_time`, `range`, `components`, `duration`,
`description`, and *every* repeated roll in `rolls`. That **does not** imply
these XML tags are part of the JSON schema. It must not fabricate attack/save
requirements absent from its source, and should mark such records for review.

## Validate offline

```bash
python validate_rules.py
python -m unittest discover -s tests -v
```

Optional external JSON Schema validation:

```python
import jsonschema
from spell_schema import spell_schema, normalize_spell_entry
jsonschema.validate(normalize_spell_entry(entry), spell_schema())
```

## Spell aliases and generic spell attack damage

Use optional `aliases: ["Firebolt"]` to declare natural variants or common
misspellings. Lookup normalizes casing, spaces, underscores and punctuation.
Alias matches must be unambiguous: overlapping normalized names do not resolve.
Do not put per-spell exceptions in Python.

An executable single-target attack spell uses the existing effect operations
(`set_damage`, `apply_damage`) plus `mechanics.attack_roll: "spell"`.
`catalog_action` requires a player-reported `hit_total` and compares it to
the selected combatant's AC before applying damage. `damage` overrides dice
when the player supplies a rolled total; otherwise damage is rolled once.
Optional `natural` preserves natural-1 miss / natural-20 hit rules.
For cantrips that scale by character level, `mechanics.damage_dice_by_level`
provides a level threshold to dice mapping. Example: Fire Bolt uses 1d10 at
level 1, 2d10 at level 5, 3d10 at level 11, and 4d10 at level 17.
Effects that ignite objects and other exceptional consequences still need
DM judgment, as do targeting, spell components and environment rules.

### Immediate effect scope and upcasting safeguards

Some SRD entries have generic `effects` graphs while others remain `manual`. The `mechanics.damage_dice_by_level` map is used by both attack-roll and saving-throw cantrips. Newly promoted leveled spells declare `mechanics.executable_base_level_only: true`: `catalog_action` explicitly refuses a higher declared `slot_level` until data-driven upcast formulas are supported. `mechanics.self_only: true` is used only where the target must be the caster; do not derive it from `range: Self`, which can denote the origin of an area. See [the conversion and future-engine roadmap](spell-effect-expansion.md).
