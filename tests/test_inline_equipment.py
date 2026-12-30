"""Inline equipment declarations update the actual inventory, not just prompts."""
import unittest
from types import SimpleNamespace
from state_manager import Character, PartyState
from inline_equipment import apply_inline_equipment, parse_inline_equipment


def session(items=None):
    hero = Character(name='Lyra', full_name='Lyra Brightblade', class_name='Fighter', hp=18, max_hp=18, ac=14,
                     inventory=items if items is not None else [{'name': 'Dagger'}])
    saved = []
    state = SimpleNamespace(party=PartyState(current_node='test', characters=[hero]),
                            save_party=lambda: saved.append(True))
    return state, saved


class InlineEquipmentTests(unittest.TestCase):
    def test_draw_and_stow(self):
        state, saved = session()
        note = apply_inline_equipment('Lyra draws her dagger.', state)
        self.assertTrue(state.party.characters[0].inventory[0].equipped)
        self.assertIn('EQUIPMENT ALREADY UPDATED', note)
        self.assertEqual(len(saved), 1)
        apply_inline_equipment('Lyra stows her dagger.', state)
        self.assertFalse(state.party.characters[0].inventory[0].equipped)
        self.assertEqual(len(saved), 2)

    def test_full_name_draw(self):
        state, saved = session()
        apply_inline_equipment('Lyra Brightblade draws her dagger.', state)
        self.assertTrue(state.party.characters[0].inventory[0].equipped)
        self.assertEqual(len(saved), 1)

    def test_synonyms_and_case(self):
        state, _ = session()
        apply_inline_equipment('lyra equips a DAGGER', state)
        self.assertTrue(state.party.characters[0].inventory[0].equipped)
        apply_inline_equipment('Lyra sheathes her dagger', state)
        self.assertFalse(state.party.characters[0].inventory[0].equipped)

    def test_new_item_is_accepted(self):
        state, saved = session([])
        apply_inline_equipment('Lyra draws her Moonblade.', state)
        item = next(x for x in state.party.characters[0].inventory if x.name == 'Moonblade')
        self.assertTrue(item.equipped)
        self.assertEqual(len(saved), 1)

    def test_attacks_after_draw(self):
        state, _ = session()
        declaration = parse_inline_equipment('Lyra draws her dagger and attacks Zombie 1 hit=12 damage=7', state)
        self.assertEqual(declaration.item_name, 'dagger')
        self.assertEqual(declaration.operation, 'equip')

    def test_not_a_declaration(self):
        state, saved = session()
        for text in ['Lyra draws attention.', 'The zombie draws a sword.',
                     'Lyra searches the crypt.', 'The captain describes a weapon.',
                     'Lyra draws her dagger and stows her dagger']:
            self.assertIsNone(apply_inline_equipment(text, state), text)
        self.assertFalse(state.party.characters[0].inventory[0].equipped)
        self.assertEqual(saved, [])

if __name__ == '__main__':
    unittest.main()
