# Manual Spell Effect Priorities — SRD 5.2.1

Source: current `rules/srd_5_2_1/spells/*.json` and existing engine operations. These are **engineering estimates**, not spell implementations. A Group 1 designation does not mean every rider is already automatic.

Of **339** spells, **282** remain manual: **Group 1 0**, **Group 2 196**, **Group 3 86**. Existing executable entries: **57**.

- **Group 1 — low effort:** Existing effect operations handle the core. Requires small contract, gating, or timed-status integration. Implement and test first.
- **Group 2 — moderate effort:** Most building blocks exist, but one reusable subsystem feature or special lifecycle is needed. Implement in mechanic-based batches.
- **Group 3 — design review:** Significant movement/world state, transformation, nuanced social/story rules, or multi-system consequences. Review the complete spell before converting.

**Safety bar:** Never mark a spell executable if its essential riders, targeting, saves, or duration could be silently omitted. Players report their own rolls, slots and choices; DM confirms geometry and exceptional cases.

## Group 1 (0 spells)

| Spell | Level | Proposed work |
|---|---:|---|

## Group 2 (196 spells)

| Spell | Level | Proposed work |
|---|---:|---|
| Aid (`aid`) | 2 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Alarm (`alarm`) | 1 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Animal Friendship (`animal_friendship`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Animal Messenger (`animal_messenger`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Animate Dead (`animate_dead`) | 3 | Creation/conjuration state exists; route through catalog_action with spell-specific guardrails. |
| Animate Objects (`animate_objects`) | 5 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Antilife Shell (`antilife_shell`) | 5 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Arcane Eye (`arcane_eye`) | 4 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Arcane Lock (`arcane_lock`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Arcane Sword (`arcane_sword`) | 7 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Arcanist’s Magic Aura (`arcanist_s_magic_aura`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Aura of Life (`aura_of_life`) | 4 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Bane (`bane`) | 1 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Banishment (`banishment`) | 4 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Barkskin (`barkskin`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Beacon of Hope (`beacon_of_hope`) | 3 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Bestow Curse (`bestow_curse`) | 3 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Black Tentacles (`black_tentacles`) | 4 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Blade Barrier (`blade_barrier`) | 6 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Blindness/Deafness (`blindness_deafness`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Blink (`blink`) | 3 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Blur (`blur`) | 2 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Call Lightning (`call_lightning`) | 3 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Calm Emotions (`calm_emotions`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Chain Lightning (`chain_lightning`) | 6 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Charm Monster (`charm_monster`) | 4 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Cloudkill (`cloudkill`) | 5 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Command (`command`) | 1 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Compulsion (`compulsion`) | 4 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Confusion (`confusion`) | 4 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Conjure Animals (`conjure_animals`) | 3 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Conjure Celestial (`conjure_celestial`) | 7 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Conjure Elemental (`conjure_elemental`) | 5 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Conjure Fey (`conjure_fey`) | 6 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Conjure Minor Elementals (`conjure_minor_elementals`) | 4 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Conjure Woodland Beings (`conjure_woodland_beings`) | 4 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Contagion (`contagion`) | 5 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Continual Flame (`continual_flame`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Counterspell (`counterspell`) | 3 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Create Food and Water (`create_food_and_water`) | 3 | Creation/conjuration state exists; route through catalog_action with spell-specific guardrails. |
| Create or Destroy Water (`create_or_destroy_water`) | 1 | Creation/conjuration state exists; route through catalog_action with spell-specific guardrails. |
| Create Undead (`create_undead`) | 6 | Creation/conjuration state exists; route through catalog_action with spell-specific guardrails. |
| Creation (`creation`) | 5 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Dancing Lights (`dancing_lights`) | 0 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Darkness (`darkness`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Daylight (`daylight`) | 3 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Death Ward (`death_ward`) | 4 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Delayed Blast Fireball (`delayed_blast_fireball`) | 7 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Detect Poison and Disease (`detect_poison_and_disease`) | 1 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Detect Thoughts (`detect_thoughts`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Disguise Self (`disguise_self`) | 1 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Dissonant Whispers (`dissonant_whispers`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Divine Favor (`divine_favor`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Divine Smite (`divine_smite`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Dominate Beast (`dominate_beast`) | 4 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Dominate Monster (`dominate_monster`) | 8 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Dominate Person (`dominate_person`) | 5 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Dragon’s Breath (`dragon_s_breath`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Enhance Ability (`enhance_ability`) | 2 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Enlarge/Reduce (`enlarge_reduce`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Ensnaring Strike (`ensnaring_strike`) | 1 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Entangle (`entangle`) | 1 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Enthrall (`enthrall`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Expeditious Retreat (`expeditious_retreat`) | 1 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Eyebite (`eyebite`) | 6 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Faerie Fire (`faerie_fire`) | 1 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Faithful Hound (`faithful_hound`) | 4 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Fear (`fear`) | 3 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Feather Fall (`feather_fall`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Find Familiar (`find_familiar`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Find Steed (`find_steed`) | 2 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Fire Shield (`fire_shield`) | 4 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Fire Storm (`fire_storm`) | 7 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Flame Blade (`flame_blade`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Flaming Sphere (`flaming_sphere`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Floating Disk (`floating_disk`) | 1 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Fly (`fly`) | 3 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Fog Cloud (`fog_cloud`) | 1 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Foresight (`foresight`) | 9 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Freedom of Movement (`freedom_of_movement`) | 4 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Freezing Sphere (`freezing_sphere`) | 6 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Gaseous Form (`gaseous_form`) | 3 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Gentle Repose (`gentle_repose`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Giant Insect (`giant_insect`) | 4 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Glibness (`glibness`) | 8 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Globe of Invulnerability (`globe_of_invulnerability`) | 6 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Goodberry (`goodberry`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Grease (`grease`) | 1 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Greater Invisibility (`greater_invisibility`) | 4 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Greater Restoration (`greater_restoration`) | 5 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Guardian of Faith (`guardian_of_faith`) | 4 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Guiding Bolt (`guiding_bolt`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Gust of Wind (`gust_of_wind`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Harm (`harm`) | 6 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Haste (`haste`) | 3 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Heat Metal (`heat_metal`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Heroism (`heroism`) | 1 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Hex (`hex`) | 1 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Hideous Laughter (`hideous_laughter`) | 1 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Hold Monster (`hold_monster`) | 5 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Hold Person (`hold_person`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Holy Aura (`holy_aura`) | 8 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Hunter’s Mark (`hunter_s_mark`) | 1 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Hypnotic Pattern (`hypnotic_pattern`) | 3 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Ice Storm (`ice_storm`) | 4 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Insect Plague (`insect_plague`) | 5 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Invisibility (`invisibility`) | 2 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Irresistible Dance (`irresistible_dance`) | 6 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Knock (`knock`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Lesser Restoration (`lesser_restoration`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Levitate (`levitate`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Light (`light`) | 0 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Locate Animals or Plants (`locate_animals_or_plants`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Locate Creature (`locate_creature`) | 4 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Mage Hand (`mage_hand`) | 0 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Magic Circle (`magic_circle`) | 3 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Magic Mouth (`magic_mouth`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Magic Weapon (`magic_weapon`) | 2 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Mass Heal (`mass_heal`) | 9 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Mass Suggestion (`mass_suggestion`) | 6 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Meld into Stone (`meld_into_stone`) | 3 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Mending (`mending`) | 0 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Message (`message`) | 0 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Mind Blank (`mind_blank`) | 8 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Mind Spike (`mind_spike`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Mirror Image (`mirror_image`) | 2 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Misty Step (`misty_step`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Moonbeam (`moonbeam`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Nondetection (`nondetection`) | 3 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Passwall (`passwall`) | 5 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Phantasmal Killer (`phantasmal_killer`) | 4 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Phantom Steed (`phantom_steed`) | 3 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Planar Binding (`planar_binding`) | 5 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Plant Growth (`plant_growth`) | 3 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Power Word Heal (`power_word_heal`) | 9 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Power Word Kill (`power_word_kill`) | 9 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Power Word Stun (`power_word_stun`) | 8 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Prayer of Healing (`prayer_of_healing`) | 2 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Prestidigitation (`prestidigitation`) | 0 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Produce Flame (`produce_flame`) | 0 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Protection from Evil and Good (`protection_from_evil_and_good`) | 1 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Protection from Poison (`protection_from_poison`) | 2 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Purify Food and Drink (`purify_food_and_drink`) | 1 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Ray of Enfeeblement (`ray_of_enfeeblement`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Regenerate (`regenerate`) | 7 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Remove Curse (`remove_curse`) | 3 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Resilient Sphere (`resilient_sphere`) | 4 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Revivify (`revivify`) | 3 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Rope Trick (`rope_trick`) | 2 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Sanctuary (`sanctuary`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Searing Smite (`searing_smite`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Secret Chest (`secret_chest`) | 4 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Sequester (`sequester`) | 7 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Shield (`shield`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Shillelagh (`shillelagh`) | 0 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Shining Smite (`shining_smite`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Silence (`silence`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Sleep (`sleep`) | 1 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Sleet Storm (`sleet_storm`) | 3 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Slow (`slow`) | 3 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Sorcerous Burst (`sorcerous_burst`) | 0 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Speak with Animals (`speak_with_animals`) | 1 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Speak with Dead (`speak_with_dead`) | 3 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Speak with Plants (`speak_with_plants`) | 3 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Spike Growth (`spike_growth`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Spirit Guardians (`spirit_guardians`) | 3 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Spiritual Weapon (`spiritual_weapon`) | 2 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Stinking Cloud (`stinking_cloud`) | 3 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Stone Shape (`stone_shape`) | 4 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Suggestion (`suggestion`) | 2 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Summon Dragon (`summon_dragon`) | 5 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Sunbeam (`sunbeam`) | 6 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Sunburst (`sunburst`) | 8 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Symbol (`symbol`) | 7 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Telekinesis (`telekinesis`) | 5 | Persistence and save resolution exist; add stateful re-saves, timing and player outcomes. |
| Telepathic Bond (`telepathic_bond`) | 5 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Teleportation Circle (`teleportation_circle`) | 5 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Thaumaturgy (`thaumaturgy`) | 0 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Tiny Hut (`tiny_hut`) | 3 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Tree Stride (`tree_stride`) | 5 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Tsunami (`tsunami`) | 8 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Unseen Servant (`unseen_servant`) | 1 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Vampiric Touch (`vampiric_touch`) | 3 | Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action. |
| Vitriolic Sphere (`vitriolic_sphere`) | 4 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |
| Wall of Fire (`wall_of_fire`) | 4 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Wall of Force (`wall_of_force`) | 5 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Wall of Ice (`wall_of_ice`) | 6 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Wall of Stone (`wall_of_stone`) | 5 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Wall of Thorns (`wall_of_thorns`) | 6 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Warding Bond (`warding_bond`) | 2 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Water Walk (`water_walk`) | 3 | Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle. |
| Web (`web`) | 2 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Weird (`weird`) | 9 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Wind Wall (`wind_wall`) | 3 | Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership. |
| Word of Recall (`word_of_recall`) | 6 | Shared state and DM adjudication exist; add typed contract or limited domain operation. |
| Zone of Truth (`zone_of_truth`) | 2 | DM-confirmed area plans exist; add spell-specific save/condition/placement handling. |

## Group 3 (86 spells)

| Spell | Level | Proposed work |
|---|---:|---|
| Alter Self (`alter_self`) | 2 | World-space or environmental simulation needs explicit design review. |
| Animal Shapes (`animal_shapes`) | 8 | Complex destination, transformation or plane transition requires design review. |
| Antimagic Field (`antimagic_field`) | 8 | Complex destination, transformation or plane transition requires design review. |
| Antipathy/Sympathy (`antipathy_sympathy`) | 8 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Arcane Hand (`arcane_hand`) | 5 | World-space or environmental simulation needs explicit design review. |
| Astral Projection (`astral_projection`) | 9 | Complex destination, transformation or plane transition requires design review. |
| Augury (`augury`) | 2 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Awaken (`awaken`) | 5 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Befuddlement (`befuddlement`) | 8 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Clairvoyance (`clairvoyance`) | 3 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Clone (`clone`) | 8 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Commune (`commune`) | 5 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Commune with Nature (`commune_with_nature`) | 5 | Complex destination, transformation or plane transition requires design review. |
| Contact Other Plane (`contact_other_plane`) | 5 | Complex destination, transformation or plane transition requires design review. |
| Contingency (`contingency`) | 6 | World-space or environmental simulation needs explicit design review. |
| Control Water (`control_water`) | 4 | World-space or environmental simulation needs explicit design review. |
| Control Weather (`control_weather`) | 8 | World-space or environmental simulation needs explicit design review. |
| Demiplane (`demiplane`) | 8 | Complex destination, transformation or plane transition requires design review. |
| Detect Evil and Good (`detect_evil_and_good`) | 1 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Dimension Door (`dimension_door`) | 4 | Complex destination, transformation or plane transition requires design review. |
| Disintegrate (`disintegrate`) | 6 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Dispel Evil and Good (`dispel_evil_and_good`) | 5 | Complex destination, transformation or plane transition requires design review. |
| Dispel Magic (`dispel_magic`) | 3 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Divination (`divination`) | 4 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Divine Word (`divine_word`) | 7 | Complex destination, transformation or plane transition requires design review. |
| Dream (`dream`) | 5 | Complex destination, transformation or plane transition requires design review. |
| Druidcraft (`druidcraft`) | 0 | World-space or environmental simulation needs explicit design review. |
| Earthquake (`earthquake`) | 8 | World-space or environmental simulation needs explicit design review. |
| Elementalism (`elementalism`) | 0 | World-space or environmental simulation needs explicit design review. |
| Etherealness (`etherealness`) | 7 | Complex destination, transformation or plane transition requires design review. |
| Fabricate (`fabricate`) | 4 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Find the Path (`find_the_path`) | 6 | Complex destination, transformation or plane transition requires design review. |
| Find Traps (`find_traps`) | 2 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Finger of Death (`finger_of_death`) | 7 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Flesh to Stone (`flesh_to_stone`) | 6 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Forbiddance (`forbiddance`) | 6 | Complex destination, transformation or plane transition requires design review. |
| Forcecage (`forcecage`) | 7 | Complex destination, transformation or plane transition requires design review. |
| Gate (`gate`) | 9 | Complex destination, transformation or plane transition requires design review. |
| Geas (`geas`) | 5 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Glyph of Warding (`glyph_of_warding`) | 3 | World-space or environmental simulation needs explicit design review. |
| Guards and Wards (`guards_and_wards`) | 6 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Hallow (`hallow`) | 5 | Complex destination, transformation or plane transition requires design review. |
| Hallucinatory Terrain (`hallucinatory_terrain`) | 4 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Heroes’ Feast (`heroes_feast`) | 6 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Identify (`identify`) | 1 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Illusory Script (`illusory_script`) | 1 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Imprisonment (`imprisonment`) | 9 | Complex destination, transformation or plane transition requires design review. |
| Incendiary Cloud (`incendiary_cloud`) | 8 | World-space or environmental simulation needs explicit design review. |
| Instant Summons (`instant_summons`) | 6 | Complex destination, transformation or plane transition requires design review. |
| Legend Lore (`legend_lore`) | 5 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Magic Jar (`magic_jar`) | 6 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Magnificent Mansion (`magnificent_mansion`) | 7 | Complex destination, transformation or plane transition requires design review. |
| Major Image (`major_image`) | 3 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Maze (`maze`) | 8 | Complex destination, transformation or plane transition requires design review. |
| Mirage Arcane (`mirage_arcane`) | 7 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Mislead (`mislead`) | 5 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Modify Memory (`modify_memory`) | 5 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Move Earth (`move_earth`) | 6 | Complex destination, transformation or plane transition requires design review. |
| Phantasmal Force (`phantasmal_force`) | 2 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Planar Ally (`planar_ally`) | 6 | Complex destination, transformation or plane transition requires design review. |
| Plane Shift (`plane_shift`) | 7 | Complex destination, transformation or plane transition requires design review. |
| Polymorph (`polymorph`) | 4 | Complex destination, transformation or plane transition requires design review. |
| Prismatic Spray (`prismatic_spray`) | 7 | Complex destination, transformation or plane transition requires design review. |
| Prismatic Wall (`prismatic_wall`) | 9 | Complex destination, transformation or plane transition requires design review. |
| Private Sanctum (`private_sanctum`) | 4 | Complex destination, transformation or plane transition requires design review. |
| Programmed Illusion (`programmed_illusion`) | 6 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Project Image (`project_image`) | 7 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Raise Dead (`raise_dead`) | 5 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Reincarnate (`reincarnate`) | 5 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Resurrection (`resurrection`) | 7 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Reverse Gravity (`reverse_gravity`) | 7 | World-space or environmental simulation needs explicit design review. |
| Scrying (`scrying`) | 5 | Complex destination, transformation or plane transition requires design review. |
| Seeming (`seeming`) | 5 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Sending (`sending`) | 3 | Complex destination, transformation or plane transition requires design review. |
| Shapechange (`shapechange`) | 9 | Complex destination, transformation or plane transition requires design review. |
| Silent Image (`silent_image`) | 1 | Open-ended narrative/perception or information ruling needs DM-focused review. |
| Simulacrum (`simulacrum`) | 7 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Storm of Vengeance (`storm_of_vengeance`) | 9 | World-space or environmental simulation needs explicit design review. |
| Teleport (`teleport`) | 7 | Complex destination, transformation or plane transition requires design review. |
| Time Stop (`time_stop`) | 9 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Transport via Plants (`transport_via_plants`) | 6 | Complex destination, transformation or plane transition requires design review. |
| True Polymorph (`true_polymorph`) | 9 | Complex destination, transformation or plane transition requires design review. |
| True Resurrection (`true_resurrection`) | 9 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| True Strike (`true_strike`) | 0 | Multiple special-case rules or uncertain world interaction; review text and contract before coding. |
| Wind Walk (`wind_walk`) | 6 | Complex destination, transformation or plane transition requires design review. |
| Wish (`wish`) | 9 | Complex destination, transformation or plane transition requires design review. |

## Completed Group 1

All 23 entries from the original Group 1 were converted to effect graphs in the Group 1 completion patch. See `docs/group1-spell-effects.md` for which effects are fully enforced and which expose typed DM-facing capabilities.
