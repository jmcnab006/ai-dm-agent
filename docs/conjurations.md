# SRD 5.2.1 conjuration records and DM-run creatures

## Contract

`PartyState.conjurations` is a typed list of `Conjuration` records. Creature
records include a deep catalog stat-block snapshot and stable ID, HP, AC,
controller, command, and scene. An active combat combatant carries the same
`conjuration_id`, `monster_id`, and `controller`, with HP synced on encounter
transitions. No attack bonus/damage dice is invented from a first or arbitrary
attack; the DM uses the monster's catalog `attacks`, `actions`, and traits.
The `roll_summoned_attack` combat tool accepts an existing `attack_id` and
combat target, checks the correct target AC, rolls the attack/damage from the
original stat block, and spends the creature's action. Damage is applied
separately through combat tools after player reactions. Undirected undead Dodge.

The model may call `conjuration_action` in rules, narrative, and combat modes:

```json
{"op":"summon","actor":"Eryn","spell":"Animate Dead", "monster_id":"skeleton", "confirmed":true}
```

```json
{"op":"direct","actor":"Eryn","id":"<returned-id>","command":"Guard the stairwell"}
```

```json
{"op":"create","actor":"Eryn","spell":"Conjure Animals", "description":"Spectral wolves in an open space by the gate", "confirmed":true}
```

Other operations: `release` (creature becomes an independent DM NPC),
`dismiss` (remove a record and its current combatant). Creature release does
not automatically terminate the stat block or turn the undead into a PC.

## Scope and SRD distinctions

| Spells | Implementation |
|---|---|
| Animate Dead | Base 3rd-level spell: one Skeleton or Zombie, DM-controlled monster with player directions |
| Create Undead | Base 6th-level spell: up to three Ghouls, DM-controlled monsters with player directions |
| Conjure Animals/Celestial/Elemental/Fey/Minor Elementals/Woodland Beings | Typed zones/spirits (not monster stat blocks); effects remain DM-adjudicated |
| Create Food and Water; Create or Destroy Water | Typed resource/placement records; no invented supplies or state transitions |
| Animate Objects | Needs spell-specific Animated Object construct stat block and object targets |
| Summon Dragon | Needs spell-specific Draconic Spirit stat block and level scaling |
| Plane Shift; Teleport | Needs transport, destination, planar, and mishap adjudication |

## Known boundaries and next phases

- Player-reported slots and material confirmations are advisory; the tools do
  not consume slots, corpses, materials, or objects.
- The DM tracks 24-hour undead control and renewal. A future campaign clock
  should enforce control expiry and food spoilage.
- Automatic concentration replacement/expiry of zones, spatial checks,
  persistent damage triggers and save queues need the effect lifecycle and
  map/encounter systems linked into the creation records.
- Upcast animated-dead/undead counts are refused for automatic creation.
- Summons in a different scene do not join combat automatically.
- No automatic attack rolls or damage have been added for creatures; read the
  exact attack from `monster_id` and apply existing monster tools.
- If a user needs a creature summoned by a custom spell, define a valid
  monster catalog template and explicit summon entitlement before extending
  the whitelist; do not trust an arbitrary model-supplied monster ID.
