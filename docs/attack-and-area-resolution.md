# Shared action and area resolution

All supported single attacks (weapon, spell, projectile, chain, Acid Arrow,
summoned attacks, and the structured/legacy monster attack tools) call
`engines.rules.action_resolution.resolve_attack`. The resolver checks numeric
AC, natural 1/20 and the source-owned status roll modifiers. **Players submit
final totals** including Bane/other dice; the DM rolls monster status dice.
`preflight_action` checks incapacitation and StatusEffect action restrictions
at the action boundary, before damage or spending resources. This is *not*
a complete reaction-interrupt transaction for every legacy tool: Shield and
Counterspell still require their existing windows/DM confirmation.

`engines.rules.area_targeting.resolve_area_membership` validates every
DM-confirmed area target, rejects unknown names and intra-area duplicates,
and deduplicates overlaps. The area spell resolver uses it as its sole area
membership function. `positioned_area_membership` can compute membership for
simple planar circles and axis-aligned squares when **all** combatants have
DM-entered `position` coordinates (feet). Otherwise it fails closed and asks
for explicitly confirmed area lists. It does not infer line of sight, reach,
cover, object occupancy, 3D geometry, or exact grid template rules.

Example encounter coordinate and positioned targeting calls:

```json
{"operation": "set_position", "actor": "Eryn", "target": "Sailor 1", "x": 10, "y": 5, "confirmed": true}
```

```json
{"kind": "spell", "id": "ice_knife", "actor": "Eryn", "targets_confirmed": true,
 "area_geometry": [{"shape": "circle", "center": [10, 5], "radius": 5}],
 "initial_target": "Sailor 1", "hit_total": 16, "save_dc": 15,
 "area_damage": {"cold": 8}}
```

This positioned form is only legal when **every** combatant has an explicit
position, and the confirmed spell area can be modeled by a simple circle or
square. For unknown positions or other shapes use `areas` and DM adjudication.
`set_position` is a DM bookkeeping operation, not free travel.

Other executable spells declaring `mechanics.dm_confirmed_area`, such as
Entangle and Slow, can also use a **single** `area_geometry` record instead
of explicit `targets`, provided their specific area can be faithfully represented
by the chosen shape. For Entangle, keep the separately required `area_location`.
The engine excludes the caster only when the spell definition says so.
At least one eligible known-position target is currently required by these
single-target-list effect graphs; area-only creation with zero targets remains
a separate world-state limitation.
