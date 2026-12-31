import json, pathlib, csv
root=pathlib.Path(__file__).resolve().parents[1]
p=root/'rules/srd_5_2_1/spells'
# Group 1: existing operations with modest integration, no new domain subsystem.
g1='''blight color_spray ray_of_sickness ray_of_frost chill_touch shocking_grasp starry_wisp vicious_mockery spare_the_dying guidance resistance darkvision comprehend_languages tongues water_breathing see_invisibility true_seeing jump spider_climb mage_armor pass_without_trace protection_from_energy stoneskin'''.split()
# Group 2: one coherent extension to an existing engine (typed timed status, AoE, world entity, saves, buffs, etc.).
g2='''aid alarm animal_friendship animal_messenger animate_dead animate_objects antilife_shell arcane_eye arcane_lock arcane_sword arcanist_s_magic_aura aura_of_life bane banishment barkskin beacon_of_hope bestow_curse black_tentacles blade_barrier blindness_deafness blink blur call_lightning calm_emotions chain_lightning charm_monster cloudkill command compulsion confusion conjure_animals conjure_celestial conjure_elemental conjure_fey conjure_minor_elementals conjure_woodland_beings contagion continual_flame counterspell create_food_and_water create_or_destroy_water create_undead creation dancing_lights darkness daylight death_ward delayed_blast_fireball detect_poison_and_disease detect_thoughts disguise_self dissonant_whispers divine_favor divine_smite dominate_beast dominate_monster dominate_person dragon_s_breath enhance_ability enlarge_reduce ensnaring_strike entangle enthrall expeditious_retreat eyebite faerie_fire faithful_hound fear feather_fall find_familiar find_steed fire_shield fire_storm flame_blade flaming_sphere floating_disk fly fog_cloud foresight freedom_of_movement freezing_sphere gaseous_form gentle_repose giant_insect glibness globe_of_invulnerability goodberry grease greater_invisibility greater_restoration guardian_of_faith guidance guiding_bolt gust_of_wind harm haste heat_metal heroism hex hideous_laughter hold_monster hold_person holy_aura hunter_s_mark hypnotic_pattern ice_storm insect_plague invisibility irresistible_dance jump knock lesser_restoration levitate light locate_animals_or_plants locate_creature mage_hand magic_circle magic_mouth magic_weapon mass_heal mass_suggestion meld_into_stone mending message mind_blank mind_spike mirror_image misty_step moonbeam nondetection passwall phantasmal_killer phantom_steed planar_binding plant_growth power_word_heal power_word_kill power_word_stun prayer_of_healing prestidigitation produce_flame protection_from_evil_and_good protection_from_poison purify_food_and_drink ray_of_enfeeblement regenerate remove_curse resilient_sphere revivify rope_trick sanctuary searing_smite secret_chest sequester shield shillelagh shining_smite silence sleep sleet_storm slow sorcerous_burst speak_with_animals speak_with_dead speak_with_plants spike_growth spirit_guardians spiritual_weapon stinking_cloud stone_shape suggestion summon_dragon sunbeam sunburst symbol telekinesis telepathic_bond teleportation_circle thaumaturgy tiny_hut tree_stride tsunami unseen_servant vampiric_touch vitriolic_sphere wall_of_fire wall_of_force wall_of_ice wall_of_stone wall_of_thorns warding_bond water_walk web weird wind_wall word_of_recall zone_of_truth'''.split()
# More complex / source-dependent spells intentionally remain group 3.
g1=set(g1);g2=set(g2)-g1
entries=[json.loads(f.read_text()) for f in sorted(p.glob('*.json'))]
manual=[e for e in entries if e['resolution']=='manual']
ids={e['id'] for e in manual}
print('group1 already executable:', len(g1 - ids), 'group1 remaining:', len(g1 & ids), 'unclassified group2:', len(g2 - ids))
g1 &= ids;g2 &= ids
# For each row use a short, useful diagnostic based on source text, without pretending these are executable.
def reason(e,group):
 id=e['id']; d=e['description'].lower()
 if id=='flame_strike': return 'Area sequence: split fire/radiant damage, Dex save, slot scaling; DM confirms cylinder targets.'
 if id=='blight': return 'Existing save/damage path; add plant-creature auto-fail and object-plant adjudication guard.'
 if id in {'ray_of_sickness','ray_of_frost','chill_touch','shocking_grasp','starry_wisp','vicious_mockery','color_spray'}: return 'Direct attack/save operation exists; add correct caster-relative timed rider or one-use restriction.'
 if id=='spare_the_dying': return 'Existing condition operation; add HP=0, living target and Stable semantics.'
 if id in {'guidance','resistance'}: return 'Persist player-chosen, repeatable d4 modifier with duration and explicit roll handling.'
 if id in {'darkvision','comprehend_languages','tongues','water_breathing','see_invisibility','true_seeing','jump','spider_climb','pass_without_trace'}: return 'Persistent spell status is available; add typed capability and enforce or clearly surface it.'
 if id in {'mage_armor','stoneskin','protection_from_energy'}: return 'Existing AC/resistance mechanics; add reversible duration/eligibility binding and cleanup.'
 if group==2:
  if id in {'animate_dead','create_undead','create_food_and_water','create_or_destroy_water'}: return 'Creation/conjuration state exists; route through catalog_action with spell-specific guardrails.'
  if 'concentration' in e.get('duration','').lower():
   if any(w in d for w in ['sphere','cylinder','emanation','cube','wall','area','radius']): return 'Persistent/concentration and event queue exist; add confirmed spatial triggers and target membership.'
   if 'saving throw' in d or 'save' in d: return 'Persistence and save resolution exist; add stateful re-saves, timing and player outcomes.'
   return 'Concentration and timed statuses exist; add reversible modifiers, choice or repeated turn action.'
  if 'sphere' in d or 'cone' in d or 'cylinder' in d or 'cube' in d or 'line' in d: return 'DM-confirmed area plans exist; add spell-specific save/condition/placement handling.'
  if 'hit point' in d or 'damage' in d: return 'Damage/healing pipeline exists; add conditional outcome, targets, or state lifecycle.'
  return 'Shared state and DM adjudication exist; add typed contract or limited domain operation.'
 if any(x in d for x in ('plane','teleport','dimension','shape-shift','polymorph','transform')): return 'Complex destination, transformation or plane transition requires design review.'
 if any(x in d for x in ('illusion','illusory','memory','wish','questions','omen','knowledge')): return 'Open-ended narrative/perception or information ruling needs DM-focused review.'
 if any(x in d for x in ('wall','area','sphere','weather','water','terrain')): return 'World-space or environmental simulation needs explicit design review.'
 return 'Multiple special-case rules or uncertain world interaction; review text and contract before coding.'
rows=[]
for e in manual:
 group=1 if e['id'] in g1 else 2 if e['id'] in g2 else 3
 rows.append((e['id'],e['name'],e['level'],group,reason(e,group),e['concentration'],e['duration']))
counts={i:sum(r[3]==i for r in rows) for i in (1,2,3)}
report=root/'reports/manual_spell_priorities.md';report.parent.mkdir(exist_ok=True)
lines=['# Manual Spell Effect Priorities — SRD 5.2.1','',
 'Source: current `rules/srd_5_2_1/spells/*.json` and existing engine operations. These are **engineering estimates**, not spell implementations. A Group 1 designation does not mean every rider is already automatic.','',
 f'Of **{len(entries)}** spells, **{len(manual)}** remain manual: **Group 1 {counts[1]}**, **Group 2 {counts[2]}**, **Group 3 {counts[3]}**. Existing executable entries: **{len(entries)-len(manual)}**.','',
 '- **Group 1 — low effort:** Existing effect operations handle the core. Requires small contract, gating, or timed-status integration. Implement and test first.',
 '- **Group 2 — moderate effort:** Most building blocks exist, but one reusable subsystem feature or special lifecycle is needed. Implement in mechanic-based batches.',
 '- **Group 3 — design review:** Significant movement/world state, transformation, nuanced social/story rules, or multi-system consequences. Review the complete spell before converting.', '',
 '**Safety bar:** Never mark a spell executable if its essential riders, targeting, saves, or duration could be silently omitted. Players report their own rolls, slots and choices; DM confirms geometry and exceptional cases.','']
for group in (1,2,3):
 subset=[r for r in rows if r[3]==group]
 lines += [f'## Group {group} ({len(subset)} spells)','', '| Spell | Level | Proposed work |','|---|---:|---|']
 for id,name,level,_,why,conc,dur in subset:
  lines.append(f'| {name.replace("|","/")} (`{id}`) | {level} | {why} |')
 lines+=['']
lines+=['## Completed Group 1', '', 'All 23 entries from the original Group 1 were converted to effect graphs in the Group 1 completion patch. See `docs/group1-spell-effects.md` for which effects are fully enforced and which expose typed DM-facing capabilities.','']
report.write_text('\n'.join(lines))
with (root/'reports/manual_spell_priorities.csv').open('w',newline='', encoding='utf-8') as f:
 writer=csv.writer(f, lineterminator='\n');writer.writerow(['id','name','level','group','work','concentration','duration']);writer.writerows(rows)
print(counts, 'report',report)
