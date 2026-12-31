# StatusEffect — source-owned spell statuses

Each instance lives in the existing persisted `effect_state.active_effects` list;
there is no parallel expiry clock. `StatusEffect` (in `engines/rules/status_effects.py`)
models sources and typed modifiers, restrictions, escape actions, and terrain.
Concentration grouping, duration expiry, and condition cleanup reuse the
persistent-effects engine. Equal conditions from separate sources are preserved.

## Implemented spell graphs

* **Bane:** CHA save; failed targets take a 1d4 penalty on attack rolls and
  saving throws. The DM engine rolls monsters' penalty dice; player-provided
  totals include their own penalties, and the resolver reports the source.
* **Slow:** WIS save; half speed, -2 AC and DEX saves, no reactions,
  action-or-bonus action restriction, one-attack restriction, 25% somatic failure,
  end-turn WIS save. NPC budget enforcement; player actions honor reported play.
* **Entangle:** One named, DM-confirmed 20-foot-square difficult-terrain record
  remains while concentration lasts, *even if every creature saves*. Initial
  STR save for each affected creature other than the caster. On failure a
  source-owned Restrained condition is applied. `combat_event` with
  `operation=escape_status`, `actor`, `effect_id`, and `player_total` (player)
  or `check_bonus` (DM-confirmed NPC Athletics modifier) spends an Action and
  makes the Strength (Athletics) escape check against the casting DC. Successful
  escape removes that single source, not the ongoing difficult terrain.

`catalog_action` remains the single primary casting interface. Supply
`targets_confirmed: true` and `area_location` for Entangle, and
`targets_confirmed: true` for Slow. Area membership and range remain DM
adjudications; the engine never infers grid coordinates or affected creatures.

## Current boundaries

Effects that alter player attack/save totals are described, not recalculated:
players report final totals on the honor system. Monster modifiers are rolled
by Python. Source-owned terrain is a queryable, saved record, not a tactical
pathfinding grid. `combat_event` movement accepts DM-confirmed `difficult_terrain_feet`;
those feet cost double movement, and Slow halves the movement budget. NPC attacks through the structured monster-attack tool honor
Bane; legacy attack entry points still require integration with the central
roll modifier. NPC multiattack and spellcasting paths should be checked before
claiming universal action-rule enforcement.
