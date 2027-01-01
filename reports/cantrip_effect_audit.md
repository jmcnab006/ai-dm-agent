# SRD 5.2.1 cantrip effect audit

**A registered effect graph is not proof of full automation.**
The DM still confirms geometry, line of sight, and world-object changes.

Total: 27; mechanical: 9, partial: 10, adjudicated: 8, manual: 0

| ID | Spell | Coverage | Catalog resolution | Remaining work / notes |
|---|---|---|---|---|
| acid_splash | Acid Splash | mechanical | effects | Damage and save use generic resolver; verify partial-cover/target placement with DM. |
| chill_touch | Chill Touch | mechanical | effects | Damage and no-healing restriction implemented; creature/object targeting remains DM-confirmed. |
| dancing_lights | Dancing Lights | partial | effects | One concentration-linked group of movable lights, DM-confirmed positions; no automated vision or range geometry. |
| druidcraft | Druidcraft | adjudicated | effects | Minor environmental choice; DM adjudication, not world-state automation. |
| eldritch_blast | Eldritch Blast | mechanical | effects | Independent beams with level scaling; DM confirms each target. |
| elementalism | Elementalism | adjudicated | effects | Minor elemental choice; DM adjudication, no object/terrain mutation. |
| fire_bolt | Fire Bolt | partial | effects | Fire damage and cantrip scaling implemented; ignition of unattended flammables awaits world objects. |
| guidance | Guidance | mechanical | effects | Duration/concentration/skill choice tracked; automatic after_roll trigger adds 1d4. |
| light | Light | partial | effects | Object-bound light, 1h expiry, replacement supported; obscuration and nonparty target eligibility DM-confirmed. |
| mage_hand | Mage Hand | adjudicated | effects | DM adjudication of hand manipulation; timed hand position/object state untracked. |
| mending | Mending | adjudicated | effects | DM adjudication of repairs; no authoritative world-object condition model. |
| message | Message | adjudicated | effects | DM adjudication of communication, range and barriers. |
| minor_illusion | Minor Illusion | adjudicated | effects | Existing DM-adjudication operation; duration and discovery remain DM-managed. |
| poison_spray | Poison Spray | mechanical | effects | Spell attack and level-scaling poison damage supported. |
| prestidigitation | Prestidigitation | adjudicated | effects | Chosen effect DM-adjudicated; three-effect cap and durations remain manual. |
| produce_flame | Produce Flame | partial | effects | Held light and separate declared hurl attack; player includes scaling in damage total. |
| ray_of_frost | Ray of Frost | mechanical | effects | Damage and caster-relative speed penalty supported. |
| resistance | Resistance | mechanical | effects | Concentration and DM-rolled once-per-turn damage reduction supported. |
| sacred_flame | Sacred Flame | partial | effects | Damage and Dexterity save supported; half and three-quarters cover ignored; visibility DM-confirmed. |
| shillelagh | Shillelagh | partial | effects | Instance-bound die and ability overrides with timed/unequip cleanup; player declares final attack and damage totals. |
| shocking_grasp | Shocking Grasp | partial | effects | Damage and OA restriction tracked until the target’s next turn starts; universal OA enforcement still needs review. |
| sorcerous_burst | Sorcerous Burst | mechanical | effects | Player reports final burst damage including extra d8s; selected damage type and normal hit/defense mechanics are enforced. |
| spare_the_dying | Spare the Dying | mechanical | effects | Zero-HP stabilization through existing handler. |
| starry_wisp | Starry Wisp | partial | effects | Damage and light/invisibility status tracked; visibility interaction remains DM-confirmed. |
| thaumaturgy | Thaumaturgy | adjudicated | effects | Chosen wonder DM-adjudicated; three-effect cap/durations and Intimidation advantage need timed world/status tracking. |
| true_strike | True Strike | partial | effects | Player supplies weapon attack/damage with spellcasting modifier and upgrades; DM confirms proficiency and eligible weapon. |
| vicious_mockery | Vicious Mockery | partial | effects | Psychic damage and next-attack disadvantage tracked until the target’s next turn ends; confirm all attack paths consume it. |
