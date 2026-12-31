"""Canonical character identity fields and strict JSON class naming."""
import json
import unittest
from pathlib import Path
from pydantic import ValidationError
from state_manager import Character, PartyState


class CharacterIdentityTests(unittest.TestCase):
    def test_minimal_character_uses_class_alias(self):
        char = Character.model_validate({"name": "Lyra", "class": "Wizard", "hp": 8, "max_hp": 8, "ac": 12})
        self.assertEqual(char.class_name, "Wizard")
        self.assertEqual(char.full_name, "Lyra")
        self.assertEqual((char.race, char.sex, char.alignment), ("", "", None))
        dumped = char.model_dump(by_alias=True)
        self.assertEqual(dumped["class"], "Wizard")
        self.assertNotIn("char_class", dumped)

    def test_identity_roundtrip(self):
        fields = {"name": "Lyra", "class": "Fighter", "race": "Human", "sex": "Female", "alignment": "Lawful Neutral", "hp": 24, "max_hp": 24, "ac": 15}
        self.assertEqual(Character.model_validate(fields).model_dump(by_alias=True)["alignment"], "Lawful Neutral")

    def test_short_and_full_names_roundtrip(self):
        character = Character.model_validate({
            "name": "Lyra", "full_name": "Lyra Brightblade", "class": "Rogue",
            "race": "Elf", "hp": 20, "max_hp": 20, "ac": 15,
        })
        self.assertEqual(character.name, "Lyra")
        self.assertEqual(character.full_name, "Lyra Brightblade")
        self.assertTrue(character.matches_name("lyra"))
        self.assertTrue(character.matches_name("LYRA BRIGHTBLADE"))
        self.assertFalse(character.matches_name("Brightblade"))
        restored = Character.model_validate(character.model_dump(by_alias=True))
        self.assertEqual(restored.full_name, "Lyra Brightblade")
        self.assertEqual(restored.name, "Lyra")

    def test_old_class_name_rejected(self):
        with self.assertRaises(ValidationError):
            Character.model_validate({"name": "Lyra", "char_class": "Wizard", "hp": 8, "max_hp": 8, "ac": 12})

    def test_party_preserves_race_and_sex(self):
        # Test the schema with a controlled fixture: the actual campaign party
        # can change races, character order, names and even adventure entirely.
        party = PartyState.model_validate({
            "current_node": "test_room",
            "characters": [{
                "name": "Test Hero", "class": "Fighter", "race": "Human",
                "sex": "Female", "alignment": "Lawful Neutral",
                "hp": 12, "max_hp": 12, "ac": 16,
            }],
        })
        restored = PartyState.model_validate(party.model_dump(by_alias=True))
        char = restored.characters[0]
        self.assertEqual((char.race, char.sex, char.alignment),
                         ("Human", "Female", "Lawful Neutral"))
        self.assertNotIn("char_race", char.model_extra or {})
        self.assertNotIn("char_sex", char.model_extra or {})

if __name__=="__main__":
    unittest.main()
