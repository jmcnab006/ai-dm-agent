"""Canonical JSON spell schema contract and default behavior."""
import copy
import json
import unittest
from pathlib import Path

from rules_catalog import CATALOG, load_entry
from spell_schema import normalize_spell_entry, spell_schema


class SpellSchemaTests(unittest.TestCase):
    def test_schema_has_all_reference_and_combat_fields(self):
        schema = spell_schema()
        for field in ('name', 'classes', 'level', 'school', 'ritual', 'casting_time',
                      'range', 'components', 'component_details', 'duration',
                      'concentration', 'description', 'higher_levels', 'rolls',
                      'mechanics', 'targeting', 'effects', 'resolution', 'source'):
            self.assertIn(field, schema['properties'])
        for field in ('attack_roll', 'saving_throw', 'automatic_hit', 'damage_type',
                      'damage_dice', 'healing_dice', 'conditions_applied'):
            self.assertIn(field, schema['properties']['mechanics']['properties'])

    def test_default_fields_supplied_without_mutating_json(self):
        raw = {'id':'test_spell','name':'Test Spell','level':0,'description':'',
               'classes':[], 'mechanics':{'attack_roll':'none','saving_throw':'none'}}
        before = copy.deepcopy(raw)
        value = normalize_spell_entry(raw)
        self.assertEqual(raw, before)
        self.assertEqual(value['description'], '')
        self.assertEqual(value['school'], '')
        self.assertEqual(value['rolls'], [])
        self.assertEqual(value['component_details']['material_cost_gp'], None)
        self.assertFalse(value['requires_spell_slot'])
        self.assertFalse(value['mechanics']['automatic_hit'])
        self.assertEqual(value['source']['ruleset'], 'srd_5_2_1')

    def test_catalog_entries_keep_existing_effects_and_mechanics(self):
        for path in (CATALOG/'spells').glob('*.json'):
            raw = json.loads(path.read_text())
            normalized = load_entry('spells', path.stem)
            for key, value in raw.items():
                if isinstance(value, dict):
                    for subkey, subvalue in value.items():
                        self.assertEqual(normalized[key][subkey], subvalue, key + '.' + subkey + ' ' + path.name)
                else:
                    self.assertEqual(normalized[key], value, key + ' ' + path.name)
            self.assertIn('description', normalized)
            self.assertIn('source', normalized)

    def test_schema_is_valid_draft_2020_12(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema is optional for this independent check')
        jsonschema.Draft202012Validator.check_schema(spell_schema())
        validator = jsonschema.Draft202012Validator(spell_schema())
        for path in (CATALOG/'spells').glob('*.json'):
            entry = load_entry('spells', path.stem)
            errors = list(validator.iter_errors(entry))
            self.assertFalse(errors, f'{path.name}: {errors}')
