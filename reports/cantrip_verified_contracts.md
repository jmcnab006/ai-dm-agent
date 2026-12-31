# Cantrip execution contracts — SRD 5.2.1

Verified against the catalog and executable effect-operation validator.
The coverage descriptions distinguish mechanical execution from DM adjudication.

**Concentration:** one group per caster. Shared reconciliation removes replaced status
effects, environmental lights, and their HUD representations in and out of combat.

**Damage:** fixed types are authoritative; caster-selected types are validated.
Produce Flame uses a persistent light and a separate repeatable fire hurl.
For True Strike, players report weapon-based final damage and type; mixed
weapon/radiant damage needs component-aware resolution when the weapon type
differs from radiant at levels 5+. Do not assume it is fully automated.

**Timed narrative spells:** Mage Hand, Minor Illusion, Prestidigitation,
Thaumaturgy, and Message still use bounded DM adjudication; their ongoing
world-object/scene consequences are not automatically persisted or displayed.
This is a remaining gap, not a completed mechanical effect.

| ID | Name | Coverage | Catalog duration | Concentration | Damage types | Notes |
|---|---|---|---|---|---|---|
| acid_splash | Acid Splash | mechanical | Instantaneous | no | acid | Damage and save use generic resolver; verify partial-cover/target placement with DM. |
| chill_touch | Chill Touch | mechanical | Instantaneous | no | necrotic | Damage and no-healing restriction implemented; creature/object targeting remains DM-confirmed. |
| dancing_lights | Dancing Lights | partial | Concentration, up to 1 minute | yes | — | One concentration-linked group of movable lights, DM-confirmed positions; no automated vision or range geometry. |
| druidcraft | Druidcraft | adjudicated | Instantaneous | no | — | Minor environmental choice; DM adjudication, not world-state automation. |
| eldritch_blast | Eldritch Blast | mechanical | Instantaneous | no | force | Independent beams with level scaling; DM confirms each target. |
| elementalism | Elementalism | adjudicated | Instantaneous | no | — | Minor elemental choice; DM adjudication, no object/terrain mutation. |
| fire_bolt | Fire Bolt | partial | Instantaneous | no | fire | Fire damage and cantrip scaling implemented; ignition of unattended flammables awaits world objects. |
| guidance | Guidance | partial | Concentration, up to 1 minute | yes | — | Duration/concentration/skill choice tracked; +1d4 checks still reported by player. |
| light | Light | partial | 1 hour | no | — | Object-bound light, 1h expiry, replacement supported; obscuration and nonparty target eligibility DM-confirmed. |
| mage_hand | Mage Hand | adjudicated | 1 minute | no | — | DM adjudication of hand manipulation; timed hand position/object state untracked. |
| mending | Mending | adjudicated | Instantaneous | no | — | DM adjudication of repairs; no authoritative world-object condition model. |
| message | Message | adjudicated | 1 round | no | — | DM adjudication of communication, range and barriers. |
| minor_illusion | Minor Illusion | adjudicated | 1 minute | no | — | Existing DM-adjudication operation; duration and discovery remain DM-managed. |
| poison_spray | Poison Spray | mechanical | Instantaneous | no | poison | Spell attack and level-scaling poison damage supported. |
| prestidigitation | Prestidigitation | adjudicated | Up to 1 hour | no | — | Chosen effect DM-adjudicated; three-effect cap and durations remain manual. |
| produce_flame | Produce Flame | partial | 10 minutes | no | fire (hurl) | Held light and separate declared hurl attack; player includes scaling in damage total. |
| ray_of_frost | Ray of Frost | mechanical | Instantaneous | no | cold | Damage and caster-relative speed penalty supported. |
| resistance | Resistance | mechanical | Concentration, up to 1 minute | yes | — | Concentration and DM-rolled once-per-turn damage reduction supported. |
| sacred_flame | Sacred Flame | partial | Instantaneous | no | radiant | Damage and Dexterity save supported; full cover exception needs DM confirmation. |
| shillelagh | Shillelagh | partial | 1 minute | no | — | Instance-bound die and ability overrides with timed/unequip cleanup; player declares final attack and damage totals. |
| shocking_grasp | Shocking Grasp | partial | Instantaneous | no | lightning | Damage and temporary OA restriction tracked; universal OA enforcement still needs review. |
| sorcerous_burst | Sorcerous Burst | mechanical | Instantaneous | no | acid, cold, fire, lightning, poison, psychic, thunder | Player reports final burst damage including extra d8s; selected damage type and normal hit/defense mechanics are enforced. |
| spare_the_dying | Spare the Dying | mechanical | Instantaneous | no | — | Zero-HP stabilization through existing handler. |
| starry_wisp | Starry Wisp | partial | Instantaneous | no | radiant | Damage and light/invisibility status tracked; visibility interaction remains DM-confirmed. |
| thaumaturgy | Thaumaturgy | adjudicated | Up to 1 minute | no | — | Chosen wonder DM-adjudicated; three-effect cap/durations and Intimidation advantage need timed world/status tracking. |
| true_strike | True Strike | partial | Instantaneous | no | bludgeoning, piercing, radiant, slashing | Player supplies weapon attack/damage with spellcasting modifier and upgrades; DM confirms proficiency and eligible weapon. |
| vicious_mockery | Vicious Mockery | partial | Instantaneous | no | psychic | Psychic damage and next-attack disadvantage tracked; confirm all attack paths consume it. |
