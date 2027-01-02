# Group 2 behavioral statuses — SRD 5.2.1

`catalog_action` remains the spell execution entry point. This batch converts **Fear**, **Confusion**, and **Compulsion** to source-linked `StatusEffect` instances and reuses declarative triggers, concentration ownership and action preflight. No separate spellcasting tool is introduced.

## Declarative contracts

Fear uses a turn-end `dm_adjudication` operation to confirm broken line of sight, then conditionally requests a Wisdom save. Confusion uses a turn-start `turn_behavior` operation with the existing `confused_d10` table and a turn-end saving throw. Successful repeated saves expire the exact effect instance. Compulsion uses a `movement_completed` trigger. Player rolls and DM decisions resume through `submit_resolution`.

The DM confirms legal paths, reachable targets, dropped objects and area membership. Existing action restrictions remain in force.

## Example: Compulsion

After casting `compulsion` and failing the initial Wisdom save, use:

```json
{"operation":"direct_status","actor":"Eryn","effect_id":"<instance-id>","direction":"north"}
```

This spends the caster's Bonus Action and sets the direction for all linked targets of that casting. The DM confirms the safest movement during the target's turn, records movement normally, then calls:

```json
{"operation":"status_movement_complete","actor":"Ghoul","effect_id":"<instance-id>","confirmed":true}
```

That dispatches one Wisdom save through the shared operation sequence. No end-turn save is invented without directed movement. Do not infer exact path, direction validity under walls, or movement distance.

## Boundaries

These spells are **partially DM-confirmed**, not autonomous tactical AI. Frightened's line-of-sight roll disadvantages and movement-to-source checks, Charmed's attack-target restriction, item dropping, random reachable targets, and precise movement paths still require DM adjudication where they are not already enforced. All player rolls remain player-reported. Expiration and concentration cleanup remain source-specific.
