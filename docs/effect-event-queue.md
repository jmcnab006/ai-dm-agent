# Persistent effect events (SRD 5.2.1)

## Purpose

`engines/combat/persistent_effects.py` provides an encounter-scoped, saved
`CombatState.effect_events` queue. This replaces the per-target pending damage
list with a single mechanic for **one-shot damage**, **repeat saving throws**,
and **combined save-and-damage triggers**. Effect sources remain the existing
`Combatant.effect_state.active_effects` instances.

Every turn boundary follows:

1. `turn_start` / `turn_end` calls `tick_effects(combat, target, phase)`.
2. If the source effect is still valid, the engine enqueues a unique pending
   event with its original `effect_id`, target, due-turn token, DC, and/or damage.
   Repeating the *same phase of the same turn* doesn't enqueue or decrement twice.
3. `next_turn` saves the encounter; pending events survive a restart. An effect
   can expire while an already-triggered event is awaiting its resolution.
4. The DM confirms target applicability, geometry, and any reactions. The
   player supplies **their own** saving throw total and damage rolls. Monster
   saving throws are rolled using the existing combat resolver.
5. `resolve_effect_event` applies the supported result and marks the event
   `resolved`. A DM-confirmed inapplicable event may be `dismissed`. Replaying
   either operation with the same event ID is an error.

The queue is authoritative. Do not create a second ``pending_damage`` list.

## Generic effect specification

The `start_persistent_effect` handler accepts a data-driven specification,
without referencing a particular spell in Python:

```json
{
  "op": "start_persistent_effect",
  "name": "Radiant field",
  "rounds": 10,
  "expires_at": "end",
  "trigger_at": "end",
  "concentration": true,
  "repeat_save": {"ability": "con", "dc": 15},
  "damage": {"type": "radiant", "amount": null, "half_on_success": true}
}
```

`amount: null` means the DM/player must report rolled damage **for each due
trigger**. A fixed amount (as in Acid Arrow's previously declared delayed dice)
is stored and cannot be replaced with a different number at resolution. When a
repeat save accompanies damage, they are one atomic due event; on a successful
save damage is zero unless `half_on_success` is explicitly true. All damage goes
through the existing damage/resistance/concentration pipeline.

For instance, a due event might be:

```json
{"id":"<generated>","effect_id":"<source>","type":"effect_save_damage_due",
 "effect":"Radiant field","target":"Mara","status":"pending",
 "turn":"5:1:mara:end","ability":"con","dc":15,
 "amount":null,"damage_type":"radiant","half_on_success":true}
```

Once the player reports their Constitution saving throw total of 18 and a damage
roll of 13, the DM/tool can submit:

```json
{"event_id":"<generated>","target":"Mara","player_total":18,"damage":13}
```

This results in 6 radiant damage before target defenses, because the save
succeeds and `half_on_success` is true. The adjudication is persistent and
replay-safe. The DM may instead send `{"event_id":"<generated>",
"dismiss":true}` if the effect was not applicable.

## Important spell boundaries

This **does not automatically convert** Moonbeam, Spirit Guardians, Heat Metal,
or Call Lightning. Their complete behavior requires additional mechanics:

- **Moonbeam:** a tracked cylinder; appearance, movement, entering, and end-turn
  triggers; one saving throw per affected creature per turn; shapechange rules.
- **Spirit Guardians:** moving emanation and restricted movement, per-turn
  damage, eligible creatures, and target/area confirmation.
- **Heat Metal:** an identified metal object and contact, subsequent Bonus
  Actions, damage and behavioral consequences.
- **Call Lightning:** storm-cloud placement, further Magic actions, and an area
  target plan at each activation. It does not automatically damage every turn.

The queue provides the *delivery and acknowledgement* portion. Later updates
can enqueue due events **only after the DM confirms the trigger and targets**.
A turn-based `start_persistent_effect` trigger should not be used as a shortcut
for spells whose damage is conditional on position or a new casting action.

### Follow-up capabilities

- Zone/object presence and independent triggering, with once-per-creature-per-turn
  deduplication across multiple ways of entering an area.
- Per-turn spell action/Bonus Action activation and caster-dependent movement.
- Lifecycle for ending, moving, and dismissing world zones with concentration.
- Optional game-time clock for effects outside combat.
- Bounded archival/compaction of acknowledged events for very long encounters.

The queue tracks **due** and **resolved** work; it does not claim exactly-once
storage writes across process crashes without a transactional save backend. A
successful tool resolution changes HP and event status before a single
`save_party()` call; failed preflight leaves both unchanged.

## Explicit combat turn phases

The encounter now persists `turn_phase` as `start_turn`, `active_turn`, or
`end_turn`. Boundaries do not impose an arbitrary order on movement, attacks,
Bonus Actions, or other activities **within** `active_turn`: the SRD permits
movement before and after actions, subject to available speed and resources.
Reactions may interrupt another creature's turn and refresh at the start of
*the reactor's* next turn.

- `start_turn`: the engine resets turn budgets, processes start-turn conditions,
  concentration duration, and creates any start-triggered effect events.
  Pending events must be acknowledged before the action window opens.
- `active_turn`: ordinary actions, Bonus Actions, and individual segments of
  movement can be interleaved. `combat_event` with `operation: "move"` and
  `distance` tracks remaining feet; players remain on the honor system for
  movement overruns. `operation: "phase", phase: "active_turn"` explicitly
  opens the action window (or an action does so if the start boundary is clear).
- `end_turn`: `combat_event` with `operation: "phase", phase: "end_turn"`
  triggers end-of-turn effects once and persists this boundary. `next_turn`
  can also close the current turn, but **cannot advance initiative while any
  due effect events remain pending**. Use `resolve_effect_event` with a reported
  save/damage total, or `dismiss: true` after DM confirmation. Retry is safe:
  the boundary cannot generate a second event or decrement the same duration.

Example tool calls:

```json
{"operation":"phase","actor":"Mara","phase":"active_turn"}
{"operation":"move","actor":"Mara","distance":10}
{"operation":"action","actor":"Mara","kind":"bonus_action"}
{"operation":"move","actor":"Mara","distance":15}
{"operation":"phase","actor":"Mara","phase":"end_turn"}
```

`next_turn` still works as a compact convenience when no event is due; it
closes the turn and moves initiative in one request. When a triggered event is
pending, the result has `status: "awaiting_effect_events"` and includes its
IDs so the DM can resolve them before proceeding. A new initiative turn
persists `start_turn` and delivers its effects before any next actions.

**Limitations:** Reactions still rely on an explicit DM-supplied trigger;
movement has no grid or terrain-cost validator. Player action counts are
recorded as advisory, not enforced as a hard stop. The queue does not yet
represent optional reaction-declaration windows that pause an in-progress
attack before damage, nor does it automatically activate Moonbeam, Spirit
Guardians, Heat Metal, or Call Lightning without confirmed targets and their
special trigger rules.
