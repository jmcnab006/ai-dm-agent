"""Installed SRD 5.2.1 catalog regression checks independent of the source PDF."""
import unittest
from rules_catalog import CATALOG, load_entry


class FullSRDCatalogTests(unittest.TestCase):
    def test_expected_complete_catalog_coverage(self):
        self.assertEqual(len(list((CATALOG / 'spells').glob('*.json'))), 339)
        self.assertEqual(len(list((CATALOG / 'monsters').glob('*.json'))), 330)

    def test_srd_source_and_noninvented_manual_resolution(self):
        for ident in ('acid_arrow', 'antipathy_sympathy', 'zone_of_truth'):
            spell = load_entry('spells', ident)
            self.assertEqual(spell['ruleset'], 'srd_5_2_1')
            self.assertEqual(spell['source']['license'], 'CC-BY-4.0')
            self.assertTrue(spell['description'])
        self.assertEqual(load_entry('spells', 'antipathy_sympathy')['level'], 8)

    def test_monster_core_stats_and_complete_named_trait(self):
        aboleth = load_entry('monsters', 'aboleth')['monster']
        self.assertEqual(aboleth['ability_scores']['dex'], 9)
        self.assertEqual(aboleth['saving_throws']['dex'], 3)
        zombie = load_entry('monsters', 'zombie')['monster']
        fortitude = [t for t in zombie['notable_traits'] if t['name'] == 'Undead Fortitude']
        self.assertEqual(len(fortitude), 1)
        self.assertIn('drops to 1 Hit Point', fortitude[0]['description'])
        self.assertIn('poisoned', zombie['condition_immunities'])


if __name__ == '__main__':
    unittest.main()
