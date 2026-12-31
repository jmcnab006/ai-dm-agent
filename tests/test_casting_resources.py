"""SRD 2024 casting declarations, shared healing, and safe manual boundaries."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from engines.rules.casting import caster_modifier, casting_requirements
from rules_catalog import load_entry
from state_manager import Character, CombatState, Combatant, PartyState
from inventory import InventoryItem


class CastingResourcesTests(unittest.TestCase):
    def setUp(self):
        self.sheet = Character(name="Lyra", **{"class": "Cleric"}, level=5,
                               hp=9, max_hp=30, ac=13,
                               ability_scores=[10, 10, 14, 10, 18, 12],
                               inventory=[InventoryItem(name="Holy Symbol")])
        self.caster = Combatant(name="Lyra", initiative=15, is_player=True,
                                hp=9, max_hp=30, ac=13)
        self.friend = Combatant(name="Eryn", initiative=12, is_player=True,
                                hp=3, max_hp=24, ac=12)
        self.party = PartyState(current_node="pier", characters=[self.sheet],
                                combat=CombatState(active=True, round_num=1,
                                                   order=[self.caster, self.friend]))
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def cast(self, spell, **kwargs):
        return resolve_catalog_action(self.state, dict(kind="spell", id=spell,
             actor="Lyra", **({"targets": ["Eryn"]} | kwargs)))

    def test_four_healing_spells_are_effect_based(self):
        for key in ("cure_wounds", "healing_word", "mass_cure_wounds", "mass_healing_word"):
            with self.subTest(spell=key):
                self.assertEqual(load_entry("spells", key)["resolution"], "effects")

    def test_caster_modifier_from_ability_and_explicit_override(self):
        self.assertEqual(caster_modifier(self.sheet), 4)
        self.sheet.spellcasting_ability = "cha"
        self.assertEqual(caster_modifier(self.sheet), 1)
        self.assertEqual(caster_modifier(self.sheet, "wis"), 4)
        self.sheet.ability_scores = None
        self.assertIsNone(caster_modifier(self.sheet))

    def test_upcast_dice_and_modifier_without_slot_deduction(self):
        with patch("engines.rules.casting.roll_damage", return_value=13) as roll:
            outcome = self.cast("healing_word", slot_level=3)
        roll.assert_called_once_with("6d4")
        self.assertEqual(outcome["shared_healing"], 17)
        self.assertEqual(self.friend.hp, 20)
        self.assertEqual(outcome["casting"]["slot_tracking"], "player_declaration")

    def test_reported_healing_is_never_rerolled(self):
        with patch("engines.rules.casting.roll_damage", side_effect=AssertionError("unexpected roll")):
            out = self.cast("cure_wounds", healing=11, slot_level=4)
        self.assertEqual(out["healing_source"], "declared")
        self.assertEqual(self.friend.hp, 14)

    def test_mass_healing_shared_roll_cap_and_target_limit(self):
        with patch("engines.rules.casting.roll_damage", return_value=9) as roll:
            out = self.cast("mass_healing_word", targets=["Lyra", "Eryn"], slot_level=4)
        # The wrapper supplies targets; call directly for two explicit targets.
        self.assertEqual(out["shared_healing"], 13)
        roll.assert_called_once_with("3d4")
        self.assertEqual(self.caster.hp, 22)
        self.assertEqual(self.friend.hp, 16)

    def test_missing_scores_requests_total_instead_of_fabricating(self):
        self.sheet.ability_scores = None
        result = self.cast("healing_word")
        self.assertEqual(result["status"], "pending_healing")
        self.assertEqual(self.friend.hp, 3)
        result = self.cast("healing_word", healing=8)
        self.assertEqual(result["shared_healing"], 8)

    def test_component_requirements_cost_and_focus(self):
        entry = load_entry("spells", "greater_restoration")
        needs = casting_requirements(entry, self.sheet)
        self.assertTrue(needs["material"])
        self.assertTrue(needs["material_consumed"])
        self.assertTrue(needs["needs_component_confirmation"])
        self.assertTrue(needs["focus_or_pouch_candidate"])
        self.assertFalse(casting_requirements(entry, self.sheet, components_confirmed=True)["needs_component_confirmation"])
        self.assertFalse(casting_requirements(load_entry("spells", "healing_word"), self.sheet)["material"])

    def test_manual_spell_remains_manual_with_component_advice(self):
        out = self.cast("greater_restoration", slot_level=5)
        self.assertEqual(out["status"], "narrative_adjudication")
        self.assertTrue(out["casting"]["needs_component_confirmation"])

    def test_invalid_healing_or_target_count_no_mutation(self):
        before = self.friend.hp
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            self.cast("healing_word", healing=-1)
        with self.assertRaisesRegex(ValueError, "Too many"):
            self.cast("cure_wounds", targets=["Lyra", "Eryn"], healing=10)
        self.assertEqual(before, self.friend.hp)


if __name__ == "__main__":
    unittest.main()
