"""Encounter locations must not change before a room encounter is resolved."""
import json
import unittest
from unittest.mock import patch

from state_manager import AdventureModule, PartyState, Character
from tools import execute_tool


class SceneState:
    def __init__(self, party, module, save_party):
        self.party = party
        self.module = module
        self.save_party = save_party

    @property
    def active_node(self):
        return self.module.nodes[self.party.current_node]

    def environment_for_node(self):
        return self.module.overview.default_environment.model_copy(deep=True)


class EncounterTransitionTests(unittest.TestCase):
    def setUp(self):
        self.saves = []
        self.state = SceneState(
            party=PartyState(current_node='beach', characters=[
                Character(name='Lyra', class_name='Fighter', hp=18, max_hp=18, ac=16)
            ]),
            module=AdventureModule(nodes={
                'beach': dict(name='Beach', read_aloud='', dm_secrets='', checks=[],
                              monsters=[dict(name='Zombie', hp=15, ac=8, dex_mod=-2,
                                             attack_bonus=3, damage_dice='1d8+1') for _ in range(3)],
                              exits={'up': 'rest'}),
                'rest': dict(name='Dragon Rest', read_aloud='', dm_secrets='', checks=[],
                             monsters=[], exits={'down': 'beach'})
            }),
            save_party=lambda: self.saves.append(True),
        )


    def call(self, name, **args):
        return json.loads(execute_tool(name, args, self.state))

    def test_early_move_does_not_discard_zombies(self):
        result = self.call('move_to_node', next_node_id='rest')
        self.assertEqual(result['status'], 'encounter_pending')
        self.assertEqual(len(result['monsters']), 3)
        self.assertEqual(self.state.party.current_node, 'beach')
        self.assertFalse(self.saves)

    def test_combat_remains_at_beach_and_each_zombie_gets_initiative(self):
        with patch('tools.random.randint', return_value=10):
            result = self.call('start_combat', player_initiatives={'Lyra': 17})
        self.assertEqual(result['status'], 'combat_started')
        self.assertEqual(result['active_turn'], 'Lyra')
        zombies = [x for x in result['order'] if not x['is_player']]
        self.assertEqual(len(zombies), 3)
        self.assertEqual([x['name'] for x in zombies], ['Zombie 1', 'Zombie 2', 'Zombie 3'])
        self.assertTrue(all(x['initiative'] == 8 for x in zombies))
        self.assertEqual(self.state.party.combat.encounter_node_id, 'beach')
        self.assertEqual(self.call('move_to_node', next_node_id='rest')['error'][:7], 'Resolve')
        self.call('end_combat')
        self.assertEqual(self.call('move_to_node', next_node_id='rest')['status'], 'ok')
        self.assertIn('beach', self.state.party.resolved_encounter_nodes)

    def test_explicit_noncombat_bypass_is_allowed(self):
        result = self.call('move_to_node', next_node_id='rest', bypass_encounter=True)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(self.state.party.current_node, 'rest')
        self.assertIn('beach', self.state.party.resolved_encounter_nodes)

    def test_empty_scene_is_not_a_combat_encounter(self):
        self.call('move_to_node', next_node_id='rest', bypass_encounter=True)
        result = self.call('start_combat', player_initiatives={'Lyra': 17})
        self.assertIn('No monsters', result['error'])
        self.assertFalse(self.state.party.combat.active)


if __name__ == '__main__':
    unittest.main()
