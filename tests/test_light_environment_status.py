"""Lighting status must agree with active source-owned world objects."""
import unittest
from types import SimpleNamespace

from catalog_actions import resolve_catalog_action
from engines.narrative.exploration_clock import advance_exploration
from engines.rules.object_effects import change_light, refresh_scene_lighting
from state_manager import Character, PartyState


class LightEnvironmentStatusTests(unittest.TestCase):
    def setUp(self):
        caster = Character(name='Eryn', **{'class': 'Wizard'}, hp=20, max_hp=20,
                           ac=12, level=5)
        self.party = PartyState(current_node='crypt', characters=[caster])
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def cast(self, spell, name='stone', **options):
        return resolve_catalog_action(self.state, dict(kind='spell', id=spell,
            actor='Eryn', object_confirmed=True, object_name=name, **options))

    def test_light_creates_status_and_updates_scene_without_erasing_ambient(self):
        self.party.environment.lighting = 'Dim candlelight'
        light = self.cast('light', 'altar')
        self.assertEqual(len(self.party.environment.lighting_effects), 1)
        status = self.party.environment.lighting_effects[0]
        self.assertEqual(status['id'], light['object']['id'])
        self.assertEqual(status['name'], 'Light')
        self.assertEqual(status['source'], 'spell')
        self.assertEqual(status['object_name'], 'altar')
        self.assertIn('Light: bright 20 ft', self.party.environment.lighting)
        self.assertEqual(self.party.environment.ambient_lighting, 'Dim candlelight')
        self.assertEqual(light['environment']['lighting'], self.party.environment.lighting)

    def test_recast_and_expire_clean_up_status_and_restore_ambient(self):
        first = self.cast('light', 'altar')
        second = self.cast('light', 'orb')
        self.assertEqual(len(self.party.environment.lighting_effects), 1)
        self.assertNotEqual(first['object']['id'], second['object']['id'])
        self.assertEqual(self.party.environment.lighting_effects[0]['id'], second['object']['id'])
        advance_exploration(self.state, activity='search', seconds=3600)
        self.assertEqual(self.party.environment.lighting_effects, [])
        self.assertEqual(self.party.environment.lighting, 'Normal light')

    def test_cover_and_darkness_reflect_effect_status(self):
        light = self.cast('light', 'lantern')
        change_light(self.state, caster='Eryn', light_id=light['object']['id'],
                     operation='cover', confirmed=True, covered=True)
        self.assertTrue(self.party.environment.lighting_effects[0]['opaque_covered'])
        self.assertEqual(self.party.environment.lighting, 'Normal light')
        darkness = self.cast('darkness', 'archway', overlap_light_ids=[light['object']['id']])
        self.assertEqual([e['name'] for e in self.party.environment.lighting_effects], ['Darkness'])
        self.assertIn('magical darkness', self.party.environment.lighting)
        self.assertEqual(darkness['dispelled'][0]['name'], 'Light')

    def test_environment_roundtrip_and_scene_filter(self):
        self.cast('light', 'altar')
        restored = PartyState.model_validate(self.party.model_dump())
        self.assertEqual(len(restored.environment.lighting_effects), 1)
        restored.current_node = 'next_room'
        restored.environment.lighting = 'Natural dark'
        restored.environment.ambient_lighting = None
        refresh_scene_lighting(restored)
        self.assertEqual(restored.environment.lighting_effects, [])
        self.assertEqual(restored.environment.lighting, 'Natural dark')
        self.assertEqual(len(restored.world_lights), 1)


if __name__ == '__main__':
    unittest.main()
