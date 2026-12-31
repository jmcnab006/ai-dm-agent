"""Enforce complete cantrip coverage and safe narrative routing."""
import unittest
from scripts.audit_cantrips import audit
from rules_catalog import load_entry
from effect_handlers import validate_effects


class CantripAuditTests(unittest.TestCase):
    def test_every_cantrip_is_reviewed(self):
        rows = audit()
        self.assertEqual(27, len(rows))
        self.assertEqual(27, len({row[0] for row in rows}))

    def test_adjudication_entries_are_explicit_and_validated(self):
        for identifier, _, status, _, _ in audit():
            entry = load_entry("spells", identifier)
            validate_effects(entry["effects"])
            if status == "adjudicated":
                self.assertEqual(["dm_adjudication"], [effect["op"] for effect in entry["effects"]])

    def test_complex_cantrips_do_not_claim_mechanical_automation(self):
        for identifier in ("dancing_lights", "light", "produce_flame", "shillelagh", "sorcerous_burst", "true_strike"):
            self.assertEqual("manual", load_entry("spells", identifier)["resolution"])

    def test_true_strike_pdf_column_split_is_repaired(self):
        entry = load_entry("spells", "true_strike")
        self.assertIn("proficiency and that is worth 1+ CP", entry["components"])
        self.assertTrue(entry["description"].startswith("Guided by a flash"))

    def test_narrative_cantrips_have_bounded_instructions(self):
        for identifier in ("druidcraft", "elementalism", "mage_hand", "mending", "message", "prestidigitation", "thaumaturgy"):
            entry = load_entry("spells", identifier)
            self.assertTrue(entry["effects"][0]["instruction"])
            self.assertIn(entry["effects"][0]["category"], {"world"})


if __name__ == "__main__":
    unittest.main()
