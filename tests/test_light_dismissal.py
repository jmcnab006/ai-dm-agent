"""Explicit dismissal must mutate the authoritative object and derived statuses."""
import unittest
from types import SimpleNamespace

from agent.orchestrator import AgentOrchestrator
from catalog_actions import resolve_catalog_action
from engines.rules.object_effects import end_light_source
from state_manager import Character, PartyState


class LightDismissalTests(unittest.TestCase):
    def setUp(self):
        self.party = PartyState(current_node='crypt', characters=[
            Character(name='Eryn', **{'class': 'Wizard'}, hp=20, max_hp=20, ac=12, level=5),
            Character(name='Mara', **{'class': 'Wizard'}, hp=20, max_hp=20, ac=12, level=5),
        ])
        self.saved = []
        self.state = SimpleNamespace(party=self.party,
                                     save_party=lambda: self.saved.append(self.party.model_dump()),
                                     save_history=lambda _: None)

    def cast(self, actor='Eryn'):
        return resolve_catalog_action(self.state, {'kind': 'spell', 'id': 'light',
            'actor': actor, 'object_confirmed': True, 'object_name': actor + ' staff'})

    def test_end_clears_authoritative_object_hud_status_and_environment(self):
        self.party.environment.lighting = 'Dim light'
        cast = self.cast()
        self.assertEqual(len(self.party.environment.lighting_effects), 1)
        result = resolve_catalog_action(self.state, {'kind': 'spell', 'id': 'light',
            'actor': 'Eryn', 'light_action': 'end'})
        self.assertEqual(result['status'], 'ended')
        self.assertEqual(result['light_id'], cast['object']['id'])
        self.assertEqual(self.party.world_lights, [])
        self.assertEqual(self.party.environment.lighting_effects, [])
        self.assertEqual(self.party.environment.lighting, 'Dim light')
        restored = PartyState.model_validate(self.saved[-1])
        self.assertEqual(restored.world_lights, [])
        self.assertEqual(restored.environment.lighting_effects, [])

    def test_dismiss_one_caster_preserves_another_and_is_idempotent(self):
        self.cast('Eryn')
        mara = self.cast('Mara')
        ended = end_light_source(self.state, caster='Eryn', name='Light')
        self.assertEqual(ended['status'], 'ended')
        self.assertEqual([l.id for l in self.party.world_lights], [mara['object']['id']])
        self.assertEqual([e['caster'] for e in self.party.environment.lighting_effects], ['Mara'])
        self.assertEqual(end_light_source(self.state, caster='Eryn', name='Light')['status'], 'not_active')
        self.assertEqual(len(self.party.world_lights), 1)

    def test_local_chat_dismissal_updates_state_without_model(self):
        self.cast()
        orchestrator = AgentOrchestrator(self.state)
        messages = [{'role': 'user', 'content': 'eryn dismisses the light'}]
        response = orchestrator.run_turn(messages)
        self.assertIn('ends Light', response)
        self.assertFalse(self.party.world_lights)
        self.assertFalse(self.party.environment.lighting_effects)
        self.assertEqual(self.party.environment.lighting, 'Normal light')
        second = orchestrator.run_turn([{'role': 'user', 'content': 'eryn dispels the light'}])
        self.assertIn('No active Light', second)

    def test_other_spell_rejected_for_light_end(self):
        with self.assertRaises(ValueError):
            resolve_catalog_action(self.state, {'kind': 'spell', 'id': 'fire_bolt',
                'actor': 'Eryn', 'light_action': 'end'})


if __name__ == '__main__':
    unittest.main()
