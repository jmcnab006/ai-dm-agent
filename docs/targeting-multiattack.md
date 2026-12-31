# SRD 5.2.1 targeting and multiattack — first supported batch

The SRD's projectile and area spells are not interchangeable. The engine must
not invent geometry, extra targets, rolled player attacks or secondary effects.

## Implemented: independent projectile sequence

Three spells use a single declarative `projectile_sequence` operation. Each
projectile is a separate attack/damage event; repeated target names are legal.

| Spell | Number of projectiles | Roll and damage |
| --- | --- | --- |
| Eldritch Blast | 1 beam; 2/3/4 at character levels 5/11/17 | Separate ranged spell attacks, 1d10 Force each |
| Scorching Ray | 3 rays, +1 per spell slot above level 2 | Separate ranged spell attacks, 2d6 Fire each |
| Magic Missile | 3 darts, +1 per spell slot above level 1 | No attack roll, 1d4+1 Force each, unless a confirmed defense prevents the dart |

The casting slot is declared and not decremented. Geometry, line of sight,
range and reactions are human/DM-confirmed. Until `targets_confirmed=true`, the
engine returns `pending_targeting` and makes no state changes. The entire
ordered `projectiles` list is prevalidated before an action is spent or HP
is changed. The normal tool dispatcher rolls back state if later application
raises an error. The damage engine applies target resistances and immunity.

Example player declaration: “Eryn fires three rays, two at Sailor 1 and one at
Sailor 2, hit totals 17, 11, 19, damages 8, 6, 9.” After confirming sight and
range, the DM tool request is:

```json
{
  "kind": "spell",
  "id": "scorching_ray",
  "actor": "Eryn",
  "targets_confirmed": true,
  "projectiles": [
    {"target": "Sailor 1", "hit_total": 17, "damage": 8},
    {"target": "Sailor 1", "hit_total": 11, "damage": 6},
    {"target": "Sailor 2", "hit_total": 19, "damage": 9}
  ]
}
```

For **Magic Missile**, omit the `hit_total`. An explicit `blocked: true`
records a DM-confirmed defense (for example a Shield reaction); it is NOT
inferred by the engine. The DM must ensure a defense is applied consistently
to all relevant simultaneous darts. Attacks that miss do no damage. A natural
1 always misses; a natural 20 always hits and doubles dice if the engine rolls
damage. Player-declared damage already includes any critical dice.

## Remaining six spells and next generic capabilities

| Spell | Why still manual | Needed capability |
| --- | --- | --- |
| Acid Arrow | Hit causes immediate and end-of-next-turn damage; miss deals half initial damage | Restart-safe delayed damage with acknowledgement, miss-damage branch, upcast scaling |
| Arcane Sword | Persistent movable sword and attacks on later Bonus Actions | Persistent spell-created attacker, caster modifier, bonus-action triggers and concentration |
| Chromatic Orb | Chosen damage type and potential jumps conditioned on matching damage dice | Typed damage selection, actual dice-face inspection, validated chaining and range checks |
| Ice Knife | Initial piercing attack followed by a 5-foot burst even on a miss | Compound attack plus spatial/DM-confirmed splash victims and separate Dex saves |
| Meteor Swarm | Four intersecting 40-foot spheres, two damage types, target affected only once | DM-confirmed area membership, target de-duplication, shared multi-type damage rolls and one save per target |
| Prismatic Spray | Each target rolls for a different ray, including special conditions and subsequent effects | Per-target random tables, save branches, persistent conditions and delayed effects |

**Next incremental feature:** add an area-target plan with geometry supplied
and confirmed by the DM. The engine should *never* derive a battlefield map
from free text. Add support for one save per target and two simultaneous damage
types before enabling Meteor Swarm or Ice Knife.

## Extending the schema

`projectile_sequence` accepts: `count` (required, 1–30), `dice` (required),
`damage_type` (required), optional `automatic_hit`, `extra_per_slot`, and
`count_by_character_level` mapping thresholds 5, 11, and 17 to counts. New
spells with the same mechanics require only catalog data. No spell IDs are
hardcoded in the Python executor.

Existing `set_damage` and `saving_throw` effect graphs remain unchanged.
