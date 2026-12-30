"""Narrative-first character freedom and explicit adventure item registries."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from adventure_items import audit_adventure_items
from inventory import InventoryItem
from state_manager import AdventureModule, Character, Combatant, CombatState, PartyState
from tools import execute_tool

ROOT = Path(__file__).resolve().parents[1]


class NarrativeItemTests(unittest.TestCase):
    def setUp(self):
        self.hero = Character(name='Valen', class_name='Fighter', hp=14, max_hp=24, ac=16,
                              inventory=[{'name': 'Longbow'}])
        self.state = SimpleNamespace(party=PartyState(current_node='room', characters=[self.hero]),
                                     save_party=lambda: None)

    def tool(self, name, **kwargs):
        return json.loads(execute_tool(name, kwargs, self.state))

    def test_unlisted_custom_item_is_recorded_and_equipped(self):
        result = self.tool('item_action', character_name='Valen', item='Moonblade of Echoes', operation='equip')
        self.assertEqual(result['status'], 'ok')
        self.assertTrue(result['automatically_added'])
        self.assertTrue(self.hero.inventory[-1].equipped)
        self.assertEqual(self.hero.inventory[-1].quantity, 1)

    def test_improvised_weapon_is_accepted(self):
        result = self.tool('item_action', character_name='Valen', item='Broken Bottle', operation='attack')
        self.assertEqual(result['resolution'], 'narrative')
        self.assertTrue(result['automatically_added'])
        self.assertIsNone(result['weapon'])

    def test_unlisted_consumable_requires_explicit_consumption(self):
        out = self.tool('item_action', character_name='Valen', item='Pixie Dust', operation='use')
        self.assertEqual(out['resolution'], 'narrative')
        self.assertFalse(out['consumed'])
        self.assertTrue(any(x.name == 'Pixie Dust' for x in self.hero.inventory))
        self.tool('item_action', character_name='Valen', item='Pixie Dust', operation='use', consumed=True)
        self.assertFalse(any(x.name == 'Pixie Dust' for x in self.hero.inventory))

    def test_untracked_ammo_does_not_block_player_shot(self):
        out = self.tool('item_action', character_name='Valen', item='Longbow', operation='attack', confirmed_fired=True)
        self.assertEqual(out['status'], 'ok')
        self.assertIsNone(out['ammunition_spent'])
        self.assertIn('not on the sheet', out['ammunition_note'])

    def test_declared_player_ability_and_spell_not_gated(self):
        for kind in ('spell', 'ability'):
            out = self.tool('catalog_action', actor='Valen', kind=kind,
                            id='blademaster_echo_strike', targets=['Skeleton'],
                            description='A burst of spectral blades')
            self.assertEqual(out['status'], 'narrative_adjudication')
            self.assertIn('spectral', out['description'])

    def test_spelling_variant_reaches_canonical_catalog_entry(self):
        # A spelling variant is a catalog lookup, not an invented spell.
        result = self.tool('catalog_action', actor='Valen', kind='spell',
                           id='firebolt', targets=['Skeleton'])
        self.assertEqual(result['status'], 'narrative_adjudication')
        self.assertEqual(result['id'], 'fire_bolt')
        self.assertEqual(result['reason'], 'No combat encounter; supported effects can be adjudicated narratively.')

    def test_unknown_npc_ability_not_autogranted(self):
        out = self.tool('catalog_action', actor='Unknown Dragon', kind='ability',
                        id='infinite_fire', targets=['Valen'])
        self.assertIn('error', out)

    def test_character_action_budget_is_recorded_not_enforced(self):
        from combat_events import spend_budget
        p = Combatant(name='Valen', is_player=True, initiative=10, hp=14, max_hp=24, ac=16)
        npc = Combatant(name='Goblin', is_player=False, initiative=20, hp=7, max_hp=7, ac=15)
        combat = CombatState(active=True, order=[npc, p], turn_index=0)
        self.assertEqual(spend_budget(combat, p, 'action')['status'], 'recorded')
        self.assertTrue(spend_budget(combat, p, 'action')['already_recorded'])
        self.assertEqual(spend_budget(combat, npc, 'action')['status'], 'spent')
        with self.assertRaises(ValueError):
            spend_budget(combat, npc, 'action')


class AdventureItemTests(unittest.TestCase):
    def module(self):
        return AdventureModule.model_validate({
            'nodes': {'crypt': {'name': 'Crypt', 'read_aloud': '', 'dm_secrets': '',
                                'checks': [], 'monsters': [], 'exits': {},
                                'items': [
                                    {'name': 'Dagger', 'quantity': 2},
                                    {'name': 'Moonstone Compass', 'description': 'Points north',
                                     'hidden': True},
                                    {'name': 'Moonstone Compass'}]}}})

    def test_unknown_items_must_be_registered(self):
        module = self.module()
        report = audit_adventure_items(module)
        self.assertEqual(len(report['missing']), 2)
        self.assertEqual(report['known'], 1)
        report = audit_adventure_items(module, register=True)
        self.assertEqual(report['registered'], ['Moonstone Compass'])
        self.assertEqual(module.items['moonstone_compass'].description, 'Points north')
        self.assertEqual(audit_adventure_items(module)['missing'], [])

    def test_srd_catalog_never_modified_by_registration(self):
        module = self.module()
        from inventory import CATALOG
        initial = sorted(str(p) for p in CATALOG.glob('*.json'))
        audit_adventure_items(module, register=True)
        self.assertEqual(initial, sorted(str(p) for p in CATALOG.glob('*.json')))

    def test_parser_structured_items_field(self):
        from parse_adventure import ParsedAdventureNode
        model = ParsedAdventureNode.model_validate({
            'name': 'Crypt', 'read_aloud': '', 'dm_secrets': '', 'checks': [],
            'monsters': [], 'exits': [], 'items': [{'name': 'Dagger'},
                          {'name': 'Moonstone Compass', 'hidden': True}]})
        self.assertFalse(model.items[0].hidden)
        self.assertEqual(model.items[0].quantity, 1)
        self.assertTrue(model.items[1].hidden)

    def test_parser_registers_custom_items_and_preserves_template_refs(self):
        from parse_adventure import main
        from state_manager import AdventureOverview
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'adventure.json'
            # Use an arbitrary custom item, plus a template in append mode.
            existing = {'overview': {'title': 'Crypts'}, 'nodes': {
                'entrance': {'name': 'Entrance', 'read_aloud': '', 'dm_secrets': '',
                             'checks': [], 'monsters': [{'template': 'zombie'}],
                             'exits': {}, 'items': []}}, 'items': {}}
            output.write_text(json.dumps(existing))
            node = {'name': 'Crypt', 'read_aloud': '', 'dm_secrets': '',
                    'checks': [], 'monsters': [], 'exits': {},
                    'items': [{'name': 'Silver Tuning Fork', 'quantity': 1}]}
            with (patch('parse_adventure.extract_text', return_value='crypt'),
                  patch('parse_adventure.convert_to_adventure_module',
                        return_value=(AdventureOverview(title='Crypts').model_dump(), {'crypt': node})),
                  patch.object(sys, 'argv', ['parse_adventure.py', 'unused.md', '--append', '--output', str(output)])):
                main()
            result = json.loads(output.read_text())
            self.assertIn('silver_tuning_fork', result['items'])
            self.assertEqual(result['nodes']['entrance']['monsters'], [{'template': 'zombie'}])

    def test_cli_validator_registers_without_destroying_templates(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'adventure.json'
            raw = {'overview': {'title': 'Crypts'}, 'nodes': {'crypt': {
                'name': 'Crypt', 'read_aloud': '', 'dm_secrets': '', 'checks': [],
                'monsters': [{'template': 'zombie'}], 'exits': {},
                'items': [{'name': 'Dagger', 'quantity': 1},
                          {'name': 'Unusual Silver Token'}]}}}
            path.write_text(json.dumps(raw))
            base = [sys.executable, str(ROOT / 'validate_adventure.py'),
                    '--adventure', str(path), '--party', str(Path(directory) / 'missing.json')]
            bad = __import__('subprocess').run(base, capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0, bad.stdout + bad.stderr)
            good = subprocess.run(base + ['--register-items'], capture_output=True, text=True)
            self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
            saved = json.loads(path.read_text())
            self.assertEqual(saved['nodes']['crypt']['monsters'], [{'template': 'zombie'}])
            self.assertIn('unusual_silver_token', saved['items'])
            self.assertNotIn('dagger', saved['items'])


if __name__ == '__main__':
    unittest.main()
