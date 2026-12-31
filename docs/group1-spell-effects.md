# Group 1: executable and tracked SRD spell effects

This batch converts the 23 spells in the first priority classification. Every
entry has a validated effect graph. Roll totals, slots, target eligibility, and
geometry remain declarations from players/DM, not inferred facts.

## Mechanical effects

- **Blight:** CON save, Plant creature auto-failure only when the creature type
  is available in combat state; +1d8 per upcast slot. A noncreature plant is
  **world adjudication**, not a fabricated monster.
- **Chill Touch, Ray of Frost, Shocking Grasp, Starry Wisp, Ray of Sickness:**
  typed damage and named, caster-relative rider instances. One exception is
  a target's next-turn Opportunity Attack restriction; the combat coordinator
  checks `has_restriction` for predeclared Opportunity Attacks; other DM-initiated
  opportunity attacks must honor the same restriction.
- **Color Spray:** CON save with a timed Blinded condition. The DM supplies
  every creature in the 15-foot cone.
- **Vicious Mockery:** WIS save, typed damage and next-attack disadvantage
  recorded as a status. Monster attack rolls consume the restriction and roll twice;
  player attack totals remain player-reported (the response flags disadvantage).
- **Spare the Dying:** zero HP and not dead checks, Stable condition.
- **Mage Armor:** requires DEX score and no equipped catalog armor; applies
  a reversible, nonnegative AC delta toward 13 + DEX modifier + shield bonus.
  External AC overrides must be confirmed by the DM. The spell expires when
  catalog body armor is equipped; equipment-only armor AC remains an explicit
  preview, never a replacement for the saved character AC.
- **Protection from Energy, Stoneskin:** typed resistances handled by normal
  damage defense pipeline, automatically removed with concentration expiry.
- **Guidance:** requires selected skill; records +1d4 to checks using it,
  player rolls reported via the usual check workflow. It is **not one-use**.
- **Resistance:** requires selected damage type; tracks once-per-turn 1d4
  reduction, with the player's reported die adjudicated by the DM. The damage
  pipeline **does not** halve this damage type; it awaits a DM-confirmed,
  player-reported 1d4 reduction, tracked in the effect record.
- **Darkvision, See Invisibility, Tongues, True Seeing, Comprehend Languages,
  Water Breathing, Jump, Spider Climb, Pass without Trace:** typed time-limited
  capabilities or modifiers; spatial, skill, movement and language outcomes
  remain DM-confirmed, never invented.

## Caveats

The library does not yet own a campaign clock, a complete equipment/armor
formula engine, or full opportunity/attack-roll reaction interception. Typed
spell capabilities are persisted for these systems, and **do not imply automatic
rules enforcement**. Duration `rounds` ticks only inside combat. Outside combat
requires explicit DM time progression. `catalog_action` remains the primary
spell tool. All changes must be audited against the official spell descriptions.
