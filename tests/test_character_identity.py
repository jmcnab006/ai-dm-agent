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
        self.assertEqual((char.race, char.sex, char.alignment), ("", "", ""))
        dumped = char.model_dump(by_alias=True)
        self.assertEqual(dumped["class"], "Wizard")
        self.assertNotIn("char_class", dumped)

    def test_identity_roundtrip(self):
        fields = {"name": "Lyra", "class": "Fighter", "race": "Human", "sex": "Female", "alignment": "Lawful Neutral", "hp": 24, "max_hp": 24, "ac": 15}
        self.assertEqual(Character.model_validate(fields).model_dump(by_alias=True)["alignment"], "Lawful Neutral")

    def test_old_class_name_rejected(self):
        with self.assertRaises(ValidationError):
            Character.model_validate({"name": "Lyra", "char_class": "Wizard", "hp": 8, "max_hp": 8, "ac": 12})

    def test_party_preserves_race_and_sex(self):
        obj=json.loads((Path(__file__).resolve().parents[1]/"data"/"party.json").read_text())
        party=PartyState.model_validate(obj)
        self.assertEqual(party.characters[0].race, "Human")
        self.assertEqual(party.characters[0].sex, "Female")
        self.assertNotIn("char_race", party.characters[0].model_extra or {})
        self.assertNotIn("char_sex", party.characters[0].model_extra or {})

if __name__=="__main__":
    unittest.main()
