# Generic effect handlers and reusable SRD 5.2.1 catalog

This is an **incremental** data-driven rules layer for the 2024/5.5e SRD, not
an exhaustive implementation of every rule or spell. It preserves all existing
combat tool names while adding `catalog_action`. Current adventures and saves
remain compatible.

## License and source

This work includes material from the System Reference Document 5.2.1
(“SRD 5.2.1”) by Wizards of the Coast LLC, available at
https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative
Commons Attribution 4.0 International License, available at
https://creativecommons.org/licenses/by/4.0/legalcode.

Source document: https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf

* All JSON in `rules/srd_5_2_1` is editable and extensible.
* The `spells/` directory contains **executable** primary save-for-damage and spell-attack
  examples and **manual** entries for spells needing unique adjudication.
* The `monsters/` directory contains reusable stat-block templates.
* The `abilities/` directory demonstrates triggerable abilities; homebrew
  examples are explicitly labeled as such rather than misrepresented as SRD.

## Validate the catalog

```bash
python validate_rules.py
python -m unittest discover -s tests -v
```

Unknown or syntactically invalid effect operations reject the entire definition.
No executable Python strings, `eval`, arbitrary imports or unbounded recursion.

## Generic naming convention

Use `apply_` for an effect, `modify_` for a change, `set_` for replacement,
`get_` for introspection, and `remove_` for deletion. Implemented primitives:

| Category | Operations |
| --- | --- |
| Damage | `set_damage`, `get_damage`, `modify_damage`, `apply_damage` |
| HP | `set_hp`, `get_hp`, `restore_hp`, `grant_temp_hp` |
| Conditions | `apply_condition`, `modify_condition`, `set_condition`, `get_condition`, `remove_condition` |
| Advantage | `apply_advantage`, `modify_advantage`, `set_advantage`, `remove_advantage`, `get_advantage` |
| Movement budget | `apply_movement`, `modify_movement`, `set_movement`, `get_movement`, `remove_movement`, `set_speed`, `get_speed` |
| Named effects | `apply_effect`, `modify_effect`, `set_effect`, `get_effect`, `remove_effect` |
| Saves, branches | `saving_throw`, `conditional` |
| Resources | `modify_resource`, `set_resource`, `get_resource` |
| Damage defenses | `apply_resistance`, `set_resistance`, `get_resistance`, `remove_resistance`, and parallel `*_immunity`, `*_vulnerability` families |
| Armor | `set_armor_class`, `modify_armor_class`, `get_armor_class` |

The names are stable operation identifiers. Catalog JSON uses `{"op":
"apply_damage", ...}`. Some are **state bookkeeping**, not comprehensive
mechanical enforcement: `apply_advantage` stores an explicit modifier but does
not automatically change all legacy attack tools; movement tracks declared
feet, not grid positions or line of sight; arbitrary `set_effect` payloads are
non-executable status data.

## Example: reuse an SRD monster

```json
{"name":"Drowned Zombie Sailor", "template":"zombie", "hp":28}
```

The Pydantic monster parser loads `rules/srd_5_2_1/monsters/zombie.json`,
merges explicitly specified fields, and resolves it into the ordinary monster
schema. The adventure file remains readable; active combatants retain copied
statistics in `party.json` for resume safety. Changing catalog templates
**does not retroactively change an encounter already running**.

## Example: reuse an SRD spell

```json
{
  "kind": "spell",
  "id": "burning_hands",
  "actor": "Lyra",
  "targets": ["Zombie 1", "Zombie 2"],
  "targets_confirmed": true
}
```

Submit these arguments to the `catalog_action` AI tool during the actor's
turn. Before confirming targeting, establish that both targets are in the
spell's area, within valid range, and eligible under the spell text. The
engine determines the character's `spell_save_dc` from `party.json` (it never
invents one), rolls the monsters' Dexterity saves, rolls **one area-damage
pool** shared among the targets, applies successful-save half damage and
monster resistances, and persists the outcomes. `critical` remains false
unless a critical attack was explicitly reported; saving-throw spells don't
make attack criticals.

For a spell aimed at a player, supply `player_saves` with the player's reported
total (e.g. `{"Valen": 17}`). The engine will **not** roll saves for players.

`catalog_action` refuses an action if it is not the actor's turn, if their
action was already spent, if target lists are invalid, or if the caster is
incapacitated. It also refuses catalog entries marked `"resolution":"manual"`.

### Create an executable spell

The first effect can roll **shared damage once**, followed by a save branching
per target. Example (illustrative JSON):

```json
{
  "id":"custom_fire_blast",
  "name":"Custom Fire Blast",
  "level":1,
  "resolution":"effects",
  "effects":[
    {"op":"set_damage","dice":"3d6"},
    {"op":"saving_throw","ability":"dex",
     "on_failure":[{"op":"apply_damage","damage_type":"fire"}],
     "on_success":[{"op":"modify_damage","mode":"half"},
                   {"op":"apply_damage","damage_type":"fire"}]}
  ]
}
```

`save_dc` is sourced from the character sheet for player casters, or supplied
explicitly for a monster caster. The saved spell catalog metadata is not a
full spellcasting system: spell slots, class spell preparation, component
requirements, higher-level scaling, concentration, caster ability modifiers,
multiple special damage types, and special exceptions are **not automatically
managed** by `catalog_action`. The caller must apply those rules separately.

### Create a reusable passive ability

Create a JSON file under `rules/srd_5_2_1/abilities/` with `id`, `name`,
`trigger`, and `effects`. Attach it to a monster:

```json
"abilities": [{"catalog_ref":"last_stand"}]
```

`last_stand` is a deliberately labeled homebrew example. It triggers on
`on_zero_hp`, sets HP to 1, and is consumed once per encounter. Its resolved
ability definition travels with the combatant into the save file. Existing
SRD **Undead Fortitude** and **Regeneration** continue to use the established
special handlers, avoiding duplicate triggers until their behavior can be
migrated with complete parity tests.

Supported generic passive triggers: `on_zero_hp`, `on_damage`, `on_turn_start`,
`on_turn_end`. Catalog ability files also recognize `on_action` (explicitly
called via `catalog_action` when possessed by the active monster). Other
triggers remain reserved and are rejected rather than pretending to execute.

## Critical limitations and next milestones

1. `catalog_action` does not infer physical geometry or validate asserted
   `targets_confirmed`; the DM must do that before calling it.
2. `apply_advantage` and named effects are stored, but not automatically
   injected into every old combat path. Legacy `update_hp`, `roll_monster_attack`,
   and `combat_event spell` still exist and have separate behavior.
3. Movement bookkeeping does not handle speed budgets per turn across all
   actions, forced movement, opportunity attacks, or creature positions.
4. Duration-based effect triggers and concentration-linked cleanup need a
   unified scheduler. Timed *conditions* still use the existing event engine.
5. Character resource tables and magical healing modifier calculations need
   additional schema fields to fully automate slot use and healing spells.
6. Some monsters and spells in the catalog are **starter examples or manual
   metadata**, not an audited complete SRD database.

Do not claim SRD-complete gameplay from this patch. It is intentionally
incremental, fail-closed, and backed by validation tests.

## Spell attacks with player-reported rolls

Fire Bolt is now an executable spell-attack example rather than manual-only.
The following applies 8 fire damage only if the reported 10 meets the target's
AC (and after any resistance/immunity/monster abilities):

```json
{"kind":"spell", "id":"firebolt", "actor":"Eryn",
 "targets":["Drowned Sailor 2"], "hit_total":10, "damage":8}
```

`hit_total` is a complete attack total, not a d20 face. Include optional
`natural` to distinguish a natural 1 or 20. A missing `hit_total` yields a
`pending_attack` result without changing HP. Missing `damage` is rolled by
Python using the catalog's `set_damage` step and cantrip scaling metadata.
Do not invoke `damage_monster` after a successful `catalog_action` or the
damage will be counted twice.

Spell aliases are data-defined in `aliases` and share the canonical catalog
identity; `resolve_spell_id` and inline detection both accept them. Other
manual-only spell entries are unchanged.

### Safe SRD spell-effect promotion

The expanded executable set, exact limitations, examples, and recommended next handlers are documented in [spell-effect-expansion.md](spell-effect-expansion.md). The complete list of remaining `manual` spells is maintained in [the coverage report](../reports/spell_effect_coverage.md). A `range: Self` spell is not necessarily self-targeted; for example, cones originate from Self. Only `mechanics.self_only: true` enforces caster-only targeting. `slot_level` must not silently bypass an entry's `executable_base_level_only` restriction.
