"""SRD PDF importer tests; synthetic lines require no downloaded PDF."""
import json
import tempfile
import unittest
from pathlib import Path

from import_srd_521 import (
    Line, clean, is_red, slug, parse_monster, parse_spell, reconcile,
    spell_heading, monster_heading, install, page_lines, named_features,
)


def line(text, color=0, page=108):
    return Line(text, page, 90, 80, 13, color, True)


RED = 0xAA2424


class SRDImporterTests(unittest.TestCase):
    def test_spell_parses_visual_schema(self):
        records = [line('Animal Messenger', RED),
                   line('Level 2 Enchantment (Bard, Druid, Ranger)'),
                   line('Casting Time: Action or Ritual'), line('Range: 30 feet'),
                   line('Components: V, S, M (a morsel of food)'),
                   line('Duration: 24 hours'),
                   line('The tiny creature delivers a message.'),
                   line('Using a Higher-Level Spell Slot. You gain 48 hours.')]
        self.assertTrue(spell_heading(records, 0))
        entry = parse_spell(records)
        self.assertEqual(entry['level'], 2)
        self.assertEqual(entry['classes'], ['Bard', 'Druid', 'Ranger'])
        self.assertTrue(entry['ritual'])
        self.assertEqual(entry['component_details']['material_text'], 'a morsel of food')
        self.assertEqual(entry['resolution'], 'manual')
        self.assertEqual(entry['source']['page'], 108)

    def test_monster_parse_and_incomplete_scores_fails(self):
        txt = ['Air Elemental', 'Large Elemental, Neutral',
               'AC 15 Initiative +5 (15)', 'HP 90 (12d10 + 24)',
               'Speed 10 ft., Fly 90 ft. (hover)',
               'Str 14 +2 +2 Dex 20 +5 +5 Con 14 +2 +2',
               'Int 6 -2 -2 Wis 10 +0 +0 Cha 6 -2 -2',
               'Resistances Bludgeoning, Lightning, Piercing, Slashing',
               'Senses Darkvision 60 ft.; Passive Perception 10',
               'Languages Primordial (Auran)', 'CR 5 (XP 1,800; PB +3)',
               'Traits', 'Air Form. The elemental can enter a creature’s space.',
               'Actions', 'Thunderous Slam. Melee Attack Roll: +8, reach 10 ft. Hit: 14 (2d8 + 5) Thunder damage.']
        records = [line(t, RED if i == 0 else 0, 258) for i,t in enumerate(txt)]
        self.assertTrue(monster_heading(records, 0))
        entry = parse_monster(records)
        block = entry['monster']
        self.assertEqual(block['ac'], 15)
        self.assertEqual(block['hp'], 90)
        self.assertEqual(block['speed']['fly'], 90)
        self.assertEqual(block['attacks'][0]['attack_bonus'], 8)
        self.assertEqual(block['attacks'][0]['damage'][0]['dice'], '2d8+5')
        self.assertEqual(block['ability_scores']['wis'], 10)
        with self.assertRaisesRegex(ValueError, 'incomplete ability'):
            parse_monster([v for v in records if not v.text.startswith('Int ')])


    def test_spell_singular_component_header(self):
        records = [line('Barkskin', RED), line('Level 2 Transmutation (Druid, Ranger)'),
                   line('Casting Time: Bonus Action'), line('Range: Touch'),
                   line('Component: V, S, M (a handful of bark)'),
                   line('Duration: 1 hour'), line('The skin takes on a barklike texture.')]
        entry = parse_spell(records)
        self.assertTrue(entry['component_details']['material'])
        self.assertIn('bark', entry['components'])

    def test_new_statblock_heading_without_duplicate_title(self):
        records = [line('Wolf', RED), line('Medium Beast, Unaligned'),
                   line('AC 12 Initiative +2 (12)'), line('HP 11 (2d8 + 2)')]
        self.assertTrue(monster_heading(records, 0))

    def test_wrapped_traits_remain_one_named_entry(self):
        traits = named_features([
            'Undead Fortitude. If damage reduces the zombie to 0',
            'Hit Points, it can make a saving throw unless the damage is',
            'from a Critical Hit. On a successful save, the zombie',
            'drops to 1 Hit Point instead.',
        ])
        self.assertEqual(len(traits), 1)
        self.assertEqual(traits[0]['name'], 'Undead Fortitude')
        self.assertIn('drops to 1 Hit Point', traits[0]['description'])

    def test_condition_immunities_are_separate(self):
        txt = ['Spirit', 'Medium Undead, Unaligned',
               'AC 12 Initiative +2 (12)', 'HP 22 (4d8 + 4)', 'Speed 30 ft.',
               'Str 10 +0 +0 Dex 10 +0 +0 Con 10 +0 +0',
               'Int 10 +0 +0 Wis 10 +0 +0 Cha 10 +0 +0',
               'Immunities Poison; Charmed, Exhaustion, Poisoned',
               'CR 1 (XP 200; PB +2)', 'Traits',
               'Ethereal. The spirit can pass through walls.']
        records = [line(t, RED if i == 0 else 0) for i,t in enumerate(txt)]
        creature = parse_monster(records)['monster']
        self.assertEqual(creature['damage_immunities'], ['poison'])
        self.assertEqual(creature['condition_immunities'], ['charmed', 'exhaustion', 'poisoned'])

    def test_existing_spell_mechanics_remain_curated(self):
        fresh = {'id':'fireball','name':'Fireball','level':3,'description':'2024 revision',
                 'resolution':'manual','effects':[], 'mechanics':{'attack_roll':'none'}}
        old = {'resolution':'effects','effects':[{'op':'set_damage','dice':'8d6'}],
               'mechanics':{'attack_roll':'none','saving_throw':'dex','automatic_hit':False}}
        merged = reconcile(fresh, old, 'spells')
        self.assertEqual(merged['description'],'2024 revision')
        self.assertEqual(merged['resolution'],'effects')
        self.assertEqual(merged['effects'],old['effects'])
        self.assertIn('requires_rules_review',merged['tags'])

    def test_no_partial_install(self):
        with tempfile.TemporaryDirectory() as td:
            staging, root = Path(td)/'stage', Path(td)/'rules'
            staging.mkdir()
            (staging/'report.json').write_text('{"status":"blocked"}')
            with self.assertRaisesRegex(ValueError, 'not ready'):
                install(staging,root)
            self.assertFalse(root.exists())

    def test_pdf_extraction_keeps_columns_separate(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest('PyMuPDF not installed')
        document = pymupdf.open()
        page = document.new_page(width=612, height=792)
        page.insert_text((55, 110), 'LEFT COLUMN FIRST', fontsize=11)
        page.insert_text((330, 80), 'RIGHT COLUMN SECOND', fontsize=11)
        records = page_lines(document, 0, 1)
        self.assertEqual([record.text for record in records],
                         ['LEFT COLUMN FIRST', 'RIGHT COLUMN SECOND'])

    def test_slug_and_color(self):
        self.assertEqual(slug('Mordenkainen’s Sword'), 'mordenkainen_s_sword')
        self.assertTrue(is_red(line('Fireball', RED)))
        self.assertFalse(is_red(line('Fireball', 0x333333)))
        self.assertEqual(clean('two   words'), 'two words')


if __name__ == '__main__':
    unittest.main()
