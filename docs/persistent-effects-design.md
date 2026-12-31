# Persistent effects / SRD sustained-spell roadmap

## Scope and data contracts

All four core catalogs have JSON Schemas (`rules/schema/{spell,item,monster,character}.schema.json`). **Catalog definitions** and **runtime status** differ: a spell describes potential effects; a combatant stores the active instance. `character.schema.json` accepts user-defined class, subclass, species, lineage, skills and feat names, and matches runtime `Character` ability-score arrays. Enums on examples are not closed ruleset lists.

`effect_state.active_effects` stores instances with a unique ID, name, source, caster, optional turn duration, start/end timing, repeated-save request, declared delayed damage and concentration linkage. `start_persistent_effect` is a generic catalog effect operation. No spell-specific code is required.

**Authority boundary:** turn triggers emit `effect_save_due` / `effect_damage_due` events; they do not roll player dice or directly apply damage. Future resolver phases must acknowledge events once, accept reported player totals, apply defenses and synchronize HP; event IDs and a durable queued-event state are required before enabling automatic recurring damage.

## Concentration

Concentration is *not* an SRD condition; it is a separate resource/exclusive spell link. The HUD shows both statuses and concentration together under **Effects**. Linked effects expire when the caster changes/loses concentration, when the target's duration ends, or when the spell is removed. Effects currently live in the encounter's Combatant snapshot only; reliable exploration spells need character-level persistence and a campaign clock.

## Conversion plan for the 77 sustained/delayed spells

1. **Ready to model as timed descriptors, but not full automation:** Alarm, Disguise Self, Light, Longstrider, Water Breathing, Telepathic Bond, Tiny Hut. Their world-state and time-of-day benefits still need adjudication; no automatic speed/AC/location changes are made.
2. **Timed condition + repeat saves:** Blindness/Deafness, Hold Person, Hold Monster, Charm Person, Charm Monster, Slow, Confusion, Dominate Person/Beast/Monster, Entangle. Require target choices, save timing and condition-specific rules before conversion.
3. **Periodic damage or delayed attacks:** Moonbeam, Spirit Guardians, Heat Metal, Call Lightning, Black Tentacles, Searing Smite, Storm of Vengeance, Tsunami. Require spatial triggers, recurring save/damage queue, target movement and damage/defense application.
4. **Concentration and stat modification:** Barkskin, Haste, Greater Invisibility, Mage Armor, Magic Weapon, Stoneskin, Divine Favor, Hex, Hunter’s Mark, Warding Bond. Require reversible typed modifiers and safe expiry.
5. **Complex world-state/choices:** Control Water, Earthquake, Imprisonment, Sleet Storm, Rope Trick, Unseen Servant, Wind Walk, Zone of Truth. Require persistent world objects, targets, adjudication and calendar time.

Do not bulk-enable the 77 until each spell can enforce its restrictions, duration and saving-throw order. Implement in small reviewed batches with SRD page citations. Prefer a single normalized action/event envelope and token-lean result summaries in future phases.

## Follow-up steps

- Add stable event IDs, acknowledgement/deduplication, pending saves for multiple targets and restart-safe queues.
- Separate `expires_at` owner-turn from caster-turn and world-clock expiries.
- Link concentration across multiple targets and automatically remove all linked active instances when the caster drops it.
- Add reversible AC/speed/attack/status modifiers, explicit target eligibility, and combat/spell restrictions.
- Persist character effects and concentration independently of active combat, with a unified player HUD.
