"""Canonical monster JSON contract and campaign-independent defaults."""
import copy
import json
import unittest
from pathlib import Path

from monster_schema import monster_schema, normalize_monster_entry
from rules_catalog import CATALOG, load_entry
from monster_compendium import MonsterStatBlock


class MonsterSchemaTests(unittest.TestCase):
    def test_all_reference_fields_covered(self):
        block = monster_schema()["properties"]["monster"]["properties"]
        for name in ("name", "size", "creature_type", "alignment", "ac", "hp",
                     "speed", "ability_scores", "saving_throws", "skills",
                     "passive_perception", "languages", "cr", "damage_resistances",
                     "damage_immunities", "damage_vulnerabilities", "condition_immunities",
                     "senses", "notable_traits", "actions", "description", "environment",
                     "legendary_actions", "spell_slots", "spells", "reactions", "attacks"):
            self.assertIn(name, block)

    def test_minimal_monster_and_derived_bonus(self):
        raw = {"id":"dummy","name":"Dummy","monster":{"name":"Dummy"}}
        previous = copy.deepcopy(raw)
        value = normalize_monster_entry(raw)
        self.assertEqual(raw, previous)
        m = value["monster"]
        self.assertEqual(m["ability_scores"], {a:10 for a in ('str','dex','con','int','wis','cha')})
        self.assertEqual(m["saving_throws"], {})
        self.assertIsNone(m["initiative_bonus"])
        self.assertEqual(MonsterStatBlock.model_validate(m).save_bonus("wis"), 0)
        self.assertEqual(m["actions"], [])
        self.assertEqual(m["notable_traits"], [])
        self.assertEqual(m["spell_slots"], {})

    def test_catalog_keeps_every_explicit_value(self):
        for path in (CATALOG / "monsters").glob("*.json"):
            raw = json.loads(path.read_text())
            loaded = load_entry("monsters", path.stem)
            for key, value in raw["monster"].items():
                self.assertEqual(loaded["monster"][key], value, f"{path.name}: {key}")
            self.assertEqual(loaded["monster"]["name"], raw["name"])

    def test_repeated_actions_and_prose_not_lost(self):
        raw = {"id":"caster", "name":"Caster", "monster":{"name":"Caster",
            "actions":[{"name":"A", "text":"A text"},{"name":"B", "text":"B text"}],
            "reactions":[{"name":"Shield", "text":"reaction"}],
            "spells":["light", "shield"], "spell_slots":{"1":3},
            "notable_traits":[{"name":"Spellcasting", "text":"at will"}]}}
        value = normalize_monster_entry(raw)
        for key in ('actions','reactions','spells','spell_slots','notable_traits'):
            self.assertEqual(value['monster'][key],raw['monster'][key])

    def test_schema_is_valid_and_srd_catalog_conforms(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema is optional')
        schema = monster_schema()
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema)
        for path in (CATALOG / 'monsters').glob('*.json'):
            value = load_entry('monsters', path.stem)
            validator.validate(value)

if __name__ == '__main__':
    unittest.main()
