from types import SimpleNamespace
from unittest.mock import Mock, patch
import json
import unittest
from state_manager import Character, PartyState
from engines.rules.action_engine import resolve_action
from effect_handlers import EffectContext, execute_effects
from tools import execute_tool


def state():
    return SimpleNamespace(party=PartyState(current_node='hall', characters=[
        Character(name='Hero', class_name='Fighter', hp=5, max_hp=12, ac=12)]), save_party=Mock())


class TestSharedActionEngine(unittest.TestCase):
    def test_rest_single_commit_and_event(self):
        s = state()
        result = resolve_action(s, 'take_rest', {'kind': 'long'})
        self.assertEqual(result['events'], [{'type': 'long_rest_completed', 'targets': ['Hero']}])
        self.assertEqual(s.party.characters[0].hp, 12)
        s.save_party.assert_called_once()


    def test_rollback_after_nested_save(self):
        s = state()
        from engines.rules import character_resources
        def fail(state, **kwargs):
            state.party.characters[0].hp = 1
            state.save_party()
            raise ValueError('failed')
        with patch.object(character_resources, 'take_rest', fail):
            with self.assertRaises(ValueError):
                resolve_action(s, 'take_rest', {'kind': 'short'})
        self.assertEqual(s.party.characters[0].hp, 5)
        s.save_party.assert_not_called()


    def test_generic_tool_and_direct_sheet_effect(self):
        s = state()
        result = json.loads(execute_tool('resolve_action', {'action': 'modify_character', 'inputs': {
            'attribute': 'hp', 'operation': 'restore', 'targets': 'all'}}, s))
        self.assertEqual(result['status'], 'ok')
        c = s.party.characters[0]
        execute_effects(EffectContext(s, c, c), [{'op': 'grant_temp_hp', 'amount': 4}])
        self.assertEqual(c.temp_hp, 4)
        self.assertEqual(c.effect_state['temporary_hp'], 4)


    def test_begin_rest_is_not_completion(self):
        from agent.rest_commands import run_rest_command
        s = state()
        self.assertIsNone(run_rest_command(s, 'the party begins a long rest'))
        s.save_party.assert_not_called()

    def test_catalog_choice_waits_without_mutation_and_resumes(self):
        s = state()
        args = {'kind': 'spell', 'id': 'guidance', 'actor': 'Hero', 'targets': ['Hero']}
        before = s.party.model_dump()
        for invalid in ({}, {'effect_choice': 'invalid'}):
            result = resolve_action(s, 'catalog_action', {**args, **invalid})
            self.assertEqual(result['status'], 'requires_input')
            self.assertEqual(result['required_inputs'][0]['field'], 'effect_choice')
            self.assertIn('perception', result['required_inputs'][0]['choices'])
            self.assertEqual(s.party.model_dump(), before)
            s.save_party.assert_not_called()
        result = resolve_action(s, 'catalog_action', {**args, 'effect_choice': 'Perception'})
        self.assertEqual(result['status'], 'resolved')
        s.save_party.assert_called_once()

    def test_other_catalog_choice_uses_same_contract(self):
        s = state()
        result = resolve_action(s, 'catalog_action', {'kind': 'spell', 'id': 'resistance',
                                'actor': 'Hero', 'targets': ['Hero']})
        self.assertEqual(result['status'], 'requires_input')
        self.assertIn('fire', result['required_inputs'][0]['choices'])
        s.save_party.assert_not_called()
