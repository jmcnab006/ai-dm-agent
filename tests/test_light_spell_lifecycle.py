"""Regression checks for persistent light and repeatable Produce Flame attacks."""
import unittest
from types import SimpleNamespace

from catalog_actions import resolve_catalog_action
from engines.narrative.exploration_clock import advance_exploration
from state_manager import Character, Combatant, CombatState, PartyState


class LightSpellLifecycleTests(unittest.TestCase):
    def setUp(self):
        caster = Character(name='Eryn', **{'class': 'Druid'}, hp=25, max_hp=25,
                           ac=12, level=5, ability_scores=[10, 12, 12, 10, 18, 10])
        self.caster = Combatant(name='Eryn', initiative=20, is_player=True,
                                hp=25, max_hp=25, ac=12)
        self.target = Combatant(name='Orc', initiative=10, is_player=False,
                                hp=35, max_hp=35, ac=12)
        self.party = PartyState(current_node='crypt', characters=[caster],
                                combat=CombatState(active=True, order=[self.caster, self.target],
                                                   turn_phase='active_turn'))
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def cast(self, spell, **kw):
        return resolve_catalog_action(self.state, {'kind': 'spell', 'id': spell,
            'actor': 'Eryn', **kw})

    def test_produce_flame_can_hurl_repeatedly_without_consuming_light(self):
        cast = self.cast('produce_flame', object_name='Eryn hand', object_confirmed=True)
        flame_id = cast['object']['id']
        self.assertEqual(len(self.party.world_lights), 1)
        first = self.cast('produce_flame', flame_action='hurl', targets_confirmed=True,
                          targets=['Orc'], hit_total=18, damage=8)
        self.assertTrue(first['hit'])
        self.assertEqual(first['flame_remains'], True)
        self.assertEqual(first['light_id'], flame_id)
        self.assertEqual(self.target.hp, 27)
        self.assertEqual(self.party.world_lights[0].id, flame_id)
        # Simulate the following turn; the same light continues to be usable.
        self.party.combat.round_num += 1
        self.caster.action_used = False
        second = self.cast('produce_flame', flame_action='hurl', targets_confirmed=True,
                           targets=['Orc'], hit_total=4)
        self.assertFalse(second['hit'])
        self.assertEqual(self.target.hp, 27)
        self.assertEqual(self.party.world_lights[0].id, flame_id)

    def test_produce_flame_expires_only_with_duration(self):
        self.party.combat.active = False
        self.cast('produce_flame', object_name='Eryn hand', object_confirmed=True)
        advance_exploration(self.state, activity='search', seconds=599)
        self.assertEqual(len(self.party.world_lights), 1)
        advance_exploration(self.state, activity='search', seconds=1)
        self.assertEqual(self.party.world_lights, [])

    def test_dancing_lights_daylight_and_darkness_have_light_contracts(self):
        for spell in ('dancing_lights', 'daylight', 'darkness'):
            from rules_catalog import load_entry
            entry = load_entry('spells', spell)
            self.assertEqual(entry['resolution'], 'effects')
            self.assertEqual(entry['effects'][0]['op'], 'create_light_source')


if __name__ == '__main__':
    unittest.main()
