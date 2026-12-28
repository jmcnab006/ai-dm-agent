"""Monster schema contract, inheritance projection, and ruleset separation."""
import json
import unittest
from pathlib import Path
from monster_compendium import MonsterStatBlock, validate_monster_entry

ROOT = Path(__file__).resolve().parents[1]


class MonsterCompendiumTests(unittest.TestCase):
    def test_2024_zombie(self):
        raw = json.loads((ROOT / "rules/srd_5_2_1/monsters/zombie.json").read_text())
        z = validate_monster_entry(raw).monster
        self.assertEqual(z.hp, 15)
        self.assertEqual(z.ability_modifier("dex"), -2)
        self.assertEqual(z.save_bonus("wis"), 0)  # explicit +0, not -2
        self.assertEqual(z.save_bonus("con"), 3)  # derived +3
        self.assertEqual(z.passive_perception_total, 8)
        self.assertEqual(z.senses["darkvision"].range_ft, 60)
        self.assertEqual(z.combat_snapshot()["damage_dice"], "1d8+1")

    def test_default_ability_score_is_ten(self):
        z = MonsterStatBlock(name="Minimal")
        self.assertEqual(z.save_bonus("wis"), 0)
        self.assertEqual(z.initiative_modifier, 0)
        self.assertEqual(z.passive_perception_total, 10)

    def test_ability_override(self):
        z = MonsterStatBlock(name="Test", ability_scores={"wis": 6}, saving_throws={"wis": 4})
        self.assertEqual(z.ability_modifier("wis"), -2)
        self.assertEqual(z.save_bonus("wis"), 4)

    def test_damage_types_are_validated(self):
        with self.assertRaises(ValueError):
            MonsterStatBlock(name="Test", attacks=[{"id":"x","name":"X","damage":[{"dice":"1d8","damage_type":"other"}]}])

if __name__ == "__main__":
    unittest.main()

class ImportTests(unittest.TestCase):
    def test_xml_zombie_preserves_2014_data(self):
        import xml.etree.ElementTree as ET
        from import_fightclub_monsters import convert_monster
        xml = '''<monster><name>Zombie</name><size>M</size><type>undead</type>
        <ac>8</ac><hp>22 (3d8+9)</hp><speed>walk 20 ft.</speed>
        <str>13</str><dex>6</dex><con>16</con><int>3</int><wis>6</wis><cha>5</cha>
        <save>Wis +0</save><passive>8</passive><senses>darkvision 60 ft.</senses>
        <action><name>Slam</name><text>Melee: 4 (1d6+1) bludgeoning damage.</text>
        <attack>Slam|+3|1d6+1</attack></action></monster>'''
        entry = convert_monster(ET.fromstring(xml), 'private.xml')
        self.assertEqual(entry['ruleset'], 'legacy_2014_xml')
        self.assertEqual(entry['monster']['hp'], 22)
        self.assertEqual(entry['monster']['attacks'][0]['damage'][0]['dice'], '1d6+1')
        self.assertEqual(entry['monster']['saving_throws']['wis'], 0)

class CatalogIntegrationTests(unittest.TestCase):
    def test_template_project_and_override(self):
        from rules_catalog import resolve_monster_template
        monster = resolve_monster_template({"template":"zombie", "name":"Sailor", "hp":28,
                   "ability_scores":{"dex":8}})
        self.assertEqual(monster['hp'],28)
        self.assertEqual(monster['name'],'Sailor')
        self.assertEqual(monster['dex_mod'],-2)  # template's explicit initiative wins
        self.assertEqual(monster['damage_dice'],'1d8+1')
        self.assertEqual(monster['saving_throws']['wis'],0)
        self.assertEqual(monster['saving_throws']['con'],3)
