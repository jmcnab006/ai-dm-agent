"""Explicit Group 1 coverage: no silent roll/target invention."""
import json
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from combat_engine import _defense_damage
from combat_events import turn_end, turn_start
from engines.combat.persistent_effects import expire_caster_effects, tick_effects
from engines.combat.spell_status import has_restriction, capabilities
from rules_catalog import load_entry
from state_manager import Character, CombatState, Combatant, PartyState

GROUP_1 = '''blight chill_touch color_spray comprehend_languages darkvision guidance jump
mage_armor pass_without_trace protection_from_energy ray_of_frost ray_of_sickness
resistance see_invisibility shocking_grasp spare_the_dying spider_climb starry_wisp
stoneskin tongues true_seeing vicious_mockery water_breathing'''.split()


class GroupOneTests(unittest.TestCase):
    def setUp(self):
        self.mage = Character(name='Eryn', **{'class':'Wizard'}, hp=22, max_hp=22,
                              ac=12, ability_scores=[10,14,12,18,12,10], level=5,
                              spell_save_dc=15)
        self.mara = Character(name='Mara', **{'class':'Fighter'}, hp=20, max_hp=25,
                              ac=12, ability_scores=[14,12,14,10,10,10], level=5)
        self.party = PartyState(current_node='room', characters=[self.mage,self.mara])
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def cast(self, spell, targets=None, **args):
        return resolve_catalog_action(self.state, {'kind':'spell', 'id':spell,
               'actor':'Eryn', 'targets':targets or ['Mara'], **args})

    def combat(self, target_type='Humanoid'):
        caster = Combatant(name='Eryn', initiative=18, is_player=True, hp=22,
                           max_hp=22, ac=12)
        victim = Combatant(name='Enemy', initiative=8, is_player=False,
                           hp=100,max_hp=100,ac=10,creature_type=target_type,
                           saving_throws={'con':0,'wis':0})
        party_member = Combatant(name='Mara', initiative=12, is_player=True,
                                hp=20,max_hp=25,ac=12)
        self.party.combat=CombatState(active=True,order=[caster,party_member,victim],
                                      turn_phase='active_turn')
        return caster,party_member,victim

    def test_all_group_one_are_executable(self):
        self.assertEqual(len(GROUP_1), 23)
        for key in GROUP_1:
            with self.subTest(spell=key):
                data=load_entry('spells',key)
                self.assertEqual(data['resolution'],'effects')
                self.assertTrue(data['effects'])

    def test_capabilities_survive_party_json_restart(self):
        for spell in ('darkvision','tongues','true_seeing','water_breathing'):
            self.cast(spell)
        restored=PartyState.model_validate_json(self.party.model_dump_json())
        self.assertEqual({c['capability'] for c in capabilities(SimpleNamespace(effect_state=restored.characters[1].effect_state))},
                         {'darkvision_150ft','universal_speech_sign_comprehension','truesight_120ft','breathe_underwater'})

    def test_choice_required_and_validated(self):
        with self.assertRaisesRegex(ValueError,'effect_choice'):
            self.cast('protection_from_energy')
        with self.assertRaisesRegex(ValueError,'effect_choice'):
            self.cast('protection_from_energy',effect_choice='psychic')
        self.cast('protection_from_energy',effect_choice='fire')
        target=SimpleNamespace(effect_state=self.mara.effect_state,damage_resistances=[],
            damage_immunities=[],damage_vulnerabilities=[])
        self.assertEqual(_defense_damage(target,11,'fire')[0],5)
        self.assertEqual(_defense_damage(target,11,'cold')[0],11)

    def test_stoneskin_resistance_and_lost_concentration(self):
        caster,target,_=self.combat()
        self.cast('stoneskin')
        self.assertEqual(_defense_damage(target,11,'piercing')[0],5)
        caster.concentration=None
        expire_caster_effects(self.party.combat,caster)
        self.assertEqual(_defense_damage(target,11,'piercing')[0],11)

    def test_ray_of_frost_expires_on_caster_next_start(self):
        caster,target,_=self.combat()
        result=self.cast('ray_of_frost',targets=['Enemy'],hit_total=15,damage=6)
        enemy=self.party.combat.order[-1]
        self.assertEqual(enemy.speed,20)
        turn_start(self.party.combat,caster)  # same casting round; not yet expired
        self.assertEqual(enemy.speed,20)
        self.party.combat.round_num=2
        turn_start(self.party.combat,caster)
        self.assertEqual(enemy.speed,30)

    def test_healing_prevention_and_caster_end_expiry(self):
        caster,target,enemy=self.combat()
        self.cast('chill_touch', targets=['Enemy'], hit_total=16, damage=8)
        self.assertTrue(has_restriction(enemy,'no_healing'))
        from effect_handlers import MechanicalContext,execute_effects
        ctx=MechanicalContext(state=self.state,actor=caster,target=enemy)
        execute_effects(ctx,[{'op':'restore_hp','amount':5}])
        self.assertEqual(ctx.events[-1]['effect'],'restore_hp_blocked')
        turn_end(caster,self.party.combat)
        self.assertTrue(has_restriction(enemy,'no_healing'))
        self.party.combat.round_num=2
        turn_end(caster,self.party.combat)
        self.assertFalse(has_restriction(enemy,'no_healing'))

    def test_mage_armor_dynamic_ac_and_reversal(self):
        self.cast('mage_armor')
        self.assertEqual(self.mara.ac,14)
        unit=Combatant(name='Mara',initiative=1,is_player=True,ac=self.mara.ac,
                       hp=20,max_hp=25,effect_state=self.mara.effect_state)
        from engines.combat.persistent_effects import remove_effect_stats
        e=unit.effect_state['active_effects'].pop()
        remove_effect_stats(unit,e)
        self.assertEqual(unit.ac,12)

    def test_mage_armor_rejects_missing_ability_scores(self):
        self.mara.ability_scores=None
        with self.assertRaisesRegex(ValueError,'Dexterity'):
            self.cast('mage_armor')

    def test_stabilization_only_at_zero_hp(self):
        with self.assertRaisesRegex(ValueError,'zero HP'):
            self.cast('spare_the_dying')
        self.mara.hp=0
        out=self.cast('spare_the_dying')
        self.assertIn('stable',self.mara.conditions)
        self.assertEqual(out['status'],'resolved')

    def test_blight_plant_auto_fails_and_upcast(self):
        self.combat('Plant')
        with patch('catalog_actions.roll_damage',return_value=42) as roller:
            result=self.cast('blight',targets=['Enemy'],save_dc=15,slot_level=5)
        self.assertEqual(result['targets'][0]['remaining_hp'],58)
        roller.assert_called_once_with('9d8')
        events=result['targets'][0]['events']
        self.assertTrue(any(e['effect']=='saving_throw' and e.get('auto_fail') for e in events))

    def test_ray_sickness_upcast_and_condition(self):
        self.combat()
        result=self.cast('ray_of_sickness',targets=['Enemy'],hit_total=20,slot_level=3,damage=12)
        self.assertIn('poisoned',self.party.combat.order[-1].conditions)
        self.assertEqual(result['targets'][0]['remaining_hp'],88)

    def test_guidance_tracks_chosen_skill_no_false_one_use(self):
        with self.assertRaisesRegex(ValueError,'effect_choice'):
            self.cast('guidance')
        self.cast('guidance',effect_choice='Stealth')
        e=self.mara.effect_state['active_effects'][0]
        self.assertEqual(e['choice'],'Stealth')
        self.assertEqual(e['capability'],'skill_check_d4')
        self.assertTrue(e['concentration'])

    def test_vicious_mockery_failure_rider_and_save_success(self):
        self.combat()
        with patch('effect_handlers.resolve_save',return_value={'success':False,'dc':15,'total':4}):
            result=self.cast('vicious_mockery',targets=['Enemy'],save_dc=15,damage=7)
        self.assertEqual(result['targets'][0]['remaining_hp'],93)
        self.assertTrue(has_restriction(self.party.combat.order[-1],'next_attack_disadvantage'))

    def test_color_spray_blinds_after_failed_con_save(self):
        self.combat()
        with patch('effect_handlers.resolve_save',return_value={'success':False,'dc':15,'total':7}):
            self.cast('color_spray',targets=['Enemy'],save_dc=15,targets_confirmed=True)
        self.assertIn('blinded',self.party.combat.order[-1].conditions)


if __name__=='__main__': unittest.main()

class GroupOneMoreRegressionTests(unittest.TestCase):
    setUp = GroupOneTests.setUp
    cast = GroupOneTests.cast
    combat = GroupOneTests.combat
    def test_cone_requires_explicit_target_confirmation(self):
        self.combat()
        result=self.cast('color_spray',targets=['Enemy'],save_dc=15)
        self.assertEqual(result['status'],'target_confirmation_required')
        self.assertFalse(self.party.combat.order[-1].conditions)

    def test_poisoned_condition_removed_on_caster_next_end(self):
        caster,_,enemy=self.combat()
        self.cast('ray_of_sickness',targets=['Enemy'],hit_total=15,damage=4)
        self.assertIn('poisoned',enemy.conditions)
        self.party.combat.round_num=2
        turn_end(caster,self.party.combat)
        self.assertNotIn('poisoned',enemy.conditions)

    def test_starry_wisp_creates_typed_light_and_visibility_restriction(self):
        self.combat()
        self.cast('starry_wisp',targets=['Enemy'],hit_total=15,damage=3)
        enemy=self.party.combat.order[-1]
        self.assertTrue(has_restriction(enemy,'no_invisibility'))
        self.assertEqual(capabilities(enemy)[0]['capability'],'dim_light_10ft')

    def test_spare_dying_updates_combat_stable_flag(self):
        self.combat()
        self.party.combat.order[-1].hp=0
        result=self.cast('spare_the_dying',targets=['Enemy'])
        self.assertTrue(self.party.combat.order[-1].stable)
        self.assertEqual(result['targets'][0]['remaining_hp'],0)

    def test_vicious_mockery_monster_attack_dice_and_single_consume(self):
        self.combat()
        enemy=self.party.combat.order[-1]
        from engines.combat.persistent_effects import add_effect
        add_effect(self.party.combat,enemy,name='Vicious Mockery',source='spell',caster=self.party.combat.order[0],restriction='next_attack_disadvantage')
        from tools import execute_tool
        with patch('engines.combat.tool_handlers.random.randint',side_effect=[16,4,3]):
            outcome=json.loads(execute_tool('roll_monster_attack',{
                'attacker_name':'Enemy','attack_bonus':5,'target_ac':18,'damage_dice':'1d4'},self.state))
        self.assertEqual(outcome['natural_roll'],4)
        self.assertEqual(outcome['rolls'],[16,4])
        self.assertTrue(outcome['disadvantage'])
        self.assertFalse(has_restriction(enemy,'next_attack_disadvantage'))

    def test_skill_bonus_is_declared_not_secretly_rolled(self):
        self.cast('guidance',effect_choice='Stealth')
        from engines.combat.spell_status import skill_effects
        unit=SimpleNamespace(effect_state=self.mara.effect_state)
        self.assertEqual(skill_effects(unit,skill='stealth'),[{
            'dice':'1d4','source':'Guidance','player_reports_roll':False}])

    def test_invalid_skills_and_nonexisting_damage_choice(self):
        for option in ('invalid', '', None):
            with self.subTest(option=option):
                with self.assertRaises(ValueError):
                    self.cast('protection_from_energy',effect_choice=option)
        self.assertEqual(self.mara.effect_state,{})

class EquipmentAndReactionTests(unittest.TestCase):
    def test_mage_armor_ends_when_body_armor_equipped(self):
        from inventory import InventoryItem, resolve_item_action
        mage = Character(name='Aria', **{'class':'Wizard'},hp=12,max_hp=12,ac=12,
                         ability_scores=[10,14,10,16,10,10],
                         inventory=[InventoryItem(name='Leather Armor',equipped=False)])
        party = PartyState(current_node='room',characters=[mage])
        state = SimpleNamespace(party=party,save_party=lambda: None)
        resolve_catalog_action(state,{'kind':'spell','id':'mage_armor','actor':'Aria','targets':['Aria']})
        self.assertEqual(mage.ac,15)
        outcome=resolve_item_action(state,{'operation':'equip','character_name':'Aria','item':'Leather Armor'})
        self.assertTrue(outcome['mage_armor_ended'])
        self.assertFalse(mage.effect_state['active_effects'])
        # Equipment AC is a preview, not an automatic override of sheet AC.
        self.assertEqual(mage.ac,12)
        self.assertEqual(outcome["armor_preview"]["ac"],13)

    def test_shocking_grasp_suppresses_opportunity_policy(self):
        from state_manager import ReactionPolicy
        from engines.combat.reactions import open_reaction_window
        target = Character(name='Mara',**{'class':'Fighter'},hp=15,max_hp=15,ac=12,
                           reaction_policies=[ReactionPolicy(reaction='Opportunity Attack',trigger='leaves_reach',mode='ask')])
        attacker=Combatant(name='Mara',is_player=True,initiative=12,hp=15,max_hp=15,ac=12)
        monster=Combatant(name='Ghoul',is_player=False,initiative=9,hp=20,max_hp=20,ac=12)
        party=PartyState(current_node='room',characters=[target],
                         combat=CombatState(active=True,order=[attacker,monster]))
        state=SimpleNamespace(party=party,save_party=lambda: None)
        from engines.combat.persistent_effects import add_effect
        add_effect(party.combat,attacker,name='Shocking Grasp',source='spell',caster=monster,
                   restriction='no_opportunity_attacks')
        result=open_reaction_window(state,trigger='leaves_reach',actor='Ghoul',confirmed=True)
        self.assertEqual(result['status'],'no_reaction')

class CriticalSemanticsTests(unittest.TestCase):
    def test_resistance_spell_not_half_damage(self):
        c = Character(name='Eryn', **{'class':'Wizard'},hp=12,max_hp=12,ac=12)
        party=PartyState(current_node='room',characters=[c])
        state=SimpleNamespace(party=party,save_party=lambda: None)
        resolve_catalog_action(state,{'kind':'spell','id':'resistance','actor':'Eryn',
                                      'targets':['Eryn'],'effect_choice':'fire'})
        self.assertEqual(_defense_damage(SimpleNamespace(effect_state=c.effect_state,
                        damage_resistances=[],damage_immunities=[],damage_vulnerabilities=[]),13,'fire')[0],13)
        self.assertEqual(c.effect_state['active_effects'][0]['choice'],'fire')

    def test_mage_armor_recasting_preserves_formula_ac(self):
        c = Character(name='Eryn', **{'class':'Wizard'},hp=12,max_hp=12,ac=12,
                      ability_scores=[10,14,10,16,10,10])
        party=PartyState(current_node='room',characters=[c])
        state=SimpleNamespace(party=party,save_party=lambda: None)
        args={'kind':'spell','id':'mage_armor','actor':'Eryn','targets':['Eryn']}
        resolve_catalog_action(state,args)
        resolve_catalog_action(state,args)
        self.assertEqual(c.ac,15)
        self.assertEqual(len(c.effect_state['active_effects']),1)
