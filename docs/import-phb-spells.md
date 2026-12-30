# Import PHB 2014 spells into canonical JSON

`import_fightclub_spells.py` is a **one-time/offline converter**, not a runtime dependency. The source XML is never checked into the repository, and the running game consumes JSON only.

## Usage

Obtain the `spells-phb.xml` source yourself and review its licensing before importing, using, or redistributing the resulting JSON. For example:

```bash
python import_fightclub_spells.py ~/Downloads/spells-phb.xml --dry-run
python import_fightclub_spells.py ~/Downloads/spells-phb.xml \
  --source-url https://github.com/kinkofer/FightClub5eXML/blob/main/Sources/PlayersHandbook/spells-phb.xml \
  --output rules/phb_2014/spells
python validate_rules.py --root rules/phb_2014
```

The importer writes one canonical JSON entry per `<spell>` to `rules/phb_2014/spells`, leaving `rules/srd_5_2_1/spells` untouched. It rejects duplicate IDs and refuses to overwrite without `--overwrite`. Check all spell JSON for rights to publish before committing them to GitHub. **The 2014 Player's Handbook content is not automatically available under the SRD 5.2.1 license.**

For a separate catalog lookup, use `rules_catalog.load_entry('spells', 'spell_id', root=Path('rules/phb_2014'))` or `find_spell_by_name(name, root=Path('rules/phb_2014'))`. The default game catalog remains the SRD 5.2.1 catalog; importing files alone does not switch the active ruleset.

## Field mapping

| XML | Canonical JSON |
|---|---|
| `name`, `level`, `school`, `classes` | `name`, `level`, `school` (expanded), `classes[]` |
| `ritual`, `time`, `range`, `duration` | `ritual`, `casting_time`, `range`, `duration`, `concentration` |
| `components` | `components` and `component_details` |
| `text` | `description`; `At Higher Levels` also mirrored to `higher_levels` |
| repeated `roll` | ordered `rolls[]` array |
| source text | `source.book`, `source.page`, `source.citation`; `source.ruleset=phb_2014` |

Missing optional XML fields receive canonical JSON defaults from `spell_schema.py`.

## Mechanical safety

The raw spell XML is mainly descriptive. It does **not** provide reliable universal structured fields for each spell's attack roll, save, projectile distribution, material consumption, damage reduction, or triggered defenses. The importer extracts explicitly stated spell-attack and saving-throw wording, but uses `situational` for any unresolved requirement. Each imported entry is tagged `requires_rules_review` and has `resolution=manual`. These are **not** ready for fully automated combat until curated; in particular, don't mistake omitted information for `attack_roll=none` or `saving_throw=none`.

To keep the game rules reliable, curate imported spell mechanics against the intended edition before making them active. Do not blindly merge 2014 descriptions with 2024 mechanics or silently replace an existing SRD entry.
