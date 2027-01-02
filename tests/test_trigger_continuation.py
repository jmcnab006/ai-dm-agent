import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from state_manager import PartyState, Character, CombatState, Combatant
from engines.combat.persistent_effects import add_effect, tick_effects
from engines.rules.action_engine import submit_resolution, action_transaction


class TriggerContinuationTests(unittest.TestCase):
    def test_save_reload_resume_and_replay(self):
        for total, expected in [(15, 13), (5, 9)]:
            with self.subTest(total=total):
                unit = Combatant(name='Hero', initiative=10, is_player=True, hp=18, max_hp=18, ac=12)
                party = PartyState(current_node='hall', characters=[Character(name='Hero', class_name='Fighter', hp=18, max_hp=18, ac=12)], combat=CombatState(active=True, order=[unit]))
                state = SimpleNamespace(party=party, save_party=Mock())
                unit = party.combat.order[0]
                add_effect(party.combat, unit, name='Burn', source='test', rounds=1, triggers=[{
                    'event':'turn_started','activation':'automatic','conditions':{'always':True}, 'usage':{'limit':1}, 'effects':[
                        {'op':'apply_damage','amount':1,'damage_type':'fire'},
                        {'op':'saving_throw','ability':'con','dc':12,'result':'burn_save'},
                        {'op':'apply_damage','amount':8,'damage_type':'fire','when':{'field':'burn_save','equals':False}}, {'op':'apply_damage','amount':8,'damage_type':'fire','scale':'half','when':{'field':'burn_save','equals':True}}]}])
                with action_transaction(state):
                    tick_effects(state, unit, 'start')
                self.assertEqual(unit.hp, 17)
                self.assertEqual(party.execution_stack[0].checkpoints['cursor'], 1)
                state.party = PartyState.model_validate_json(party.model_dump_json())
                args = {'total':total,'resolution_id':state.party.pending.id}
                result = submit_resolution(state,args,operation='submit_check')
                self.assertIn('continuation',result)
                self.assertEqual(state.party.combat.order[0].hp,expected)
                self.assertEqual(state.party.characters[0].hp,expected)
                self.assertFalse(state.party.execution_stack)
                self.assertEqual(submit_resolution(state,args,operation='submit_check'),result)
                self.assertEqual(state.party.combat.order[0].hp,expected)

    def test_nested_branch_resume(self):
        unit = Combatant(name='Hero', initiative=10, is_player=True, hp=18, max_hp=18, ac=12)
        party = PartyState(current_node='hall', characters=[Character(name='Hero', class_name='Fighter', hp=18, max_hp=18, ac=12)], combat=CombatState(active=True, order=[unit]))
        state = SimpleNamespace(party=party, save_party=Mock())
        effects = [{'op':'roll_dice','dice':'1d2','result':'choice'},
                   {'op':'branch','when':{'field':'choice','in':[1,2]},'effects':[
                       {'op':'apply_damage','amount':1,'damage_type':'fire'},
                       {'op':'branch','when':{'field':'choice','in':[1,2]},'effects':[
                           {'op':'saving_throw','ability':'wis','dc':12,'result':'resist'},
                           {'op':'apply_damage','amount':3,'damage_type':'fire','when':{'field':'resist','equals':False}}]}]},
                   {'op':'apply_damage','amount':2,'damage_type':'fire'}]
        add_effect(party.combat, unit, name='Branch', source='test', rounds=3, triggers=[{
            'event':'turn_started','activation':'automatic','conditions':{'always':True},'effects':effects}])
        with action_transaction(state):
            tick_effects(state, unit, 'start')
        self.assertEqual(unit.hp, 17)
        self.assertEqual(effects[1]['op'], 'branch')
        state.party = PartyState.model_validate_json(party.model_dump_json())
        args = {'total':5,'resolution_id':state.party.pending.id}
        result = submit_resolution(state,args,operation='submit_check')
        self.assertEqual(state.party.combat.order[0].hp,12)
        self.assertFalse(state.party.execution_stack)
        self.assertEqual(submit_resolution(state,args,operation='submit_check'),result)
        self.assertEqual(state.party.combat.order[0].hp,12)

    def test_trigger_schema_accepts_save_and_damage(self):
        import json
        from pathlib import Path
        from jsonschema import Draft202012Validator
        schema = json.loads(Path('rules/schema/spell.schema.json').read_text())
        validator = Draft202012Validator({'$defs': schema['$defs'], '$ref': '#/$defs/mechanical_trigger'})
        validator.validate({'event':'turn_ended','activation':'automatic','conditions':{'always':True},'effects':[
            {'op':'saving_throw','ability':'con','dc':12},
            {'op':'apply_damage','amount':8,'damage_type':'fire','when':{'field':'save_success','equals':False}}, {'op':'apply_damage','amount':8,'damage_type':'fire','scale':'half','when':{'field':'save_success','equals':True}}]})

    def test_player_repeat_save_expires_owned_condition_after_reload(self):
        for total in (5, 20):
            unit = Combatant(name='Hero', initiative=10, is_player=True, hp=18, max_hp=18, ac=12)
            party = PartyState(current_node='hall', characters=[Character(name='Hero', class_name='Fighter', hp=18, max_hp=18, ac=12)], combat=CombatState(active=True, order=[unit]))
            state = SimpleNamespace(party=party, save_party=Mock())
            unit = party.combat.order[0]
            add_effect(party.combat, unit, name='Hold', source='test', rounds=10, condition='paralyzed', triggers=[{
                'event':'turn_ended','activation':'automatic','conditions':{'always':True},'effects':[
                    {'op':'saving_throw','ability':'wis','dc':12},
                    {'op':'expire_effect','when':{'field':'save_success','equals':True}}]}])
            tick_effects(state, unit, 'end')
            state.party = PartyState.model_validate_json(party.model_dump_json())
            args = {'total':total,'resolution_id':state.party.pending.id}
            result = submit_resolution(state,args,operation='submit_check')
            self.assertEqual('paralyzed' in state.party.combat.order[0].conditions, total == 5)
            self.assertEqual(submit_resolution(state,args,operation='submit_check'),result)
            self.assertFalse(state.party.execution_stack)

    def test_recursive_result_conditions_fail_closed(self):
        from engines.rules.mechanical_events import result_matches
        condition = {'all': [{'field': 'save_success', 'equals': True},
                             {'not': {'field': 'adjudication_outcome', 'equals': 'no_effect'}}]}
        self.assertTrue(result_matches(condition, {'save_success': True, 'adjudication_outcome': 'success'}))
        self.assertFalse(result_matches(condition, {'save_success': True}))
        self.assertFalse(result_matches(condition, {'save_success': False, 'adjudication_outcome': 'success'}))
        with self.assertRaises(ValueError):
            result_matches({'field': 'invalid.name', 'equals': True}, {})
        self.assertFalse(result_matches({'field': 'unknown', 'equals': True}, {}))
        self.assertTrue(result_matches({'field': 'behavior_roll', 'in': [2, 3]}, {'behavior_roll': 3}))
        self.assertFalse(result_matches({'field': 'behavior_roll', 'equals': 1}, {'behavior_roll': True}))
