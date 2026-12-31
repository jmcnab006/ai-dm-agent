# Casting resources, components and healing (SRD 5.2.1)

The spellcasting layer is **advisory by design**: player declarations establish spell slots and the availability of components. This engine does not deduct slots, spend costly materials, or forbid unlisted spells. `catalog_action` reports `casting` requirements for the DM, including verbal/somatic/material needs, an inventory-based *candidate* focus/pouch and whether explicit confirmation is needed. A focus is **not proof** that a particular caster can use it, and a focus never replaces consumed or priced materials. Silence, available hands, and actual proximity remain GM adjudications. `components_confirmed=true` only records a player's declaration; no items are removed.

Character `ability_scores` is ordered `[STR, DEX, CON, INT, WIS, CHA]`. For unambiguous single-class casters, the spellcasting modifier is derived from the associated ability. For multiclass or other feature-based spellcasting, set `spellcasting_ability` on the character (`str`, `dex`, `con`, `int`, `wis`, `cha`), or use the spell's `casting_stat`. When the score isn't available, the engine asks for the player's declared `healing` total instead of inventing a modifier.

## Safe healing subset

`Cure Wounds`, `Healing Word`, `Mass Cure Wounds`, and `Mass Healing Word` now use `mechanics.healing` plus `restore_hp`. Each has one shared healing roll (not a separate reroll for each target); `slot_level` controls the dice-count scaling per the 2024 SRD. `healing` can optionally carry the player's **complete** rolled total, including modifier, and will not be rerolled. The engine enforces at most six declared targets for mass heals, but target eligibility, visibility, range, valid slot availability and material usage remain player/GM responsibilities. HP is capped at maximum. Neither spell slots nor components are decremented.

Use: `catalog_action(kind="spell", id="healing_word", actor="Lyra", targets=["Lyra"], slot_level=3, healing=13)`.

## Remaining resource/casting spells

- **Condition/choice and state:** Lesser Restoration (pick exactly one condition), Greater Restoration (several non-condition options, consumed costly diamond dust), Power Word Heal (condition removal beyond HP), Prayer of Healing (short-rest and repeated restorative behavior).
- **High-level restoration/revival:** Mass Heal (700 HP allocation), Resurrection and True Resurrection (death/revival state and costly consumed materials).
- **Ongoing effects or special action lifecycle:** Alter Self, Arcane Hand, Flame Blade, Spiritual Weapon.
- **Special random/branching spell attacks:** Sorcerous Burst (extra d8s on rolling 8, bounded by casting modifier, chosen damage type).

These remain manual or DM-adjudicated because a partial HP-only conversion would silently lose important SRD mechanics. Future phases should add structured effect choice, persistent duration, multi-target budget allocation, revival state and trigger-based extra dice.
