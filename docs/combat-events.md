# Combat event layer (SRD 5.2.1)

This is an **incremental SRD-aligned rules engine**, not a claim of complete automatic
SRD adjudication. It is layered on top of `combat_engine.py` using
`combat_events.py`, and preserves the existing simple player sheet. All runtime
fields belong to `Combatant`, which is serialized in `party.json`.

## What it handles

- **Turns and resources:** used action, bonus action and reaction, refreshed at
  the creature's turn start. A reaction must include a DM-observed trigger.
- **Multiattack:** configured sequences from `adventure.json`, attack-by-attack
  rolls, natural 1/20, critical damage dice, and condition-derived advantages.
  The caller must provide target selection and whether the attacker is within
  five feet for special prone/paralysis rules. Returned damage is **not** applied
  automatically by `strike`.
- **Conditions:** labels, immunities, optional owner-turn expiration, optional
  prompted repeat saving throws, and concentration breaking on incapacitation.
  Known attack-roll interactions for blinded, invisible, prone, paralyzed,
  petrified, poisoned, restrained, stunned, and unconscious are applied to
  scripted multiattack strikes. Conditions are not a complete rules engine.
- **Saving throws:** monsters roll with `saving_throws` modifiers; player
  characters must supply their own total (honor system). Saves can remove a
  condition after a successful, explicitly specified repeat save.
- **Concentration:** new effects replace previous ones; damage prompts or rolls
  a Constitution save at DC max(10, floor(damage / 2)), maximum 30. Being
  incapacitated or falling to 0 HP ends concentration. Duration is a simplified
  counter of the caster's turns.
- **Configured save-based spells:** one damage roll for the declared target set,
  per-target saves and HP changes, optional half damage on success, optional
  condition on failed save, and optional concentration duration. All player
  totals must be entered *before* the spell resolves.
- **Death saves:** player-reported d20 death saves, natural 1/20, three
  successes/failures, stabilization, and revival at 1 HP on natural 20.
- **Regeneration at zero:** monsters with `regeneration` and
  `mechanics.allow_at_zero=true` remain eligible for start-of-turn regeneration
  while at zero HP; suppression types still work.

## New tool: `combat_event`

Use `actor` to name the acting character or monster in the initiative order.
If provided, `target` selects another combatant; otherwise the actor is the
recipient. All operations return JSON and persist changes only on success.

| operation | Required arguments | Notes |
|---|---|---|
| `condition` | `actor`, `condition` | Optional `target`, `rounds`, `expires_at` (`start`/`end`), `source`, `save_ability`, `save_dc`, `save_timing`. |
| `remove_condition` | `actor`, `condition` | Optional `target`. |
| `save` | `actor`, `save_ability`, `save_dc` | Optional `target`, `player_total`, `condition` to end on success. |
| `concentrate` | `actor`, `effect` | Optional `duration_rounds`; replaces prior effect. |
| `concentration_save` | `actor`, `player_total` | Only for a pending player's concentration save. |
| `action` | `actor`, `kind` | `kind`: `action`, `bonus_action`, or `reaction`. |
| `reaction` | `actor`, `reaction`, `trigger` | Trigger must be adjudicated by DM; spends the actor's reaction. |
| `multiattack` | `actor`, `ability_id` | Uses the configured `mechanics.attacks` list. |
| `strike` | `actor`, `target` | Optional `advantage`, `disadvantage`, `within_five_feet`. |
| `spell` | `actor`, `spell`, `targets` | See the spell example below. |
| `damage_player` | `actor`, `target`, `damage` | Apply observed HP damage and request a concentration save when needed. |
| `death_save` | `actor`, `roll` | A real player-reported d20 result. |

### Example: Multiattack in an adventure monster

```json
{
  "id": "multiattack",
  "name": "Multiattack",
  "type": "action",
  "description": "The creature makes two sword attacks.",
  "mechanics": {
    "attacks": [
      {"name":"Sword 1","attack_bonus":5,"damage_dice":"1d8+3","damage_type":"slashing"},
      {"name":"Sword 2","attack_bonus":5,"damage_dice":"1d8+3","damage_type":"slashing"}
    ]
  }
}
```

```json
{"operation":"multiattack","actor":"Hobgoblin","ability_id":"multiattack"}
```

Then call `{"operation":"strike","actor":"Hobgoblin","target":"Valen"}`
for each strike. The resulting hit and damage must be confirmed/applied separately.

### Example: Hold a condition until the target's next end-of-turn save

```json
{
  "operation":"condition", "actor":"Hobgoblin", "target":"Valen",
  "condition":"frightened", "save_ability":"wis", "save_dc":14,
  "save_timing":"end", "source":"Monstrous Presence"
}
```

At the end of Valen's turn, the tool reports a repeat save due; after Valen
reports the result, the DM submits:

```json
{"operation":"save","actor":"Valen","save_ability":"wis",
 "save_dc":14,"player_total":17,"condition":"frightened"}
```

### Example: simple spell with one damage roll and individual saves

```json
{
  "operation":"spell", "actor":"Cultist Mage", "spell":"Burning Hands",
  "targets":["Valen","Lyra"], "damage_dice":"3d6",
  "damage_type":"fire", "save_ability":"dex", "save_dc":13,
  "player_saves":{"Valen":16,"Lyra":8}, "half_on_success":true
}
```

The DM must **first** confirm eligible targets, range, cover, slot expenditure,
and reported saves. The engine will not infer the contents of a spell from its
name. Not all spells fit this schema, particularly attack-roll spells, healing,
forced movement, summon, charm with special clauses, or multiple simultaneous
conditions. For those, use ordinary DM adjudication and explicit other tools.

## Important limitations

- This is **not a full implementation of every SRD rule or spell**. Rules
  requiring geometry, range, movement, cover, object interactions, and many
  creature-specific features remain under DM control.
- The `reaction` operation records usage and its stated trigger; it does not
  independently prove that a valid trigger, reach, or line of sight occurred.
- Creature-specific reactions and legendary actions need additional templates.
- Player spell slots, components, equipment weight, exhaustion levels, class
  resources, grappling escape checks, and concentration on the *effects* of
  spells are not comprehensively automated.
- The existing `roll_monster_attack` tool remains available for legacy usage
  and is not itself governed by the new per-turn budget. For multiattacking
  monsters, prefer the structured `multiattack` + `strike` operations.
- The existing `update_hp` tool can change player HP outside combat and is
  still available; for combat damage prefer `combat_event.damage_player`.
- Zero-HP regeneration applies only to monsters configured with
  `allow_at_zero=true`; the monster's full death exception still requires
  explicit adventure configuration and adjudication.
- Complete monster stat blocks and 2024 spell descriptions are **not** loaded
  automatically from the SRD. Adventure authors must enter the supported JSON
  data rather than expecting the engine to deduce it from descriptive prose.

## Verify

```bash
python -m unittest discover -s tests -v
python -m compileall -q main.py tools.py state_manager.py combat_engine.py combat_events.py
```

## License and source

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

Source PDF: https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf

Relevant sections: Combat (pp. 13–18); Conditions, Concentration, and
Opportunity Attacks (Rules Glossary); Monster Stat Blocks and Running a Monster
(pp. 254–255).
