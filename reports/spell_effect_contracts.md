# Spell Effect Contract Audit — SRD 5.2.1

This file inventories **all** catalog entries. `effects` means an executable graph is registered, **not** that every special case of the spell is automatic. The full description remains authoritative. DM confirmation is required for distance, sight, geometry, material resources, unusual targets and unsupported mechanics.

Catalog: **339 spells** · Effects: **57** · Manual: **282**.

## Current mechanical coverage

Shared `catalog_action`: direct damage, healing, temporary HP, status changes, persistent modifiers, concentration links, projectile allocation, area/multi-type damage, chaining, delayed damage, and predeclared spell reaction preflight. NPC/world effects and unsupported complex wording can remain manual.

## Full catalog

| Spell ID | Level | Catalog | Concentration | Duration | Effect operations |
|---|---:|---|---|---|---|
| `acid_arrow` | 2 | effects | no | Instantaneous | `delayed_attack` |
| `acid_splash` | 0 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `aid` | 2 | manual | no | 8 hours | `—` |
| `alarm` | 1 | manual | no | 8 hours | `—` |
| `alter_self` | 2 | manual | yes | Concentration, up to 1 hour | `—` |
| `animal_friendship` | 1 | manual | no | 24 hours | `—` |
| `animal_messenger` | 2 | manual | no | 24 hours | `—` |
| `animal_shapes` | 8 | manual | no | 24 hours | `—` |
| `animate_dead` | 3 | manual | no | Instantaneous | `—` |
| `animate_objects` | 5 | manual | yes | Concentration, up to 1 minute | `—` |
| `antilife_shell` | 5 | manual | yes | Concentration, up to 1 hour | `—` |
| `antimagic_field` | 8 | manual | yes | Concentration, up to 1 hour | `—` |
| `antipathy_sympathy` | 8 | manual | no | 10 days | `—` |
| `arcane_eye` | 4 | manual | yes | Concentration, up to 1 hour | `—` |
| `arcane_hand` | 5 | manual | yes | Concentration, up to 1 minute | `—` |
| `arcane_lock` | 2 | manual | no | Until dispelled | `—` |
| `arcane_sword` | 7 | manual | yes | Concentration, up to 1 minute | `—` |
| `arcanist_s_magic_aura` | 2 | manual | no | 24 hours | `—` |
| `astral_projection` | 9 | manual | no | Until dispelled | `—` |
| `augury` | 2 | manual | no | Instantaneous | `—` |
| `aura_of_life` | 4 | manual | yes | Concentration, up to 10 minutes | `—` |
| `awaken` | 5 | manual | no | Instantaneous | `—` |
| `bane` | 1 | manual | yes | Concentration, up to 1 minute | `—` |
| `banishment` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `barkskin` | 2 | manual | no | 1 hour | `—` |
| `beacon_of_hope` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `befuddlement` | 8 | manual | no | Instantaneous | `—` |
| `bestow_curse` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `black_tentacles` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `blade_barrier` | 6 | manual | yes | Concentration, up to 10 minutes | `—` |
| `bless` | 1 | effects | yes | Concentration, up to 1 minute | `start_persistent_effect` |
| `blight` | 4 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `blindness_deafness` | 2 | manual | no | 1 minute | `—` |
| `blink` | 3 | manual | no | 1 minute | `—` |
| `blur` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `burning_hands` | 1 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `call_lightning` | 3 | manual | yes | Concentration, up to 10 minutes | `—` |
| `calm_emotions` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `chain_lightning` | 6 | manual | no | Instantaneous | `—` |
| `charm_monster` | 4 | manual | no | 1 hour | `—` |
| `charm_person` | 1 | effects | no | 1 hour | `dm_adjudication` |
| `chill_touch` | 0 | effects | no | Instantaneous | `set_damage, apply_damage, start_persistent_effect` |
| `chromatic_orb` | 1 | effects | no | Instantaneous | `chain_attack` |
| `circle_of_death` | 6 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `clairvoyance` | 3 | manual | yes | Concentration, up to 10 minutes | `—` |
| `clone` | 8 | manual | no | Instantaneous | `—` |
| `cloudkill` | 5 | manual | yes | Concentration, up to 10 minutes | `—` |
| `color_spray` | 1 | effects | no | Instantaneous | `saving_throw` |
| `command` | 1 | manual | no | Instantaneous | `—` |
| `commune` | 5 | manual | no | 1 minute | `—` |
| `commune_with_nature` | 5 | manual | no | Instantaneous | `—` |
| `comprehend_languages` | 1 | effects | no | 1 hour | `start_persistent_effect` |
| `compulsion` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `cone_of_cold` | 5 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `confusion` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `conjure_animals` | 3 | manual | yes | Concentration, up to 10 minutes | `—` |
| `conjure_celestial` | 7 | manual | yes | Concentration, up to 10 minutes | `—` |
| `conjure_elemental` | 5 | manual | yes | Concentration, up to 10 minutes | `—` |
| `conjure_fey` | 6 | manual | yes | Concentration, up to 10 minutes | `—` |
| `conjure_minor_elementals` | 4 | manual | yes | Concentration, up to 10 minutes | `—` |
| `conjure_woodland_beings` | 4 | manual | yes | Concentration, up to 10 minutes | `—` |
| `contact_other_plane` | 5 | manual | no | 1 minute | `—` |
| `contagion` | 5 | manual | no | 7 days | `—` |
| `contingency` | 6 | manual | no | 10 days | `—` |
| `continual_flame` | 2 | manual | no | Until dispelled | `—` |
| `control_water` | 4 | manual | yes | Concentration, up to 10 minutes | `—` |
| `control_weather` | 8 | manual | yes | Concentration, up to 8 hours | `—` |
| `counterspell` | 3 | manual | no | Instantaneous | `—` |
| `create_food_and_water` | 3 | manual | no | Instantaneous | `—` |
| `create_or_destroy_water` | 1 | manual | no | Instantaneous | `—` |
| `create_undead` | 6 | manual | no | Instantaneous | `—` |
| `creation` | 5 | manual | no | Special | `—` |
| `cure_wounds` | 1 | effects | no | Instantaneous | `restore_hp` |
| `dancing_lights` | 0 | manual | yes | Concentration, up to 1 minute | `—` |
| `darkness` | 2 | manual | yes | Concentration, up to 10 minutes | `—` |
| `darkvision` | 2 | effects | no | 8 hours | `start_persistent_effect` |
| `daylight` | 3 | manual | no | 1 hour | `—` |
| `death_ward` | 4 | manual | no | 8 hours | `—` |
| `delayed_blast_fireball` | 7 | manual | yes | Concentration, up to 1 minute | `—` |
| `demiplane` | 8 | manual | no | 1 hour | `—` |
| `detect_evil_and_good` | 1 | manual | yes | Concentration, up to 10 minutes | `—` |
| `detect_magic` | 1 | effects | yes | Concentration, up to 10 minutes | `dm_adjudication` |
| `detect_poison_and_disease` | 1 | manual | yes | Concentration, up to 10 minutes | `—` |
| `detect_thoughts` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `dimension_door` | 4 | manual | no | Instantaneous | `—` |
| `disguise_self` | 1 | manual | no | 1 hour | `—` |
| `disintegrate` | 6 | manual | no | Instantaneous | `—` |
| `dispel_evil_and_good` | 5 | manual | yes | Concentration, up to 1 minute | `—` |
| `dispel_magic` | 3 | manual | no | Instantaneous | `—` |
| `dissonant_whispers` | 1 | manual | no | Instantaneous | `—` |
| `divination` | 4 | manual | no | Instantaneous | `—` |
| `divine_favor` | 1 | manual | no | 1 minute | `—` |
| `divine_smite` | 1 | manual | no | Instantaneous | `—` |
| `divine_word` | 7 | manual | no | Instantaneous | `—` |
| `dominate_beast` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `dominate_monster` | 8 | manual | yes | Concentration, up to 1 hour | `—` |
| `dominate_person` | 5 | manual | yes | Concentration, up to 1 minute | `—` |
| `dragon_s_breath` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `dream` | 5 | manual | no | 8 hours | `—` |
| `druidcraft` | 0 | manual | no | Instantaneous | `—` |
| `earthquake` | 8 | manual | yes | Concentration, up to 1 minute | `—` |
| `eldritch_blast` | 0 | effects | no | Instantaneous | `projectile_sequence` |
| `elementalism` | 0 | manual | no | Instantaneous | `—` |
| `enhance_ability` | 2 | manual | yes | Concentration, up to 1 hour | `—` |
| `enlarge_reduce` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `ensnaring_strike` | 1 | manual | yes | Concentration, up to 1 minute | `—` |
| `entangle` | 1 | manual | yes | Concentration, up to 1 minute | `—` |
| `enthrall` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `etherealness` | 7 | manual | no | Up to 8 hours | `—` |
| `expeditious_retreat` | 1 | manual | yes | Concentration, up to 10 minutes | `—` |
| `eyebite` | 6 | manual | yes | Concentration, up to 1 minute | `—` |
| `fabricate` | 4 | manual | no | Instantaneous | `—` |
| `faerie_fire` | 1 | manual | yes | Concentration, up to 1 minute | `—` |
| `faithful_hound` | 4 | manual | no | 8 hours | `—` |
| `false_life` | 1 | effects | no | Instantaneous | `grant_temp_hp` |
| `fear` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `feather_fall` | 1 | manual | no | 1 minute | `—` |
| `find_familiar` | 1 | manual | no | Instantaneous | `—` |
| `find_steed` | 2 | manual | no | Instantaneous | `—` |
| `find_the_path` | 6 | manual | yes | Concentration, up to 1 day | `—` |
| `find_traps` | 2 | manual | no | Instantaneous | `—` |
| `finger_of_death` | 7 | manual | no | Instantaneous | `—` |
| `fire_bolt` | 0 | effects | no | Instantaneous | `set_damage, apply_damage` |
| `fire_shield` | 4 | manual | no | 10 minutes | `—` |
| `fire_storm` | 7 | manual | no | Instantaneous | `—` |
| `fireball` | 3 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `flame_blade` | 2 | manual | yes | Concentration, up to 10 minutes | `—` |
| `flame_strike` | 5 | effects | no | Instantaneous | `area_sequence` |
| `flaming_sphere` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `flesh_to_stone` | 6 | manual | yes | Concentration, up to 1 minute | `—` |
| `floating_disk` | 1 | manual | no | 1 hour | `—` |
| `fly` | 3 | manual | yes | Concentration, up to 10 minutes | `—` |
| `fog_cloud` | 1 | manual | yes | Concentration, up to 1 hour | `—` |
| `forbiddance` | 6 | manual | no | 1 day | `—` |
| `forcecage` | 7 | manual | yes | Concentration, up to 1 hour | `—` |
| `foresight` | 9 | manual | no | 8 hours | `—` |
| `freedom_of_movement` | 4 | manual | no | 1 hour | `—` |
| `freezing_sphere` | 6 | manual | no | Instantaneous | `—` |
| `gaseous_form` | 3 | manual | yes | Concentration, up to 1 hour | `—` |
| `gate` | 9 | manual | yes | Concentration, up to 1 minute | `—` |
| `geas` | 5 | manual | no | 30 days | `—` |
| `gentle_repose` | 2 | manual | no | 10 days | `—` |
| `giant_insect` | 4 | manual | yes | Concentration, up to 10 minutes | `—` |
| `glibness` | 8 | manual | no | 1 hour | `—` |
| `globe_of_invulnerability` | 6 | manual | yes | Concentration, up to 1 minute | `—` |
| `glyph_of_warding` | 3 | manual | no | Until dispelled or triggered | `—` |
| `goodberry` | 1 | manual | no | 24 hours | `—` |
| `grease` | 1 | manual | no | 1 minute | `—` |
| `greater_invisibility` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `greater_restoration` | 5 | manual | no | Instantaneous | `—` |
| `guardian_of_faith` | 4 | manual | no | 8 hours | `—` |
| `guards_and_wards` | 6 | manual | no | 24 hours | `—` |
| `guidance` | 0 | effects | yes | Concentration, up to 1 minute | `start_persistent_effect` |
| `guiding_bolt` | 1 | manual | no | 1 round | `—` |
| `gust_of_wind` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `hallow` | 5 | manual | no | Until dispelled | `—` |
| `hallucinatory_terrain` | 4 | manual | no | 24 hours | `—` |
| `harm` | 6 | manual | no | Instantaneous | `—` |
| `haste` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `heal` | 6 | effects | no | Instantaneous | `restore_hp, remove_condition, remove_condition, remove_condition` |
| `healing_word` | 1 | effects | no | Instantaneous | `restore_hp` |
| `heat_metal` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `hellish_rebuke` | 1 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `heroes_feast` | 6 | manual | no | Instantaneous | `—` |
| `heroism` | 1 | manual | yes | Concentration, up to 1 minute | `—` |
| `hex` | 1 | manual | yes | Concentration, up to 1 hour | `—` |
| `hideous_laughter` | 1 | manual | yes | Concentration, up to 1 minute | `—` |
| `hold_monster` | 5 | manual | yes | Concentration, up to 1 minute | `—` |
| `hold_person` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `holy_aura` | 8 | manual | yes | Concentration, up to 1 minute | `—` |
| `hunter_s_mark` | 1 | manual | yes | Concentration, up to 1 hour | `—` |
| `hypnotic_pattern` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `ice_knife` | 1 | effects | no | Instantaneous | `area_sequence` |
| `ice_storm` | 4 | manual | no | Instantaneous | `—` |
| `identify` | 1 | manual | no | Instantaneous | `—` |
| `illusory_script` | 1 | manual | no | 10 days | `—` |
| `imprisonment` | 9 | manual | no | Until dispelled | `—` |
| `incendiary_cloud` | 8 | manual | yes | Concentration, up to 1 minute | `—` |
| `inflict_wounds` | 1 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `insect_plague` | 5 | manual | yes | Concentration, up to 10 minutes | `—` |
| `instant_summons` | 6 | manual | no | Until dispelled | `—` |
| `invisibility` | 2 | manual | yes | Concentration, up to 1 hour | `—` |
| `irresistible_dance` | 6 | manual | yes | Concentration, up to 1 minute | `—` |
| `jump` | 1 | effects | no | 1 minute | `start_persistent_effect` |
| `knock` | 2 | manual | no | Instantaneous | `—` |
| `legend_lore` | 5 | manual | no | Instantaneous | `—` |
| `lesser_restoration` | 2 | manual | no | Instantaneous | `—` |
| `levitate` | 2 | manual | yes | Concentration, up to 10 minutes | `—` |
| `light` | 0 | manual | no | 1 hour | `—` |
| `lightning_bolt` | 3 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `locate_animals_or_plants` | 2 | manual | no | Instantaneous | `—` |
| `locate_creature` | 4 | manual | yes | Concentration, up to 1 hour | `—` |
| `locate_object` | 2 | effects | yes | Concentration, up to 10 minutes | `dm_adjudication` |
| `longstrider` | 1 | effects | no | 1 hour | `start_persistent_effect` |
| `mage_armor` | 1 | effects | no | 8 hours | `start_persistent_effect` |
| `mage_hand` | 0 | manual | no | 1 minute | `—` |
| `magic_circle` | 3 | manual | no | 1 hour | `—` |
| `magic_jar` | 6 | manual | no | Until dispelled | `—` |
| `magic_missile` | 1 | effects | no | Instantaneous | `projectile_sequence` |
| `magic_mouth` | 2 | manual | no | Until dispelled | `—` |
| `magic_weapon` | 2 | manual | no | 1 hour | `—` |
| `magnificent_mansion` | 7 | manual | no | 24 hours | `—` |
| `major_image` | 3 | manual | yes | Concentration, up to 10 minutes | `—` |
| `mass_cure_wounds` | 5 | effects | no | Instantaneous | `restore_hp` |
| `mass_heal` | 9 | manual | no | Instantaneous | `—` |
| `mass_healing_word` | 3 | effects | no | Instantaneous | `restore_hp` |
| `mass_suggestion` | 6 | manual | no | 24 hours | `—` |
| `maze` | 8 | manual | yes | Concentration, up to 10 minutes | `—` |
| `meld_into_stone` | 3 | manual | no | 8 hours | `—` |
| `mending` | 0 | manual | no | Instantaneous | `—` |
| `message` | 0 | manual | no | 1 round | `—` |
| `meteor_swarm` | 9 | effects | no | Instantaneous | `area_sequence` |
| `mind_blank` | 8 | manual | no | 24 hours | `—` |
| `mind_spike` | 2 | manual | yes | Concentration, up to 1 hour | `—` |
| `minor_illusion` | 0 | effects | no | 1 minute | `dm_adjudication` |
| `mirage_arcane` | 7 | manual | no | 10 days | `—` |
| `mirror_image` | 2 | manual | no | 1 minute | `—` |
| `mislead` | 5 | manual | yes | Concentration, up to 1 hour | `—` |
| `misty_step` | 2 | manual | no | Instantaneous | `—` |
| `modify_memory` | 5 | manual | yes | Concentration, up to 1 minute | `—` |
| `moonbeam` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `move_earth` | 6 | manual | yes | Concentration, up to 2 hours | `—` |
| `nondetection` | 3 | manual | no | 8 hours | `—` |
| `pass_without_trace` | 2 | effects | yes | Concentration, up to 1 hour | `start_persistent_effect` |
| `passwall` | 5 | manual | no | 1 hour | `—` |
| `phantasmal_force` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `phantasmal_killer` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `phantom_steed` | 3 | manual | no | 1 hour | `—` |
| `planar_ally` | 6 | manual | no | Instantaneous | `—` |
| `planar_binding` | 5 | manual | no | 24 hours | `—` |
| `plane_shift` | 7 | manual | no | Instantaneous | `—` |
| `plant_growth` | 3 | manual | no | Instantaneous | `—` |
| `poison_spray` | 0 | effects | no | Instantaneous | `set_damage, apply_damage` |
| `polymorph` | 4 | manual | yes | Concentration, up to 1 hour | `—` |
| `power_word_heal` | 9 | manual | no | Instantaneous | `—` |
| `power_word_kill` | 9 | manual | no | Instantaneous | `—` |
| `power_word_stun` | 8 | manual | no | Instantaneous | `—` |
| `prayer_of_healing` | 2 | manual | no | Instantaneous | `—` |
| `prestidigitation` | 0 | manual | no | Up to 1 hour | `—` |
| `prismatic_spray` | 7 | manual | no | Instantaneous | `—` |
| `prismatic_wall` | 9 | manual | no | 10 minutes | `—` |
| `private_sanctum` | 4 | manual | no | 24 hours | `—` |
| `produce_flame` | 0 | manual | no | 10 minutes | `—` |
| `programmed_illusion` | 6 | manual | no | Until dispelled | `—` |
| `project_image` | 7 | manual | yes | Concentration, up to 1 day | `—` |
| `protection_from_energy` | 3 | effects | yes | Concentration, up to 1 hour | `start_persistent_effect` |
| `protection_from_evil_and_good` | 1 | manual | yes | Concentration up to 10 minutes | `—` |
| `protection_from_poison` | 2 | manual | no | 1 hour | `—` |
| `purify_food_and_drink` | 1 | manual | no | Instantaneous | `—` |
| `raise_dead` | 5 | manual | no | Instantaneous | `—` |
| `ray_of_enfeeblement` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `ray_of_frost` | 0 | effects | no | Instantaneous | `set_damage, apply_damage, start_persistent_effect` |
| `ray_of_sickness` | 1 | effects | no | Instantaneous | `set_damage, apply_damage, start_persistent_effect` |
| `regenerate` | 7 | manual | no | 1 hour | `—` |
| `reincarnate` | 5 | manual | no | Instantaneous | `—` |
| `remove_curse` | 3 | manual | no | Instantaneous | `—` |
| `resilient_sphere` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `resistance` | 0 | effects | yes | Concentration, up to 1 minute | `start_persistent_effect` |
| `resurrection` | 7 | manual | no | Instantaneous | `—` |
| `reverse_gravity` | 7 | manual | yes | Concentration, up to 1 minute | `—` |
| `revivify` | 3 | manual | no | Instantaneous | `—` |
| `rope_trick` | 2 | manual | no | 1 hour | `—` |
| `sacred_flame` | 0 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `sanctuary` | 1 | manual | no | 1 minute | `—` |
| `scorching_ray` | 2 | effects | no | Instantaneous | `projectile_sequence` |
| `scrying` | 5 | manual | yes | Concentration, up to 10 minutes | `—` |
| `searing_smite` | 1 | manual | no | 1 minute | `—` |
| `secret_chest` | 4 | manual | no | Until dispelled | `—` |
| `see_invisibility` | 2 | effects | no | 1 hour | `start_persistent_effect` |
| `seeming` | 5 | manual | no | 8 hours | `—` |
| `sending` | 3 | manual | no | Instantaneous | `—` |
| `sequester` | 7 | manual | no | Until dispelled | `—` |
| `shapechange` | 9 | manual | yes | Concentration, up to 1 hour | `—` |
| `shatter` | 2 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `shield` | 1 | manual | no | 1 round | `—` |
| `shield_of_faith` | 1 | effects | yes | Concentration, up to 10 minutes | `start_persistent_effect` |
| `shillelagh` | 0 | manual | no | 1 minute | `—` |
| `shining_smite` | 2 | manual | yes | Concentration, up to1 minute | `—` |
| `shocking_grasp` | 0 | effects | no | Instantaneous | `set_damage, apply_damage, start_persistent_effect` |
| `silence` | 2 | manual | yes | Concentration, up to 10 minutes | `—` |
| `silent_image` | 1 | manual | yes | Concentration, up to 10 minutes | `—` |
| `simulacrum` | 7 | manual | no | Until dispelled | `—` |
| `sleep` | 1 | manual | yes | Concentration, up to 1 minute | `—` |
| `sleet_storm` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `slow` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `sorcerous_burst` | 0 | manual | no | Instantaneous | `—` |
| `spare_the_dying` | 0 | effects | no | Instantaneous | `stabilize` |
| `speak_with_animals` | 1 | manual | no | 10 minutes | `—` |
| `speak_with_dead` | 3 | manual | no | 10 minutes | `—` |
| `speak_with_plants` | 3 | manual | no | 10 minutes | `—` |
| `spider_climb` | 2 | effects | yes | Concentration, up to 1 hour | `start_persistent_effect` |
| `spike_growth` | 2 | manual | yes | Concentration, up to 10 minutes | `—` |
| `spirit_guardians` | 3 | manual | yes | Concentration, up to 10 minutes | `—` |
| `spiritual_weapon` | 2 | manual | yes | Concentration, up to 1 minute | `—` |
| `starry_wisp` | 0 | effects | no | Instantaneous | `set_damage, apply_damage, start_persistent_effect` |
| `stinking_cloud` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `stone_shape` | 4 | manual | no | Instantaneous | `—` |
| `stoneskin` | 4 | effects | yes | Concentration, up to 1 hour | `start_persistent_effect` |
| `storm_of_vengeance` | 9 | manual | yes | Concentration, up to 1 minute | `—` |
| `suggestion` | 2 | manual | yes | Concentration, up to 8 hours | `—` |
| `summon_dragon` | 5 | manual | yes | Concentration, up to 1 hour | `—` |
| `sunbeam` | 6 | manual | yes | Concentration, up to 1 minute | `—` |
| `sunburst` | 8 | manual | no | Instantaneous | `—` |
| `symbol` | 7 | manual | no | Until dispelled or triggered | `—` |
| `telekinesis` | 5 | manual | yes | Concentration, up to 10 minutes | `—` |
| `telepathic_bond` | 5 | manual | no | 1 hour | `—` |
| `teleport` | 7 | manual | no | Instantaneous | `—` |
| `teleportation_circle` | 5 | manual | no | 1 round | `—` |
| `thaumaturgy` | 0 | manual | no | Up to 1 minute | `—` |
| `thunderwave` | 1 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `time_stop` | 9 | manual | no | Instantaneous | `—` |
| `tiny_hut` | 3 | manual | no | 8 hours | `—` |
| `tongues` | 3 | effects | no | 1 hour | `start_persistent_effect` |
| `transport_via_plants` | 6 | manual | no | 1 minute | `—` |
| `tree_stride` | 5 | manual | yes | Concentration, up to 1 minute | `—` |
| `true_polymorph` | 9 | manual | yes | Concentration, up to 1 hour | `—` |
| `true_resurrection` | 9 | manual | no | Instantaneous | `—` |
| `true_seeing` | 6 | effects | no | 1 hour | `start_persistent_effect` |
| `true_strike` | 0 | manual | no | Instantaneous | `—` |
| `tsunami` | 8 | manual | yes | Concentration, up to 6 rounds | `—` |
| `unseen_servant` | 1 | manual | no | 1 hour | `—` |
| `vampiric_touch` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `vicious_mockery` | 0 | effects | no | Instantaneous | `set_damage, saving_throw` |
| `vitriolic_sphere` | 4 | manual | no | Instantaneous | `—` |
| `wall_of_fire` | 4 | manual | yes | Concentration, up to 1 minute | `—` |
| `wall_of_force` | 5 | manual | yes | Concentration, up to 10 minutes | `—` |
| `wall_of_ice` | 6 | manual | yes | Concentration, up to 10 minutes | `—` |
| `wall_of_stone` | 5 | manual | yes | Concentration, up to 10 minutes | `—` |
| `wall_of_thorns` | 6 | manual | yes | Concentration, up to 10 minutes | `—` |
| `warding_bond` | 2 | manual | no | 1 hour | `—` |
| `water_breathing` | 3 | effects | no | 24 hours | `start_persistent_effect` |
| `water_walk` | 3 | manual | no | 1 hour | `—` |
| `web` | 2 | manual | yes | Concentration, up to 1 hour | `—` |
| `weird` | 9 | manual | yes | Concentration, up to 1 minute | `—` |
| `wind_walk` | 6 | manual | no | 8 hours | `—` |
| `wind_wall` | 3 | manual | yes | Concentration, up to 1 minute | `—` |
| `wish` | 9 | manual | no | Instantaneous | `—` |
| `word_of_recall` | 6 | manual | no | Instantaneous | `—` |
| `zone_of_truth` | 2 | manual | no | 10 minutes | `—` |

## Follow-up policy

- Convert manual entries only when the engine can represent their mechanical outcomes and targeting without guessing.
- For duration spells, define reversible modifiers, cancellation, concentration ownership and start/end triggers before marking executable.
- For summon/area/teleport spells, create appropriate typed scene objects, monster catalog references or DM adjudication as appropriate to the SRD 5.2.1 text.
- For one-time spell casting, the player honor system retains slot and component declarations; do not invent player roll totals.
