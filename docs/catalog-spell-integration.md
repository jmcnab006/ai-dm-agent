# Spell integration: reaction preflight, concentration, exploration

`catalog_action` remains the **primary spell casting entry point**. `reaction_window` and `combat_event` remain general-purpose reaction/turn mechanics, not alternative casting paths. The fully regenerated audit is `reports/spell_effect_contracts.md` (`python scripts/audit_spell_effect_contracts.py`).

## Deterministic preflight

For **executable catalog spells in active combat**, `catalog_action` first checks whether any *eligible enemy* spell-declaration policy exists. When none matches, casting continues without pausing. With a matching `ask` policy, the caster's action is not executed; the engine returns `confirmation_required` unless `reactions_confirmed=true` (DM has independently verified trigger, range, sight and legality). Upon confirmation the call returns `reaction_prompt`, containing a persisted window ID. Resolve that window with `resolve_reaction_window`; replay the **exact same** `catalog_action` arguments to continue (or receive a countered result). The window records a scoped, bounded clearance so repeated preflight does not loop. No arbitrary action is replayed automatically. Counterspell's Constitution save still requires independent resolution; declaring Counterspell does not imply it succeeds.

Direct spell-attack hits against player combatants also preflight `incoming_attack_hit` policies, after the original attack total is supplied. Authorized, legal automatic Shield reactions can protect the target immediately without an extra prompt. Matching ask policies pause before damage. Attack geometry, legality and casting permissions are always DM-confirmed. Manual spells and general monster action tools retain their original adjudication/interrupt contracts; these are not yet fully intercepted by this path.

## Persistent spells

`start_persistent_effect` can now attach reversible `ac_bonus` and `speed_bonus`, and descriptive `guidance`, to bounded duration instances. All targets of **one casting** share one concentration group ID, owned by the caster. Changing concentration immediately expires prior effects and reverts their mechanical modifiers. Damage, incapacitation and the duration clock can end concentration. Replacing a copy of the same named effect on one creature does not stack its modifier. Unknown durations and target eligibility are **not** guessed.

`Bless` has a timed concentration record and preserves the player's own +1d4 rolls; it checks upcast target caps. `Shield of Faith` adds +2 AC for its timed concentration duration. `Longstrider` adds 10 feet of speed and supports extra upcast targets. All three can be cast in or out of combat on declared eligible targets, but require the DM to confirm range, willingness, positioning, and components. Outside combat the spell duration is stored but **not decremented** without a campaign clock; the DM must end it when sufficient time passes.

## Exploration effects

A safe whitelist of already-defined, player-targeted graphs now works without an encounter: HP healing, temporary HP, condition removal and timed persistent effects. Immediate `Cure Wounds`, `Healing Word`, `Mass Cure Wounds`, `Mass Healing Word`, `Heal` and `False Life` benefit from this path. For unsupported effects, non-player targets, or area geometry, `catalog_action` returns narrative adjudication or asks for a legal target instead of inventing mechanical changes. Higher-slot graphs marked base-level-only still reject unsupported upcasting. Multitarget healing still uses one shared roll.

Character `conditions`, `effect_state`, `concentration` and pending concentration DC are canonical saved attributes; combat initialization and conclusion synchronize the player state. Damage via `update_hp` during exploration creates a player-reported concentration save; it can be answered using `combat_event` operation `concentration_save` with `actor` and `player_total`, without initiating combat. Reaching zero HP breaks concentration immediately. No AI/player saving-throw roll is invented.

## Open gaps

- World objects, zones, travel and complex conditions are still often manually adjudicated; merely recording a duration does not automate spatial effects.
- The reaction preflight path covers executable `catalog_action` spells, not every weapon attack, monster special ability, reaction trigger, or nested reaction.
- Full timekeeping outside combat, concentration/ongoing-effect impacts from every possible alternative HP mutation, and formal action-ID replay/deduplication remain future extensions.
- A caster/target's equipment, class features, spell slots and the actual target geometry remain player/DM declarations. Player honor-system rolls are not supplanted by the engine.
