# Canonical JSON monster schema (v1)

The runtime source of truth for a monster is a **JSON catalog entry**, never
Fight Club XML. `rules/schema/monster.schema.json` defines every supported
field and its default. `monster_schema.normalize_monster_entry()` applies
these defaults recursively when existing rich monster entries are loaded.

## Shape

```json
{
  "schema_version": 1,
  "id": "example_guardian",
  "name": "Example Guardian",
  "ruleset": "homebrew",
  "source": "Campaign author",
  "license": "",
  "monster": {
    "name": "Example Guardian",
    "size": "Medium",
    "creature_type": "Construct",
    "ac": 14,
    "hp": 20,
    "hit_dice": "4d8+2",
    "ability_scores": {"str": 14, "dex": 10, "con": 12, "int": 6, "wis": 10, "cha": 5},
    "actions": [{"name": "Warning Bell", "text": "The guardian rings a bell."}],
    "attacks": [{"id":"slam","name":"Slam","kind":"melee","attack_bonus":4,
                 "damage":[{"dice":"1d6+2","damage_type":"bludgeoning"}]}]
  }
}
```

`id`, outer `name`, and `monster` are required. All other optional fields have
JSON Schema defaults; the runtime still requires a valid, nonempty monster
name and checks combat-compatible stat blocks through `MonsterStatBlock`.
Schema defaults represent **missing information, not asserted monster rules**.
In particular, missing scores are 10; missing saving-throw overrides stay
absent so modifiers are derived; `initiative_bonus` and
`passive_perception` stay `null` so the engine derives them. Missing
attacks, resistances, reactions, spellcasting and legendary actions are
empty rather than invented. Existing catalog entries remain unchanged on disk.

## Field groups

| Group | JSON properties |
| --- | --- |
| Identity / provenance | `schema_version`, `id`, `name`, `ruleset`, `source`, `license`, `provenance` |
| Creature profile | `size`, `creature_type`, `subtype`, `alignment`, `description`, `habitats`, `environment`, `ecology` |
| Core statistics | `ac`, `armor_description`, `hp`, `hit_dice`, six `ability_scores`, `cr`, `xp`, `proficiency_bonus` |
| Movement / senses | `speed`, `speed_description`, `senses`, `passive_perception`, `languages` |
| Defenses / skills | `saving_throws`, `skills`, damage and condition immunity/resistance/vulnerability lists |
| Actions | `attacks`, `actions`, `bonus_actions`, `reactions`, `legendary_actions`, `lair_actions`, `mythic_actions` |
| Traits / special rules | `abilities`, `notable_traits`, `regional_effects`, `legendary_action_count`, `legendary_action_description` |
| Spellcasting | `spellcasting`, `spells`, `spell_slots` |
| Metadata | `treasure`, `notes`, `rolls`, `tags`, `references` |

## Future XML field mapping (not an XML schema)

Reviewed the 450 monster records in `bestiary-mm.xml`. Its XML tags can be
mapped by a **future separate converter** into this canonical JSON schema:

- `name`, `size`, `type`, `alignment`, `ac`, `hp`, `speed`, six ability scores:
  JSON identity and stat block. Preserve armor notes and hit dice separately.
- `save`, `skill`, `passive`, `languages`, `cr`, `resist`, `immune`,
  `vulnerable`, `conditionImmune`, `senses`: typed stats and defenses.
- Repeated `trait`, `action`, `reaction`, and `legendary`: preserve each
  entry, its original text, and any separate `attack` metadata. `legendary`
  can include explanatory text rather than a named action.
- `slots`, `spells`: store spellcasting capacity and names. Do not infer
  executable spell effects from a spell list or prose.
- `description`, `environment`: retain narrative reference information.

The XML reference includes older-edition and potentially restricted book
content; do not import it into distributable SRD 5.2.1 JSON automatically.
The engine consumes only JSON; implementing an XML converter is future work.

## Validation

```bash
python validate_rules.py
python -m unittest discover -s tests -v
```

Optional (if installed): `jsonschema.validate(load_entry("monsters", "zombie"), monster_schema())`.
