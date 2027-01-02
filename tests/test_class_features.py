import unittest
from types import SimpleNamespace
from unittest.mock import patch
from state_manager import Character, PartyState
from engines.rules.action_engine import resolve_action

class ClassFeatureTests(unittest.TestCase):
    def test_owned_feature_and_rest(self):
        state = SimpleNamespace(party=PartyState(current_node='hall', characters=[Character(name='F', class_name='Fighter', level=3, hp=5, max_hp=30, ac=15, features=[dict(id='second_wind', name='Second Wind', max_uses=2, uses_remaining=2, recharge='Short Rest', short_rest_recovery='one')])]), save_party=lambda: None)
        args = dict(kind='ability', id='second_wind', actor='F')
        with patch('combat_engine.roll_damage', return_value=6):
            resolve_action(state, 'catalog_action', args)
            resolve_action(state, 'catalog_action', args)
        with self.assertRaises(ValueError):
            resolve_action(state, 'catalog_action', args)
        with self.assertRaises(ValueError):
            resolve_action(state, 'catalog_action', dict(args, id='lay_on_hands'))
        state.party = PartyState.model_validate_json(state.party.model_dump_json())
        self.assertEqual(state.party.characters[0].hp, 23)
        resolve_action(state, 'take_rest', dict(kind='short'))
        self.assertEqual(state.party.characters[0].features[0]['uses_remaining'], 1)
        resolve_action(state, 'take_rest', dict(kind='long'))
        self.assertEqual(state.party.characters[0].features[0]['uses_remaining'], 2)
