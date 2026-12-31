# Group 2 behavioral statuses — SRD 5.2.1

`catalog_action` remains the spell execution entry point. This batch converts **Fear**, **Confusion**, and **Compulsion** to source-linked `StatusEffect` instances and reuses the encounter event queue, concentration ownership and action preflight. No separate spellcasting tool is introduced.

## Generic contracts

- `behavior: "confused_d10"`, with `trigger_at: "start"`, queues a **single, durable** start-of-turn behavior event. `resolve_effect_event` rolls a DM d10 (and a d4 for random movement), persists the choice and returns it. Unresolved behavior blocks actions/movement; resolved behavior is checked at action boundaries. The DM still chooses a legal random melee target and confirms physical movement.
- `save_at: "end"` permits end-turn repeated saves on the **same effect** that has a start-turn behavior trigger. On success, existing `end_on_save_success` removes the exact effect source, not unrelated effects.
- `save_gate: "line_of_sight_broken"` requires the DM to send `gate_confirmed: true/false` with `resolve_effect_event`. False resolves the due event **without a save**; true allows the save. Unknown line of sight cannot silently grant a roll.
- `post_move_save` plus `directed_movement` stores a save to be queued **only** when the DM confirms directed movement with `combat_event.status_movement_complete`.
- `forced_dash`, `no_bonus_actions`, `no_reactions` and declared action names enforce available action choices. `combat_event.action` may include `declared_action: "Dash"` or `"Melee Attack"`. For Fear's exceptional no-route case, the DM can set `no_safe_route: true` and `confirmed: true`.

## Example: Fear

Cast `fear` via `catalog_action` with `targets_confirmed: true` and actual targets of the 30-foot cone. On a failed Wisdom save it registers Frightened and forced Dash. At the target's end turn, resolve `effect_save_due` with `gate_confirmed: false` when the caster remains in sight; a save is allowed only with `gate_confirmed: true` when line of sight is lost. The DM must also adjudicate dropped held objects and the safest route.

## Example: Confusion

Cast via `catalog_action` with `targets_confirmed: true` and confirmed sphere targets. At the target's next start turn, resolve `effect_behavior_due` using `resolve_effect_event`. The DM rolls d10: 1 means movement in random cardinal direction (another DM d4); 2–6 no action/movement; 7–8 one melee Attack against a DM-confirmed random creature in reach; 9–10 free choice. No Bonus Actions or Reactions while affected. A separate end-turn `effect_save_due` is resolved normally. Upcasting expands the area radius; **the DM confirms actual area membership** (position-based radius can be used when available). The engine does not invent a target or path.

## Example: Compulsion

After casting `compulsion` and failing the initial Wisdom save, use:

```json
{"operation":"direct_status","actor":"Eryn","effect_id":"<instance-id>","direction":"north"}
```

This spends the caster's Bonus Action and sets the direction for all linked targets of that casting. The DM confirms the safest movement during the target's turn, records movement normally, then calls:

```json
{"operation":"status_movement_complete","actor":"Ghoul","effect_id":"<instance-id>","confirmed":true}
```

That queues one Wisdom save under the existing `resolve_effect_event` tool. No end-turn save is invented without directed movement. Do not infer exact path, direction validity under walls, or movement distance.

## Boundaries

These spells are **partially DM-confirmed**, not autonomous tactical AI. Frightened's line-of-sight roll disadvantages and movement-to-source checks, Charmed's attack-target restriction, item dropping, random reachable targets, and precise movement paths still require DM adjudication where they are not already enforced. All player rolls remain player-reported. Expiration and concentration cleanup remain source-specific.
