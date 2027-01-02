# Persistent triggers and unresolved effect events

Automatic recurring or delayed damage uses `start_persistent_effect` with a
`turn_started` or `turn_ended` trigger, an `apply_damage` operation, and an
optional usage limit. Damage is applied through the shared registry and is not
queued. The turn token prevents duplicate activation on the same boundary.

The remaining `CombatState.effect_events` queue holds repeated saving throws
and turn behavior. Resolve these through `submit_resolution` with operation
`resolve_effect_event`, supplying the event ID and player saving throw total
when required. Completed events cannot be resolved again.

Combined save-and-damage triggers require a general resumable operation stack
and are not supported by the automatic turn damage contract yet. Area geometry,
movement and eligibility must still be adjudicated; do not approximate area
spells as unconditional damage to a creature every turn.

Upgrade only when no legacy damage events or damage-only persistent effects
remain active. No migration or compatibility wrapper is provided.
