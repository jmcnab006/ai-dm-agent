# SRD 5.2.1: DM-confirmed area, chain and delayed spell effects

These resolvers extend the **existing** `catalog_action` tool and use the spell
catalog as authoritative data. They **do not** create a tactical map, infer
radius/distance/line-of-sight, or override a defensive reaction. The DM must
confirm geometry and the affected creatures before submitting `targets_confirmed`.
All examples below are mechanical **tool inputs**, not player chat strings.
Spell slots and components are still handled on the player honor system.

## Ice Knife — one attack, then area save (hit or miss)

```json
{
  "kind": "spell", "id": "ice_knife", "actor": "Eryn", "slot_level": 2,
  "targets_confirmed": true, "initial_target": "Sailor 1", "hit_total": 9,
  "areas": [["Sailor 1", "Sailor 2"]], "save_dc": 14,
  "area_damage": {"cold": 9}
}
```

`initial_damage` can optionally report the direct 1d10 piercing damage (on a
hit). Cold damage is shared and grows by 1d6 for each slot above level 1.
A successful Dexterity save takes **no cold damage**; the initial ranged
attack and explosion save are independent.

## Meteor Swarm — four spheres, no duplicate hits in overlaps

```json
{
  "kind": "spell", "id": "meteor_swarm", "actor": "Eryn",
  "targets_confirmed": true,
  "areas": [["Sailor 1"], ["Sailor 1", "Sailor 2"], [], []],
  "save_dc": 19,
  "area_damage": {"fire": 70, "bludgeoning": 65}
}
```

Every creature in the union of all four areas saves once. Both damage
components are rolled **once for the entire casting**, and each is halved
separately on successful saves. Damage defenses are applied **per damage
type**, including resistance, immunity and vulnerability. Flammable object
ignition and noncreature damage are still adjudicated separately by the DM.

## Chromatic Orb — select type, provide the individual d8 faces

```json
{
  "kind": "spell", "id": "chromatic_orb", "actor": "Eryn",
  "slot_level": 2, "targets_confirmed": true, "damage_type": "fire",
  "chain": [
    {"target": "Sailor 1", "hit_total": 17, "dice_faces": [2, 2, 5, 7]},
    {"target": "Sailor 2", "hit_total": 15, "dice_faces": [1, 3, 4, 6]}
  ]
}
```

The initial orb has 3d8; each extra spell slot adds 1d8. **Two matching
original d8 faces** on a hit permit a jump to a different target, within 30
feet of the previous target (DM confirmed). A creature cannot be targeted twice.
Each jump requires a new attack and damage roll. At most `slot_level` jumps
are permitted; if another jump is possible but not included, return a pending
targeting response until the DM declares no further eligible target or adds
the next attack. `damage` is an optional player-reported total and must match
the faces on a normal hit. Critical hits also roll extra damage dice, but the
extra dice do not participate in detecting a jump.

## Acid Arrow — the delayed component is a durable event

```json
{
  "kind": "spell", "id": "acid_arrow", "actor": "Eryn",
  "targets_confirmed": true, "targets": ["Sailor 1"],
  "hit_total": 16, "initial_damage": 10, "delayed_damage": 6
}
```

The immediate component is 4d4 acid (half on miss), scaling +1d4 per upcast
level. A hit schedules **2d4 acid (+1d4 per upcast level)** at the **end of
the target's next turn**. The turn tick emits `effect_damage_due`, retaining
an event in the target's `effect_state.pending_damage` after the active timer
expires. A follow-up call to `resolve_pending_damage` applies the stored amount
through the normal damage/defense pipeline and removes that event exactly once:

```json
{"target": "Sailor 1", "event_id": "<id returned by the due event>"}
```

Use the persisted event ID, not a fabricated or repeated one. Damage is not
applied merely because an event was emitted. `resolve_pending_damage` is a
**rules action** callable by the DM agent; the pending event is restart-safe
as long as the current combat state is saved after turn advancement.

## Remaining limitations

- `Arcane Sword` needs a persistent movable attack source and bonus-action
  targeting; `Prismatic Spray` requires seven distinct ray effects, recurring
  multi-success saves and planar teleportation. Both remain manual.
- The DM still adjudicates range, obstacles, geometry, reactions, and spell
  material components. A player-provided roll is trusted, never replaced.
- The existing combat turn scheduler must save encounter state after emitting
  due events. This patch does **not** add a general replayable global event
  queue or automatic per-turn application of recurring spells.
- The current target model is individual combatants, not terrain or objects.
