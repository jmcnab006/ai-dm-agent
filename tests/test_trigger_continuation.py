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
                        {'op':'saving_throw','ability':'con','dc':12},
                        {'op':'apply_damage','amount':8,'damage_type':'fire','half_on_success':True}]}])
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
                self.assertFalse(state.party.combat.effect_events)

    def test_trigger_schema_accepts_save_and_damage(self):
        import json
        from pathlib import Path
        from jsonschema import Draft202012Validator
        schema = json.loads(Path('rules/schema/spell.schema.json').read_text())
        validator = Draft202012Validator({'$defs': schema['$defs'], '$ref': '#/$defs/mechanical_trigger'})
        validator.validate({'event':'turn_ended','activation':'automatic','conditions':{'always':True},'effects':[
            {'op':'saving_throw','ability':'con','dc':12},
            {'op':'apply_damage','amount':8,'damage_type':'fire','half_on_success':True}]})

    def test_player_repeat_save_expires_owned_condition_after_reload(self):
        for total in (5, 20):
            unit = Combatant(name='Hero', initiative=10, is_player=True, hp=18, max_hp=18, ac=12)
            party = PartyState(current_node='hall', characters=[Character(name='Hero', class_name='Fighter', hp=18, max_hp=18, ac=12)], combat=CombatState(active=True, order=[unit]))
            state = SimpleNamespace(party=party, save_party=Mock())
            unit = party.combat.order[0]
            add_effect(party.combat, unit, name='Hold', source='test', rounds=10, condition='paralyzed', triggers=[{
                'event':'turn_ended','activation':'automatic','conditions':{'always':True},'effects':[
                    {'op':'saving_throw','ability':'wis','dc':12},
                    {'op':'expire_effect','on_save_success':True}]}])
            tick_effects(state, unit, 'end')
            self.assertFalse(party.combat.effect_events)
            state.party = PartyState.model_validate_json(party.model_dump_json())
            args = {'total':total,'resolution_id':state.party.pending.id}
            result = submit_resolution(state,args,operation='submit_check')
            self.assertEqual('paralyzed' in state.party.combat.order[0].conditions, total == 5)
            self.assertEqual(submit_resolution(state,args,operation='submit_check'),result)
            self.assertFalse(state.party.execution_stack)
