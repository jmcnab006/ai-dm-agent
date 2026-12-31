"""Resource ownership and explicit SRD 5.2.1 resting regression tests."""
import json
import unittest
from types import SimpleNamespace

from tools import execute_tool
from state_manager import PartyState, Character, Combatant, CombatState


class CharacterResourceTests(unittest.TestCase):
    def setUp(self):
        self.party = PartyState(current_node='hall', characters=[
            Character(name='Lyra', class_name='Rogue', hp=14, max_hp=22, ac=15,
                      hit_dice=[{'die':'d8','total':4,'spent':1}],
                      features=[{'name':'Cunning Rest','recharge':'Short Rest',
                                 'max_uses':2,'uses_remaining':0}]),
            Character(name='Mara', class_name='Fighter', hp=23, max_hp=31, ac=17,
                      exhaustion=2, hit_dice=[{'die':'d10','total':4,'spent':3}]),
        ])
        self.saves=0
        self.state=SimpleNamespace(party=self.party, save_party=self.save)

    def save(self):
        self.saves += 1

    def call(self, name, **kwargs):
        return json.loads(execute_tool(name, kwargs, self.state))

    def test_party_full_hp_restoration_is_atomic_and_persisted(self):
        outcome = self.call('modify_character', attribute='hp', operation='restore',targets='all')
        self.assertEqual(outcome['status'], 'ok')
        self.assertEqual([(c.hp,c.max_hp) for c in self.party.characters],[(22,22),(31,31)])
        self.assertEqual(outcome['changes'][0]['before'],14)
        self.assertEqual(self.saves, 1)
        self.assertEqual(PartyState.model_validate_json(self.party.model_dump_json()).characters[0].hp,22)

    def test_wrong_inventory_tool_is_rejected_without_mutation(self):
        for item in ('hit points', 'hp', 'Hit Dice', 'spell slots', 'exhaustion', 'AC'):
            with self.subTest(item=item):
                result = self.call('modify_inventory', character_name='Lyra', item=item, action='add', quantity=22)
                self.assertIn('error', result)
        self.assertEqual(self.party.characters[0].inventory, [])
        self.assertEqual(self.saves, 0)

    def test_temporary_hp_sync_and_long_rest_clears(self):
        result = self.call('modify_character', attribute='temp_hp', operation='set',
                           targets=['Lyra'], value=7)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(self.party.characters[0].effect_state['temporary_hp'],7)
        self.call('take_rest', kind='long')
        self.assertEqual(self.party.characters[0].temp_hp,0)
        self.assertEqual(self.party.characters[0].effect_state['temporary_hp'],0)

    def test_exhaustion_is_bounded(self):
        result=self.call('modify_character', attribute='exhaustion', operation='increase',
                         targets=['Mara'], value=1)
        self.assertEqual(result['changes'][0]['after'],3)
        self.assertIn('error', self.call('modify_character',attribute='exhaustion',
                                       operation='increase',targets='all',value=5))
        self.assertEqual(self.party.characters[1].exhaustion,3)

    def test_invalid_batch_fails_before_editing(self):
        result=self.call('modify_character',attribute='hp',operation='restore',targets=['Lyra','Missing'])
        self.assertIn('error',result)
        self.assertEqual(self.party.characters[0].hp,14)
        self.assertEqual(self.saves,0)

    def test_heal_clamps_and_syncs_combat(self):
        self.party.combat=CombatState(active=True, order=[
            Combatant(name='Lyra', initiative=10, is_player=True, hp=14, max_hp=22, ac=15)])
        result=self.call('modify_character', attribute='hp',operation='increase',targets=['Lyra'],value=100)
        self.assertEqual(result['changes'][0]['after'],22)
        self.assertEqual(self.party.combat.order[0].hp,22)

    def test_short_rest_spends_reported_dice_and_advances_hour(self):
        result=self.call('take_rest',kind='short',hit_dice=[
            {'character':'Lyra','die':'d8','count':2,'healing':7}])
        self.assertEqual(result['rest'],'short')
        self.assertEqual(self.party.exploration_seconds,3600)
        self.assertEqual(self.party.characters[0].hp,21)
        self.assertEqual(self.party.characters[0].hit_dice[0]['spent'],3)
        self.assertEqual(self.party.characters[0].features[0]['uses_remaining'],2)
        self.assertEqual(self.party.characters[1].hp,23)

    def test_long_rest_all_hit_dice_and_hp_and_exhaustion(self):
        result=self.call('take_rest',kind='long')
        self.assertEqual(result['rest'],'long')
        self.assertEqual(self.party.exploration_seconds,28800)
        self.assertEqual([(c.hp,c.max_hp) for c in self.party.characters],[(22,22),(31,31)])
        self.assertEqual([c.hit_dice[0]['spent'] for c in self.party.characters],[0,0])
        self.assertEqual(self.party.characters[1].exhaustion,1)

    def test_invalid_rest_does_not_advance_time_or_spend_dice(self):
        result=self.call('take_rest',kind='short',hit_dice=[
            {'character':'Lyra','die':'d8','count':4,'healing':10}])
        self.assertIn('error',result)
        self.assertEqual(self.party.exploration_seconds,0)
        self.assertEqual(self.party.characters[0].hit_dice[0]['spent'],1)

    def test_combat_prevents_rest(self):
        self.party.combat.active=True
        result=self.call('take_rest',kind='long')
        self.assertIn('error',result)
        self.assertEqual(self.party.exploration_seconds,0)

    def test_zero_hp_cannot_begin_rest(self):
        self.party.characters[1].hp=0
        self.assertIn('error',self.call('take_rest',kind='short'))
        self.assertEqual(self.party.exploration_seconds,0)

    def test_unknown_attribute_fails(self):
        self.assertIn('error',self.call('modify_character',attribute='class',operation='set',targets='all',value=5))


if __name__=='__main__':
    unittest.main()

class LocalRestTriggerTests(unittest.TestCase):
    def test_declared_rest_saves_and_advances(self):
        from agent.rest_commands import run_rest_command
        c = Character(name='Eryn', class_name='Wizard', hp=5, max_hp=12, ac=12)
        party = PartyState(current_node='hall', characters=[c])
        state = SimpleNamespace(party=party, save_party=lambda: None)
        reply = run_rest_command(state, 'the party takes a long rest')
        self.assertIn('12 HP', reply)
        self.assertEqual(party.exploration_seconds, 28800)
        self.assertEqual(c.hp, 12)

    def test_questions_not_local_rest(self):
        from agent.rest_commands import run_rest_command
        for message in ('Can we take a long rest?', 'I suggest a short rest',
                        'Does the party need a long rest?'):
            self.assertIsNone(run_rest_command(None, message))
