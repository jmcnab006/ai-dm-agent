"""AC is a character-sheet total; catalog equipment contributes only deltas."""
import json
import unittest
from types import SimpleNamespace

from inventory import InventoryItem, resolve_item_action
from state_manager import Character
from tools import execute_tool


class ArmorClassAdjustmentTests(unittest.TestCase):
    def setUp(self):
        self.saves = 0
        self.character = Character.model_validate({
            'name': 'Mara', 'full_name': 'Mara Ironhand', 'class': 'Fighter',
            'hp': 15, 'max_hp': 15, 'ac': 18,
            'inventory': [{'name': 'Shield', 'equipped': True},
                          {'name': 'Dagger', 'equipped': False}],
        })
        self.unit = SimpleNamespace(is_player=True, name='Mara', ac=18)
        self.state = SimpleNamespace(
            party=SimpleNamespace(characters=[self.character],
                                  combat=SimpleNamespace(order=[self.unit])),
            save_party=self.save,
        )

    def save(self):
        self.saves += 1

    def item(self, operation, item='Shield'):
        return resolve_item_action(self.state, {'character_name': 'Mara',
                                               'item': item, 'operation': operation})

    def test_stow_and_draw_apply_only_catalog_delta(self):
        r = self.item('unequip')
        self.assertEqual((r['ac_delta'], r['new_ac']), (-2, 16))
        self.assertEqual(self.unit.ac, 16)
        self.assertEqual(self.item('unequip')['ac_delta'], 0)
        self.assertEqual(self.character.ac, 16)
        r = self.item('equip')
        self.assertEqual((r['ac_delta'], r['new_ac']), (2, 18))
        self.assertEqual(self.unit.ac, 18)
        self.assertEqual(self.item('equip')['ac_delta'], 0)
        self.assertEqual(self.character.ac, 18)
        self.assertEqual(self.saves, 4)

    def test_non_ac_equipment_no_change(self):
        self.item('equip', 'Dagger')
        self.assertEqual(self.character.ac, 18)

    def test_explicit_absolute_and_delta_use_full_name(self):
        r = json.loads(execute_tool('modify_ac', {'character_name': 'Mara Ironhand', 'delta': 3}, self.state))
        self.assertEqual(r['new_ac'], 21)
        self.assertEqual(self.unit.ac, 21)
        r = json.loads(execute_tool('modify_ac', {'character_name': 'Mara', 'ac': 15}, self.state))
        self.assertEqual(r['new_ac'], 15)
        self.assertEqual(self.unit.ac, 15)

    def test_invalid_ac_request_preserves_state(self):
        for args in ({'ac': 14, 'delta': -2}, {}, {'delta': -100}, {'ac': '20'}):
            result = json.loads(execute_tool('modify_ac', {'character_name':'Mara', **args}, self.state))
            self.assertIn('error', result)
        self.assertEqual(self.character.ac, 18)
        self.assertEqual(self.saves, 0)

    def test_double_shields_do_not_stack(self):
        self.character.inventory.append(InventoryItem(name='Shield', equipped=True, id='backup'))
        self.character.inventory[0].id = 'primary'
        resolve_item_action(self.state, {'character_name': 'Mara', 'item': 'Shield',
                                         'item_id': 'primary', 'operation': 'unequip'})
        self.assertEqual(self.character.ac, 18)
        self.assertEqual(self.unit.ac, 18)


if __name__ == '__main__':
    unittest.main()
