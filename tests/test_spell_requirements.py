"""Metadata-driven spell parsing; no individual spell names in parser code."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from combat_shorthand import expand_inline_combat
from rules_catalog import find_spell_in_text, resolve_spell_id, load_entry, validate_catalog, validate_spell


class SpellRequirementsTests(unittest.TestCase):
    def test_every_spell_declares_mechanics(self):
        self.assertGreaterEqual(validate_catalog()['spells'], 58)
        magic = load_entry('spells', 'magic_missile')['mechanics']
        self.assertEqual(magic['attack_roll'], 'none')
        self.assertEqual(magic['saving_throw'], 'none')
        self.assertTrue(magic['automatic_hit'])
        fireball = load_entry('spells', 'fireball')['mechanics']
        self.assertEqual(fireball['saving_throw'], 'dex')
        self.assertFalse(fireball['automatic_hit'])

    def test_parser_follows_alternate_spell_catalog_data(self):
        # Changing JSON alone changes parsing, without Python branching.
        entry = load_entry('spells', 'magic_missile')
        entry['mechanics'] = {'attack_roll':'spell', 'saving_throw':'none', 'automatic_hit':False, 'damage_type':'cold'}
        with patch('rules_catalog.find_spell_in_text', return_value=entry):
            output = expand_inline_combat('Lyra casts Magic Missile damage=9')
        self.assertIn('attack_roll_required=true', output)
        self.assertIn("damage_type='cold'", output)

    def test_spacing_insensitive_spell_name_and_tool_id(self):
        for form in ('Fire Bolt', 'Firebolt', 'fire-bolt', 'fire_bolt'):
            with self.subTest(form=form):
                self.assertEqual(resolve_spell_id(form), 'fire_bolt')
                spell = find_spell_in_text(f'Eryn casts {form} at a sailor')
                self.assertIsNotNone(spell)
                self.assertEqual(spell['id'], 'fire_bolt')
                expanded = expand_inline_combat(f'Eryn casts {form} hit=10 damage=8')
                self.assertIn("spell_id='fire_bolt'", expanded)
                self.assertIn('attack_roll_required=true', expanded)
        self.assertIsNone(resolve_spell_id('fireblast is made up'))

    def test_declared_aliases_and_schema(self):
        import jsonschema
        from spell_schema import spell_schema
        entry = load_entry("spells", "fire_bolt")
        self.assertIn("Firebolt", entry["aliases"])
        self.assertEqual(entry["resolution"], "effects")
        jsonschema.validate(entry, spell_schema())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "spells").mkdir()
            custom = {"id": "arcane_bolt", "name": "Arcane Bolt", "level": 0,
                      "aliases": ["magic zapp"], "resolution": "manual",
                      "effects": [], "mechanics": {"attack_roll": "spell",
                      "saving_throw": "none", "automatic_hit": False}}
            (root / "spells" / "arcane_bolt.json").write_text(json.dumps(custom))
            self.assertEqual(resolve_spell_id("Magic Zapp", root), "arcane_bolt")
            self.assertEqual(find_spell_in_text("I cast magic zapp", root)["id"], "arcane_bolt")
            custom["aliases"] = ["magic-zapp", "magic zapp"]
            with self.assertRaisesRegex(ValueError, "Duplicate normalized"):
                validate_spell(custom)

    def test_unknown_spell_still_accepted(self):
        output = expand_inline_combat('Lyra casts Glitterblast damage=13')
        self.assertIn('no unambiguous catalog spell', output)
        self.assertNotIn('requires both', output)

    def test_invalid_metadata_rejected(self):
        entry=load_entry('spells','magic_missile')
        entry['mechanics']['automatic_hit']=True
        entry['mechanics']['attack_roll']='spell'
        with self.assertRaisesRegex(ValueError, 'Automatic-hit'):
            validate_spell(entry)

    def test_multi_spell_ambiguity_does_not_guess(self):
        self.assertIsNone(find_spell_in_text('Lyra compares Magic Missile and Fireball'))
