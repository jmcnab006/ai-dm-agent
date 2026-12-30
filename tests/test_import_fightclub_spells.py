"""Small synthetic fixtures; no copyrighted book excerpts in the test suite."""
import json
import tempfile
import unittest
from pathlib import Path

from import_fightclub_spells import convert_spell, main, read_spells
from xml.etree import ElementTree as ET
from rules_catalog import load_entry

XML = '''<compendium version="5">
<spell><name>Arc Flash</name><classes>Wizard, Sorcerer</classes>
<level>1</level><school>EV</school><ritual>NO</ritual><time>1 action</time>
<range>60 feet</range><components>V, S, M (a copper wire)</components>
<duration>Concentration, up to 1 minute</duration>
<text>Make a ranged spell attack. On a hit, the target takes force damage.
At Higher Levels: Damage improves.</text><roll>1d6</roll><roll>2d6</roll>
</spell><spell><name>Earth Ward</name><level>2</level><school>A</school>
<text>The target makes a Dexterity saving throw.</text></spell>
</compendium>'''


class FightClubSpellImportTests(unittest.TestCase):
    def test_mapping_preserves_rolls_and_defaults(self):
        entry = convert_spell(ET.fromstring(XML).find('spell'))
        self.assertEqual(entry['school'], 'Evocation')
        self.assertEqual(entry['classes'], ['Wizard', 'Sorcerer'])
        self.assertEqual(entry['rolls'], ['1d6', '2d6'])
        self.assertTrue(entry['concentration'])
        self.assertTrue(entry['component_details']['material'])
        self.assertEqual(entry['mechanics']['attack_roll'], 'spell')
        self.assertEqual(entry['mechanics']['saving_throw'], 'situational')
        self.assertIn('Damage improves.', entry['higher_levels'])
        self.assertEqual(entry['source']['ruleset'], 'phb_2014')

    def test_saving_throw_and_absent_fields(self):
        entry = convert_spell(ET.fromstring(XML).findall('spell')[1])
        self.assertEqual(entry['mechanics']['saving_throw'], 'dex')
        self.assertEqual(entry['rolls'], [])
        self.assertEqual(entry['casting_time'], '')
        self.assertEqual(entry['component_details']['material_cost_gp'], None)

    def test_offline_conversion_and_catalog_load(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xml = root / 'source.xml'
            xml.write_text(XML, encoding='utf-8')
            output = root / 'phb_2014' / 'spells'
            self.assertEqual(main([str(xml), '--output', str(output)]), 0)
            self.assertEqual(len(list(output.glob('*.json'))), 2)
            loaded = load_entry('spells', 'arc_flash', root / 'phb_2014')
            self.assertEqual(loaded['rolls'], ['1d6', '2d6'])
            with self.assertRaises(FileExistsError):
                main([str(xml), '--output', str(output)])
            self.assertEqual(main([str(xml), '--output', str(output), '--overwrite']), 0)

    def test_duplicate_ids_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / 'dup.xml'
            file.write_text('<compendium><spell><name>Foo</name><level>1</level></spell>'
                            '<spell><name>Foo</name><level>2</level></spell></compendium>')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                read_spells(file)


if __name__ == '__main__':
    unittest.main()
