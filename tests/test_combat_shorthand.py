"""Shorthand, character spell DC, and default noncritical behavior."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pydantic import ValidationError
from combat_shorthand import expand_combat_shorthand
from state_manager import Character, Combatant, CombatState
from combat_engine import apply_monster_damage
from tools import execute_tool


def player(**kwargs):
    return Character(name='Lyra', **{"class": 'Wizard'}, hp=20, max_hp=20, ac=12,
                     **({'spell_save_dc': 14} | kwargs))


class ShorthandTests(unittest.TestCase):
    def test_hit_ordinary_and_critical(self):
        self.assertIn('critical=false', expand_combat_shorthand('/hit "Zombie 1" 12 slashing'))
        self.assertIn('critical=true', expand_combat_shorthand('/hit "Zombie 1" 14 radiant crit'))
        with self.assertRaises(ValueError):
            expand_combat_shorthand('/hit Goblin twelve piercing')

    def test_save_init_cast_and_normal_text(self):
        self.assertIn('TOTAL 15', expand_combat_shorthand('/save "Valen" wis 15'))
        self.assertIn("'Valen': 14", expand_combat_shorthand('/init Valen=14 Lyra=18'))
        self.assertIn('half_on_success=true', expand_combat_shorthand('/cast Lyra "Burning Hands" "Zombie 1,Zombie 2" dex 3d6 fire half'))
        self.assertEqual(expand_combat_shorthand('I search the chamber'), 'I search the chamber')
        self.assertIn('next_turn', expand_combat_shorthand('/endturn'))

    def test_spell_dc_optional_and_validated(self):
        self.assertEqual(player().spell_save_dc, 14)
        self.assertIsNone(Character(name='Valen', **{"class": 'Fighter'}, hp=10, max_hp=10, ac=18).spell_save_dc)
        with self.assertRaises(ValidationError):
            player(spell_save_dc=99)

    def test_spell_uses_sheet_dc_for_monster_saves(self):
        lyra = Combatant(name='Lyra', is_player=True, initiative=15, hp=20, max_hp=20, ac=12)
        goblin = Combatant(name='Goblin', is_player=False, initiative=7, hp=10, max_hp=10, ac=13)
        from state_manager import PartyState
        party = PartyState(current_node='room', characters=[player()], combat=CombatState(active=True, order=[lyra, goblin], turn_index=0))
        calls = []
        state = SimpleNamespace(party=party, save_party=lambda: calls.append('saved'))
        args = dict(operation='spell', actor='Lyra', spell='Burning Hands', targets=['Goblin'],
                    damage_dice='1d6', damage_type='fire', save_ability='dex', half_on_success=True)
        with patch('combat_events.random.randint', return_value=2), patch('combat_engine.random.randint', return_value=3):
            result = json.loads(execute_tool('combat_event', args, state))
        self.assertNotIn('error', result)
        self.assertEqual(result['targets'][0]['save']['dc'], 14)
        self.assertEqual(calls, ['saved'])

    def test_declared_dc_overrides_sheet_without_permission_check(self):
        caster = Combatant(name='Lyra', is_player=True, initiative=15, hp=20, max_hp=20, ac=12)
        goblin = Combatant(name='Goblin', is_player=False, initiative=7, hp=10, max_hp=10, ac=13)
        party = SimpleNamespace(characters=[player()], combat=CombatState(active=True, order=[caster, goblin], turn_index=0))
        state = SimpleNamespace(party=party, save_party=lambda: None)
        args = dict(operation='spell', actor='Lyra', spell='Burning Hands', targets=['Goblin'],
                    damage_dice='1d6', damage_type='fire', save_ability='dex', save_dc=12)
        # Error path snapshots a Pydantic party object; supply real type here.
        from state_manager import PartyState
        state.party = PartyState(current_node='room', characters=[player()], combat=party.combat)
        result = json.loads(execute_tool('combat_event', args, state))
        self.assertEqual(result['targets'][0]['save']['dc'], 12)
        self.assertTrue(state.party.combat.order[0].action_used)

    def test_undead_fortitude_defaults_to_not_critical(self):
        from state_manager import MonsterAbility
        zombie = Combatant(name='Zombie', is_player=False, initiative=8, hp=4, max_hp=22, ac=8,
                           saving_throws={'con': 3}, abilities=[MonsterAbility(id='undead_fortitude', name='Undead Fortitude', type='passive')])
        with patch('combat_engine.random.randint', return_value=20):
            result = apply_monster_damage(zombie, 5, 'slashing')
        self.assertEqual(result['remaining_hp'], 1)
        self.assertEqual(result['events'][0]['type'], 'undead_fortitude')
        zombie.hp = 4
        result = apply_monster_damage(zombie, 5, 'radiant')
        self.assertEqual(result['remaining_hp'], 0)


if __name__ == '__main__':
    unittest.main()
