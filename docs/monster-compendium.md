# Monster compendium: 2024 SRD, legacy XML and encounter state

This starter is **schema + importer + legacy projection**, not a complete combat engine migration. The rich `monster_details` field in the projection is informational unless the combatant Pydantic model and engine copy/persist it. Existing damage/initiative/Undead Fortitude paths can continue using the projected legacy fields.

## Source boundaries

- **SRD 5.2.1**: authoritative 2024/5.5e rules data; versioned `rules/srd_5_2_1`. Required attribution: "This work includes material taken from the System Reference Document 5.2.1 ('SRD 5.2.1') by Wizards of the Coast LLC and available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License available at https://creativecommons.org/licenses/by/4.0/legalcode."
- **FightClub5eXML**: primarily older edition and mixed-source XML. The GitHub repository's MIT license for its tooling does **not necessarily license underlying D&D book text**. Do not automatically add imported third-party book content to the public `srd_5_2_1` catalog. Import locally, review permissions, and only publish records you are authorized to distribute.
- Imported records carry `ruleset: legacy_2014_xml` and `resolution: manual` on prose-only actions/traits. They are not automatically converted into 2024 rules.

## Rich data versus encounter state

`MonsterEntry` holds `id`, `ruleset`, `source`, `license`, and a `MonsterStatBlock` with size/type/alignment, AC/HP/hit dice, all six ability scores, saves, skills, speed modes, senses, languages, CR/PB, immunities, attacks, action categories, trait refs and narrative notes. Runtime combatants separately store current HP, turn state, conditions, charges, concentration and effect durations.

Missing ability score defaults to **10**, giving a +0 ability modifier. A missing save override is derived from its ability score, **not** assumed +0. If a 2024 stat block explicitly lists Wisdom +0 for a creature with Wisdom 6 (-2), the override wins. Passive Perception is either explicit or derived from Wisdom/Perception skill. An explicit initiative bonus wins over derived Dexterity.

## Using the XML importer

```bash
python import_fightclub_monsters.py /path/to/Compendium.xml --output data/imported_monsters
```

The importer retains local source provenance and never overwrites existing JSON. It extracts structured stats, attacks (when clear), senses and defenses. Actions and traits with prose are **manual** until explicitly mapped into executable effect graphs. Review each monster before linking it into an encounter.

## Adventure references and overrides

```json
{"template":"zombie", "name":"Drowned Sailor", "hp":28,
 "ability_scores":{"dex":8}, "senses":{"darkvision":{"range_ft":120}}}
```

The rich template and explicit overrides are merged before creating a combat projection. Lists such as attacks/abilities replace the catalog list when overridden. Templates do not mutate the catalog file.

## Next integration steps

1. Make `state_manager.Monster` and `Combatant` retain typed `attacks`, `senses`, and `monster_details` rather than dropping extra projection fields.
2. Route `resolve_attack` through the selected attack definition and generic effects, not the first-attack compatibility fields.
3. Implement target/sense/vision checks, bonus actions/reactions and dynamic save requests in one authoritative action resolver.
4. Add importer review reports, duplicate-ID handling, supported-effect classification and per-book source policy.
5. Only after combat parity, add narrative retrieval for descriptions and descriptive behaviors.
