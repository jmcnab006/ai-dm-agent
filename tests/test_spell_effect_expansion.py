"""Regression tests for the safe SRD 5.2.1 spell-effect expansion."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from rules_catalog import load_entry
from state_manager import Combatant, Character, CombatState, PartyState


class SpellEffectExpansionTests(unittest.TestCase):
    def setUp(self):
        self.caster = Combatant(name="Lyra", initiative=18, is_player=True, hp=20, max_hp=24, ac=12)
        self.enemy = Combatant(name="Zombie 1", initiative=10, is_player=False, hp=30, max_hp=30, ac=8,
                               saving_throws={"dex": 0, "con": 0})
        self.sheet = Character(name="Lyra", **{"class": "Wizard"}, hp=20, max_hp=24,
                               ac=12, spell_save_dc=14, level=1)
        self.state = SimpleNamespace(party=PartyState(current_node="entry", characters=[self.sheet],
                                 combat=CombatState(active=True, round_num=1,
                                   turn_index=0, order=[self.caster, self.enemy])),
                                 save_party=lambda: None)

    def resolve(self, id, targets=None, **kwargs):
        return resolve_catalog_action(self.state, dict(kind="spell", id=id,
                              actor="Lyra", targets=targets or ["Zombie 1"], **kwargs))

    def test_manual_to_effects_catalog_entries(self):
        ids = ("acid_splash", "sacred_flame", "poison_spray", "inflict_wounds",
               "hellish_rebuke", "circle_of_death", "false_life", "heal")
        for key in ids:
            with self.subTest(spell=key):
                entry = load_entry("spells", key)
                self.assertEqual(entry["resolution"], "effects")
                self.assertTrue(entry["effects"])

    def test_poison_spray_player_damage_and_miss(self):
        miss = self.resolve("poison_spray", hit_total=7, damage=9)
        self.assertFalse(miss["targets"][0]["hit"])
        self.assertEqual(self.enemy.hp, 30)
        hit = self.resolve("poison_spray", hit_total=9, damage=9)
        self.assertEqual(hit["targets"][0]["remaining_hp"], 21)

    def test_acid_splash_requires_confirmed_area(self):
        result = self.resolve("acid_splash")
        self.assertEqual(result["status"], "target_confirmation_required")
        self.assertEqual(self.enemy.hp, 30)

    def test_acid_splash_cantrip_scaling_and_success_zero_damage(self):
        self.sheet.level = 11
        with patch("catalog_actions.roll_damage", return_value=12) as roller, \
             patch("combat_events.random.randint", return_value=2):
            out = self.resolve("acid_splash", targets_confirmed=True)
        roller.assert_called_once_with("3d6")
        self.assertEqual(self.enemy.hp, 18)
        self.assertEqual(out["shared_damage_roll"], 12)
        self.enemy.hp = 30
        with patch("combat_events.random.randint", return_value=20):
            self.resolve("acid_splash", damage=12, targets_confirmed=True)
        self.assertEqual(self.enemy.hp, 30)

    def test_inflict_wounds_half_on_success(self):
        with patch("combat_events.random.randint", return_value=20):
            self.resolve("inflict_wounds", damage=11)
        self.assertEqual(self.enemy.hp, 25)  # floor(11/2)

    def test_false_life_self_only_and_temp_hp_nonstacking(self):
        with self.assertRaisesRegex(ValueError, "Self-range"):
            self.resolve("false_life", targets=["Zombie 1"])
        self.resolve("false_life", targets=["Lyra"])
        first = self.caster.effect_state["temporary_hp"]
        self.assertGreaterEqual(first, 6)
        self.assertLessEqual(first, 12)
        self.resolve("false_life", targets=["Lyra"])
        self.assertGreaterEqual(self.caster.effect_state["temporary_hp"], first)

    def test_heal_restores_hp_and_removes_named_conditions(self):
        self.caster.hp = 2
        self.caster.conditions = ["blinded", "poisoned", "prone"]
        out = self.resolve("heal", targets=["Lyra"])
        self.assertEqual(self.caster.hp, 24)
        self.assertEqual(self.caster.conditions, ["prone"])
        self.assertEqual(self.sheet.hp, 24)
        self.assertEqual(out["targets"][0]["remaining_hp"], 24)

    def test_upcast_cannot_silently_use_base_level_graph(self):
        result = self.resolve("inflict_wounds", slot_level=4, damage=19)
        self.assertEqual(result["status"], "narrative_adjudication")
        self.assertEqual(self.enemy.hp, 30)
        with self.assertRaisesRegex(ValueError, "slot_level"):
            self.resolve("inflict_wounds", slot_level=0)


if __name__ == "__main__":
    unittest.main()
