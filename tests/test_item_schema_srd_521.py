"""Schema, coverage, provenance, and curated-mechanics regression tests."""
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator
from inventory import ItemCatalog
from import_srd_521_items import slug, identify_magic, merge_existing

ROOT=Path(__file__).resolve().parents[1]
ITEMS=ROOT/'rules/srd_5_2_1/items'
SCHEMA=ROOT/'rules/schema/item.schema.json'

class ItemSchemaSrdTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=ItemCatalog(ITEMS)
        cls.validator=Draft202012Validator(json.loads(SCHEMA.read_text()))

    def test_all_items_conform_to_canonical_json_schema(self):
        for path in sorted(ITEMS.glob('*.json')):
            with self.subTest(item=path.stem):
                data=json.loads(path.read_text())
                self.validator.validate(data)
                self.assertEqual(path.stem,data['id'])

    def test_import_count_and_unique_ids(self):
        self.assertGreaterEqual(len(self.catalog.by_id),425)
        magic=[i for i in self.catalog.by_id.values() if i.magic]
        self.assertGreaterEqual(len(magic),258)
        self.assertTrue(any(x.category=='tool' for x in self.catalog.by_id.values()))
        self.assertTrue(any(x.category=='weapon' for x in self.catalog.by_id.values()))
        self.assertTrue(any(x.category=='armor' for x in self.catalog.by_id.values()))

    def test_magic_reference_is_not_automatically_executable(self):
        item=self.catalog.get('Bag of Holding')
        self.assertEqual(item.rarity,'uncommon')
        self.assertTrue(item.magic)
        self.assertEqual(item.mechanical_review,'manual')
        self.assertIn('Astral Plane',item.description)
        self.assertFalse(item.effects)

    def test_complex_attunement_and_variant_rarity(self):
        self.assertEqual(self.catalog.get('Frost Brand').rarity,'very_rare')
        self.assertIn('Attunement',self.catalog.get('Frost Brand').attunement)
        self.assertEqual(self.catalog.get('Weapon, +1, +2, or +3').rarity,'varies')

    def test_curated_items_keep_mechanics(self):
        self.assertEqual(self.catalog.get('Shield').armor['ac_bonus'],2)
        self.assertEqual(self.catalog.get('Potion of Healing').effects[0]['op'],'restore_hp')
        self.assertEqual(self.catalog.get('Dagger').damage['dice'],'1d4')
        self.assertEqual(self.catalog.get('Blowgun').fixed_damage,1)

    def test_source_and_attribution(self):
        for name in ('Animated Shield','Alchemist’s Fire','Frost Brand','Padded Armor'):
            with self.subTest(name=name):
                item=self.catalog.get(name)
                self.assertEqual(item.source['license'],'CC-BY-4.0')
                self.assertEqual(item.source['document'],'SRD 5.2.1')
                self.assertGreaterEqual(item.source['page'],1)

    def test_merging_legacy_executable_effects(self):
        curated={'id':'potion_of_healing','name':'Potion of Healing','category':'potion',
                 'effects':[{'op':'restore_hp','dice':'2d4+2'}]}
        updated={'id':'potion_of_healing','name':'Potion of Healing','category':'potion',
                 'description':'New reference text','source':{'document':'SRD 5.2.1'}}
        merged=merge_existing(updated,curated)
        self.assertEqual(merged['effects'],curated['effects'])
        self.assertEqual(merged['description'],'New reference text')
        self.assertEqual(merged['mechanical_review'],'curated')

    def test_slug_handles_apostrophes_and_variants(self):
        self.assertEqual(slug('Alchemist’s Fire'),'alchemist_s_fire')
        self.assertEqual(slug('Weapon, +1, +2, or +3'),'weapon_1_2_or_3')

    def test_metadata_parse_does_not_invent_executable_damage(self):
        entry=identify_magic('Test Artifact','Wondrous Item, Legendary (Requires Attunement)',
                             'Does something undefined.',220)
        self.assertEqual(entry['rarity'],'legendary')
        self.assertEqual(entry['mechanical_review'],'manual')
        self.assertNotIn('effects',entry)

if __name__=='__main__': unittest.main()
