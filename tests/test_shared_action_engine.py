from types import SimpleNamespace
from unittest.mock import Mock, patch
import json
import unittest
from state_manager import Character, PartyState
from engines.rules.action_engine import resolve_action
from effect_handlers import MechanicalContext, execute_effects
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
        execute_effects(MechanicalContext(s, c, c), [{'op': 'grant_temp_hp', 'amount': 4}])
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
        from engines.rules.action_engine import submit_resolution
        result = resolve_action(s, 'catalog_action', args)
        self.assertEqual(result['status'], 'requires_input')
        self.assertEqual(s.party.model_dump(exclude={'pending_action'}), {k:v for k,v in before.items() if k != 'pending_action'})
        with self.assertRaises(ValueError):
            submit_resolution(s, {'effect_choice': 'invalid'}, action_id=result['action_id'])
        result = submit_resolution(s, {'effect_choice': 'Perception'}, action_id=result['action_id'])
        self.assertEqual(result['status'], 'resolved')
        self.assertIsNone(s.party.pending_action)

    def test_other_catalog_choice_uses_same_contract(self):
        s = state()
        result = resolve_action(s, 'catalog_action', {'kind': 'spell', 'id': 'resistance',
                                'actor': 'Hero', 'targets': ['Hero']})
        self.assertEqual(result['status'], 'requires_input')
        self.assertIn('fire', result['required_inputs'][0]['choices'])
        s.save_party.assert_called_once()

    def test_tool_error_rolls_back_mutation_and_deferred_save(self):
        s = state()
        def reject(name, args, state):
            state.party.characters[0].hp = 1
            state.save_party()
            return json.dumps({'error': 'rejected'})
        with patch('tools.combat_tools.execute_tool', reject):
            self.assertEqual(json.loads(execute_tool('next_turn', {}, s)), {'error': 'rejected'})
        self.assertEqual(s.party.characters[0].hp, 5)
        s.save_party.assert_not_called()

    def test_nested_tool_commit_once(self):
        s = state()
        execute_tool('resolve_action', {'action': 'take_rest', 'inputs': {'kind': 'long'}}, s)
        self.assertEqual(s.party.characters[0].hp, 12)
        s.save_party.assert_called_once()

    def test_commit_failure_restores_party(self):
        s = state()
        s.save_party.side_effect = OSError('disk failure')
        with self.assertRaises(OSError):
            resolve_action(s, 'take_rest', {'kind': 'long'})
        self.assertEqual(s.party.characters[0].hp, 5)
