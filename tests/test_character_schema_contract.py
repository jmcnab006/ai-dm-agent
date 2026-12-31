"""Canonical character-sheet fields have matching JSON Schema and runtime constraints."""
import json
import unittest
from pathlib import Path
from jsonschema import Draft202012Validator
from pydantic import ValidationError
from state_manager import Character


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "rules/schema/character.schema.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA)


def character(**kwargs):
    return {"name": "Example", "class": "Custom Artificer", "race": "Custom Aasimar",
            "hp": 10, "max_hp": 10, "ac": 14, **kwargs}


class CharacterSchemaContractTests(unittest.TestCase):
    def check_valid(self, data):
        VALIDATOR.validate(data)
        instance = Character.model_validate(data)
        VALIDATOR.validate(instance.model_dump(by_alias=True))

    def check_invalid(self, data):
        with self.assertRaises(Exception):
            VALIDATOR.validate(data)
        with self.assertRaises(ValidationError):
            Character.model_validate(data)

    def test_valid_custom_identity_and_mechanical_enums(self):
        self.check_valid(character(alignment="Lawful Good", proficiency_bonus=3,
                       spellcasting_ability="cha", armor_training=["Light", "Shields"],
                       hit_dice=[{"die": "d8", "total": 4, "spent": 1}],
                       features=[{"name": "Arcane Recovery", "recharge": "Short Rest"}],
                       feats=[{"name": "Lucky", "recharge": "Long Rest"}]))
        self.check_valid(character())
        self.check_valid(character(alignment="Unaligned", spellcasting_ability="str"))

    def test_invalid_alignment(self):
        self.check_invalid(character(alignment="Mostly Chaotic"))

    def test_invalid_proficiency_bonus(self):
        self.check_invalid(character(proficiency_bonus=7))

    def test_invalid_casting_ability(self):
        self.check_invalid(character(spellcasting_ability="wisdom"))

    def test_invalid_armor_training(self):
        self.check_invalid(character(armor_training=["Plate"]))
        self.check_invalid(character(armor_training=["Light", "Light"]))

    def test_invalid_hit_die(self):
        self.check_invalid(character(hit_dice=[{"die": "d7", "total": 2, "spent": 0}]))

    def test_invalid_recharge(self):
        self.check_invalid(character(features=[{"name": "Power", "recharge": "Dawn"}]))

    def test_reject_legacy_field_aliases(self):
        for field, value in (("perception", 14), ("dex_mod", 2),
                             ("modifiers", {"Perception": 4}), ("char_class", "Fighter"),
                             ("char_race", "Elf"), ("char_sex", "Female")):
            with self.subTest(field=field):
                self.check_invalid(character(**{field: value}))

    def test_canonical_perception_and_initiative(self):
        c = Character.model_validate(character(ability_scores=[10, 14, 12, 10, 16, 12],
                                               skills=["Perception"], proficiency_bonus=3))
        self.assertEqual(c.initiative_bonus, 2)
        self.assertEqual(c.passive_perception_score, 16)
        self.assertNotIn("perception", c.model_dump(by_alias=True))


if __name__ == "__main__":
    unittest.main()
