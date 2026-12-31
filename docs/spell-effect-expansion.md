# SRD 5.2.1 spell effects — conservative automation expansion

This update promotes eight more spells to deterministic **immediate** effects, on top of the seven that were already executable (including Fire Bolt). The selection was checked against the actual imported SRD descriptions and the existing handler registry. Everything else stays `manual`; see [`../reports/spell_effect_coverage.md`](../reports/spell_effect_coverage.md) for all remaining names and the most likely engineering workstream.

## Converted entries

| Spell | Engine behavior | Remaining adjudication |
| --- | --- | --- |
| Acid Splash | Dexterity save; acid damage on failure, no damage on success; level-scaled cantrip | Choose creatures within the sphere |
| Sacred Flame | Dexterity save; radiant damage on failure; level-scaled cantrip | Cover exceptions and visibility |
| Poison Spray | Spell attack against AC; poison damage on hit; level-scaled cantrip | Attack total and target validity |
| Inflict Wounds | Constitution save; necrotic damage, half on success | Touch, upcast slots |
| Hellish Rebuke | Dexterity save; fire damage, half on success | Reaction trigger, upcast slots |
| Circle of Death | Constitution save; necrotic damage, half on success | Area selection, components, upcast slots |
| False Life | Caster only; nonstacking temporary hit points | Upcast slots |
| Heal | Restore 70 HP, capped at max; end Blinded, Deafened and Poisoned | Targeting, upcast slots |

The engine now applies `mechanics.damage_dice_by_level` to **all** executable damage cantrips, not just spell attacks. A supplied `damage` total still takes precedence and is never rerolled. For cantrips with saves, a successful save can produce zero damage or half damage as specified by the catalog graph.

For new `executable_base_level_only` entries, passing an explicit higher `slot_level` returns `narrative_adjudication` before changing HP or conditions. This is deliberate: silently applying base damage to an upcast spell would produce an incorrect result. If the player declares an upcast without a `slot_level` in the tool call, the DM must still identify that discrepancy; no spell-slot accounting is in this phase.

The `self_only` metadata protects self-targeted effects from being applied to an arbitrary target. **Do not** infer this rule solely from a `range: Self` string: Self can be the origin of an area spell such as Burning Hands.

## Sample calls

```json
{"kind":"spell","id":"poison_spray","actor":"Lyra","targets":["Zombie 1"],"hit_total":14,"damage":7}
```

```json
{"kind":"spell","id":"acid_splash","actor":"Lyra","targets":["Zombie 1"],"save_dc":14,"damage":8}
```

```json
{"kind":"spell","id":"false_life","actor":"Lyra","targets":["Lyra"]}
```

```json
{"kind":"spell","id":"inflict_wounds","actor":"Lyra","targets":["Zombie 1"],"slot_level":3}
```

The last call **does not damage** the target; it returns manual adjudication until data-driven upcast scaling is supported.

## Recommended implementation roadmap

1. **Caster modifier and upcast formulas.** Add bounded data operations for `dice + casting ability modifier` and spell-slot increments. Then convert Cure Wounds, Healing Word, Mass Healing Word, Mass Cure Wounds, and more.
2. **Typed duration/trigger lifecycle.** Tie spell effects to concentration, round expiration, repeat saves, attacks and damage taken. This unlocks Hold Person, Blindness/Deafness, Ray of Sickness, Ray of Frost, and ongoing damage spells without permanent effects.
3. **Multi-component and multi-attack spell execution.** Resolve separate damage types and per-projectile hit rolls/targets. This enables Scorching Ray, Magic Missile (including Shield), Ice Knife, Flame Strike, and Meteor Swarm without averaging or silently dropping parts.
4. **Choice-based effects and conditional targeting.** Add bounded choice inputs, creature-type predicates, conditional saves, and target caps. Use these for Blight, Chromatic Orb, condition removal, and branch-specific spell consequences.
5. **World-state and discovery integration.** Model containers, spatial effects, objects, movement, light, terrain, summoned creatures, information reveal and social effects. Keep qualitative spells manual until these exist.

Only data-driven operations should execute combat mechanics; new effects should be implemented through generic, tested handlers, not spell-specific Python branches. Run `python scripts/audit_srd_spell_effects.py` to regenerate the manual spell triage after future conversions.
