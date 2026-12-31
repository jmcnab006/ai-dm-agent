"""First low-effort conversion from the fully classified manual-spell audit."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from rules_catalog import load_entry
from state_manager import Character, Combatant, CombatState, PartyState


class GroupOneFlameStrikeTests(unittest.TestCase):
    def setUp(self):
        self.caster = Combatant(name='Eryn', initiative=20, hp=50, max_hp=50,
                                ac=12, is_player=True)
        self.one = Combatant(name='Target A', initiative=10, hp=100, max_hp=100, ac=13, is_player=False)
        self.two = Combatant(name='Target B', initiative=9, hp=100, max_hp=100, ac=13, is_player=False)
        combat = CombatState(active=True, round_num=1, turn_index=0,
                             order=[self.caster, self.one, self.two])
        sheet = Character(name='Eryn', **{'class': 'Cleric'}, hp=50, max_hp=50,
                          ac=12, level=11, spell_save_dc=17)
        self.saves = 0
        self.state = SimpleNamespace(party=PartyState(current_node='room',
            characters=[sheet], combat=combat), save_party=self.save)

    def save(self):
        self.saves += 1

    def cast(self, **kwargs):
        return resolve_catalog_action(self.state, {'kind':'spell', 'id':'flame_strike',
            'actor':'Eryn', **kwargs})

    def test_contract(self):
        spell = load_entry('spells', 'flame_strike')
        self.assertEqual(spell['resolution'], 'effects')
        self.assertEqual(spell['effects'][0]['op'], 'area_sequence')
        self.assertEqual(spell['effects'][0]['extra_area_dice_per_slot'], 1)

    def test_split_damage_and_successful_save(self):
        with patch('engines.rules.area_and_chain.resolve_save', side_effect=[
                {'success':False}, {'success':True}]):
            result = self.cast(targets_confirmed=True, areas=[['Target A','Target B']],
                area_damage={'fire':11,'radiant':9})
        self.assertEqual(result['affected_count'], 2)
        self.assertEqual(self.one.hp, 80)
        self.assertEqual(self.two.hp, 91) # 11//2 + 9//2
        self.assertEqual(self.saves, 1)

    def test_upcast_increases_both_damage_components(self):
        import engines.rules.area_and_chain as area
        rolled = []
        def fake_roll(dice, *args, **kwargs):
            rolled.append(dice)
            return 5
        with patch.object(area, 'roll_damage', side_effect=fake_roll), \
             patch.object(area, 'resolve_save', return_value={'success':False}):
            self.cast(targets_confirmed=True, areas=[['Target A']], slot_level=7)
        self.assertEqual(rolled, ['7d6','7d6'])
        self.assertEqual(self.one.hp, 90)

    def test_cannot_apply_without_confirmed_area_or_with_invalid_plan(self):
        result = self.cast(areas=[['Target A']], area_damage={'fire':10,'radiant':10})
        self.assertEqual(result['status'], 'pending_targeting')
        self.assertEqual(self.one.hp, 100)
        with self.assertRaises(ValueError):
            self.cast(targets_confirmed=True, areas=[['Target A','Target A']],
                      area_damage={'fire':10,'radiant':10})
        with self.assertRaises(ValueError):
            self.cast(targets_confirmed=True, areas=[['Target A']],
                      area_damage={'fire':10,'acid':10})
        self.assertEqual(self.saves, 0)
        self.assertEqual(self.one.hp, 100)


if __name__ == '__main__':
    unittest.main()
