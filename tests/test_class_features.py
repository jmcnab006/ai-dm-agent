import unittest
from types import SimpleNamespace
from unittest.mock import patch
from state_manager import Character, PartyState
from engines.rules.action_engine import resolve_action

class ClassFeatureTests(unittest.TestCase):
    def test_owned_feature_and_rest(self):
        state = SimpleNamespace(party=PartyState(current_node='hall', characters=[Character(name='F', class_name='Fighter', level=3, hp=5, max_hp=30, ac=15, features=[dict(id='second_wind', name='Second Wind', max_uses=2, uses_remaining=2, recharge='Short Rest', short_rest_recovery='one')])]), save_party=lambda: None)
        args = dict(kind='ability', id='second_wind', actor='F')
        with patch('effect_handlers.roll_damage', return_value=6):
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

    def test_shared_pool_and_multiclass(self):
        paladin = Character(name='P', class_name='Paladin', level=5, class_levels={'Paladin': 2, 'Fighter': 3}, hp=5, max_hp=30, ac=15, conditions=['poisoned'], features=[dict(id='lay_on_hands', name='Lay on Hands', max_uses=10, uses_remaining=10, recharge='Long Rest'), dict(id='lay_on_hands_poison', name='Remove Poison'), dict(id='second_wind', name='Second Wind', max_uses=2, uses_remaining=2, recharge='Short Rest')])
        state = SimpleNamespace(party=PartyState(current_node='hall', characters=[paladin]), save_party=lambda: None)
        args = dict(kind='ability', actor='P')
        resolve_action(state, 'catalog_action', dict(args, id='lay_on_hands_poison'))
        self.assertNotIn('poisoned', state.party.characters[0].conditions)
        with self.assertRaises(ValueError):
            resolve_action(state, 'catalog_action', dict(args, id='lay_on_hands_poison'))
        resolve_action(state, 'catalog_action', dict(args, id='lay_on_hands', resource_amount=5))
        with self.assertRaises(ValueError):
            resolve_action(state, 'catalog_action', dict(args, id='lay_on_hands', resource_amount=1))
        with patch('effect_handlers.roll_damage', return_value=6):
            resolve_action(state, 'catalog_action', dict(args, id='second_wind'))
        state.party = PartyState.model_validate_json(state.party.model_dump_json())
        self.assertEqual(state.party.characters[0].hp, 19)
        self.assertEqual(state.party.characters[0].features[0]['uses_remaining'], 0)
        resolve_action(state, 'take_rest', dict(kind='short'))
        self.assertEqual(state.party.characters[0].features[0]['uses_remaining'], 0)
        resolve_action(state, 'take_rest', dict(kind='long'))
        self.assertEqual(state.party.characters[0].features[0]['uses_remaining'], 10)
